"""ChainCopilot V2.3 — Stochastic Decision Validation Engine.

Implements:
1. Walk-Forward strictly causal probabilistic demand forecasters:
   - `static_train_pooled`, `static_train_weekday` (Round 3 frozen baselines)
   - `expanding_window`, `rolling_30d`, `rolling_60d`, `rolling_90d`, `ewma` (half-life 30d)
2. Demand distribution shift detection (KS test, Mann-Whitney U, PSI) and rolling 30-day
   CRPS, Pinball Loss, and P80/P90/P95 empirical coverage monitoring with interval-failure alerts.
3. Exact-PMF Two-Stage CP-SAT (`solve_exact_pmf_wave`, `dispatch_exact_pmf`) using exact
   analytical expected shortage E[max(0, D - r)] via indicator variables (zero MC noise).
4. Paired Moving-Block Bootstrap (default block_size=7 days) for temporally correlated CIs.

Zero-leakage guarantee:
- Every walk-forward forecast for day `t` accesses ONLY completed days strictly `< t`.
- Model selection and λ selection are evaluated on the chronological validation split before
  reporting out-of-sample test performance.
"""

from __future__ import annotations

import itertools
import json
import math
import time
from collections import Counter
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
from ortools.sat.python import cp_model
from scipy import stats

from src.config import settings
from src.data.leakage_audit import SHIPPING_MODE_TIERS as TIERS
from src.reasoning.dispatch import ENDS, FIELDS, MODE, SLA, Policy, matrix
from src.reasoning.stochastic import (
    _CP_STATUS_NAMES,
    DEFAULT_SHORTAGE_PENALTY_USD,
    SHRINKAGE_PRIOR_DAYS,
    _negbin_or_poisson_pmf,
    _solve_saa_wave,
    discrete_crps,
    pinball_loss,
    pmf_quantile,
)

FORECAST_METHODS: tuple[str, ...] = (
    "static_train_pooled",
    "static_train_weekday",
    "expanding_window",
    "rolling_30d",
    "rolling_60d",
    "rolling_90d",
    "ewma",
)


@lru_cache(maxsize=1)
def chronological_panel() -> dict[str, Any]:
    """Load strictly ordered daily remaining-Same-Day count panel across train / val / test,
    plus order records for val and test splits."""
    prep = json.loads((settings.artifacts_path / "data_prep_report.json").read_text())
    if prep["data_source"] != "kaggle_dataco_real_csv":
        raise ValueError("Requires the public DataCo split")

    train = pd.read_csv(
        settings.processed_path / "train.csv",
        usecols=["Order Id", MODE, "order_date", "order_hour"],
    )
    val = pd.read_csv(settings.processed_path / "val.csv", usecols=FIELDS)
    test = pd.read_csv(settings.processed_path / "test.csv", usecols=FIELDS)

    val_boundary = pd.Timestamp(prep["splits"]["val_calibration"]["date_min"])
    train_clean = train[pd.to_datetime(train.order_date) < val_boundary - pd.Timedelta(days=7)]

    def _split_day_counts(df: pd.DataFrame, split_name: str, trim_edges: bool) -> pd.DataFrame:
        dates = df["order_date"].str[:10]
        uniq = sorted(dates.unique())
        days = uniq[1:-1] if trim_edges and len(uniq) > 2 else uniq
        idx = pd.Index(days, name="day")
        out = pd.DataFrame(index=idx)
        out["split"] = split_name
        out["dow"] = pd.to_datetime(idx).day_of_week.to_numpy(dtype=int)
        for end in (7, 15):
            sub = df[(df[MODE] == "Same Day") & (df["order_hour"] > end)]
            c = sub.groupby(sub["order_date"].str[:10]).size().reindex(idx, fill_value=0)
            out[f"rem_{end}"] = c.to_numpy(dtype=int)
        return out.reset_index()

    p_train = _split_day_counts(train_clean, "train", trim_edges=True)
    p_val = _split_day_counts(val, "val", trim_edges=True)
    p_test = _split_day_counts(test, "test", trim_edges=True)

    panel = (
        pd.concat([p_train, p_val, p_test], ignore_index=True)
        .drop_duplicates("day", keep="first")
        .sort_values("day")
        .reset_index(drop=True)
    )

    val_days = {day: g.to_dict("records") for day, g in val.groupby(val.order_date.str[:10])}
    test_days = {day: g.to_dict("records") for day, g in test.groupby(test.order_date.str[:10])}

    return {
        "panel": panel,
        "val_days": val_days,
        "test_days": test_days,
        "val_interior_days": list(p_val["day"]),
        "test_interior_days": list(p_test["day"]),
        "train_interior_days": list(p_train["day"]),
    }


def fit_causal_pmf(
    history_counts: np.ndarray,
    history_dows: np.ndarray,
    target_dow: int,
    method: str,
    *,
    train_counts: np.ndarray | None = None,
    train_dows: np.ndarray | None = None,
    ewma_halflife: float = 30.0,
    max_k: int = 32,
) -> dict[str, Any]:
    """Fit a discrete NegBin/Poisson PMF using ONLY strictly past observations."""
    if method == "static_train_pooled":
        vals = train_counts if train_counts is not None else history_counts
        mean = float(np.mean(vals))
        var = float(np.var(vals, ddof=1)) if len(vals) > 1 else mean
    elif method == "static_train_weekday":
        vals = train_counts if train_counts is not None else history_counts
        dows = train_dows if train_dows is not None else history_dows
        p_mean = float(np.mean(vals))
        p_var = float(np.var(vals, ddof=1)) if len(vals) > 1 else p_mean
        sub = vals[dows == target_dow]
        w = len(sub) / (len(sub) + SHRINKAGE_PRIOR_DAYS)
        raw_m = float(np.mean(sub)) if len(sub) > 0 else p_mean
        raw_v = float(np.var(sub, ddof=1)) if len(sub) > 1 else p_var
        mean = w * raw_m + (1.0 - w) * p_mean
        var = w * raw_v + (1.0 - w) * p_var
    elif method == "expanding_window":
        vals = history_counts
        mean = float(np.mean(vals))
        var = float(np.var(vals, ddof=1)) if len(vals) > 1 else mean
    elif method in ("rolling_30d", "rolling_60d", "rolling_90d"):
        win = int(method.split("_")[1].rstrip("d"))
        vals = history_counts[-win:] if len(history_counts) >= win else history_counts
        mean = float(np.mean(vals))
        var = float(np.var(vals, ddof=1)) if len(vals) > 1 else mean
    elif method == "ewma":
        vals = history_counts.astype(float)
        n = len(vals)
        decay = math.log(2.0) / max(1.0, float(ewma_halflife))
        ages = np.arange(n - 1, -1, -1, dtype=float)
        weights = np.exp(-decay * ages)
        weights /= weights.sum()
        mean = float(np.sum(weights * vals))
        var = float(np.sum(weights * (vals - mean) ** 2))
        # Finite-sample bias correction for weighted variance
        eff_n = 1.0 / float(np.sum(weights**2))
        if eff_n > 1.0:
            var *= eff_n / (eff_n - 1.0)
    else:
        raise ValueError(f"Unknown forecast method: {method}")

    pmf = _negbin_or_poisson_pmf(mean, var, max_k=max_k)
    return {
        "method": method,
        "family": "negative_binomial" if var > mean + 1e-6 else "poisson",
        "mean": round(mean, 4),
        "var": round(var, 4),
        "pmf": pmf,
    }


def build_walk_forward_pmfs(
    panel: pd.DataFrame,
    target_days: list[str],
    end: int,
    method: str,
) -> dict[str, dict[str, Any]]:
    """Generate strictly causal PMFs for every day in `target_days` (never accesses day >= t)."""
    col = f"rem_{end}"
    train_sub = panel[panel["split"] == "train"]
    train_counts = train_sub[col].to_numpy(dtype=float)
    train_dows = train_sub["dow"].to_numpy(dtype=int)

    all_days = panel["day"].tolist()
    day_to_pos = {d: i for i, d in enumerate(all_days)}
    all_counts = panel[col].to_numpy(dtype=float)
    all_dows = panel["dow"].to_numpy(dtype=int)

    out: dict[str, dict[str, Any]] = {}
    for d in target_days:
        pos = day_to_pos[d]
        if pos == 0:
            raise ValueError(f"No prior history before day {d}")
        hist_counts = all_counts[:pos]
        hist_dows = all_dows[:pos]
        out[d] = fit_causal_pmf(
            hist_counts,
            hist_dows,
            int(all_dows[pos]),
            method,
            train_counts=train_counts,
            train_dows=train_dows,
        )
    return out


def compute_psi(reference: np.ndarray, current: np.ndarray) -> float:
    """Population Stability Index over discrete count buckets: {0}, {1-2}, {3-4}, {5-6}, {7+}."""
    edges = [-0.5, 0.5, 2.5, 4.5, 6.5, 1e9]
    ref_hist, _ = np.histogram(reference, bins=edges)
    cur_hist, _ = np.histogram(current, bins=edges)
    ref_p = np.clip(ref_hist / max(1, ref_hist.sum()), 1e-6, 1.0)
    cur_p = np.clip(cur_hist / max(1, cur_hist.sum()), 1e-6, 1.0)
    return float(np.sum((cur_p - ref_p) * np.log(cur_p / ref_p)))


def detect_demand_drift(
    panel: pd.DataFrame,
    static_pmfs: dict[int, dict[str, dict[str, Any]]],
    adaptive_pmfs: dict[int, dict[str, dict[str, Any]]],
    adaptive_label: str,
    *,
    rolling_window: int = 30,
) -> dict[str, Any]:
    """Quantify train -> val -> test demand drift (KS, Mann-Whitney U, PSI) and rolling 30d
    CRPS, Pinball(p90), and P80/P90/P95 empirical coverage with interval-failure alerts."""
    train_df = panel[panel["split"] == "train"]
    val_df = panel[panel["split"] == "val"]
    test_df = panel[panel["split"] == "test"].reset_index(drop=True)

    by_wave: dict[str, Any] = {}
    for end in (7, 15):
        col = f"rem_{end}"
        tr = train_df[col].to_numpy(dtype=float)
        va = val_df[col].to_numpy(dtype=float)
        te = test_df[col].to_numpy(dtype=float)

        ks_res = stats.ks_2samp(tr, te)
        mw_res = stats.mannwhitneyu(tr, te, alternative="two-sided")
        psi_val = compute_psi(tr, te)

        # Rolling 30-day test monitoring series
        days = test_df["day"].tolist()
        st_crps, ad_crps = [], []
        st_pin90, ad_pin90 = [], []
        st_cov80, st_cov90, st_cov95 = [], [], []
        ad_cov80, ad_cov90, ad_cov95 = [], [], []

        for d, y_f in zip(days, te, strict=True):
            y = int(y_f)
            pmf_s = static_pmfs[end][d]["pmf"]
            pmf_a = adaptive_pmfs[end][d]["pmf"]
            st_crps.append(discrete_crps(pmf_s, y))
            ad_crps.append(discrete_crps(pmf_a, y))
            st_pin90.append(pinball_loss(y, pmf_quantile(pmf_s, 0.90), 0.90))
            ad_pin90.append(pinball_loss(y, pmf_quantile(pmf_a, 0.90), 0.90))
            st_cov80.append(1 if y <= pmf_quantile(pmf_s, 0.80) else 0)
            st_cov90.append(1 if y <= pmf_quantile(pmf_s, 0.90) else 0)
            st_cov95.append(1 if y <= pmf_quantile(pmf_s, 0.95) else 0)
            ad_cov80.append(1 if y <= pmf_quantile(pmf_a, 0.80) else 0)
            ad_cov90.append(1 if y <= pmf_quantile(pmf_a, 0.90) else 0)
            ad_cov95.append(1 if y <= pmf_quantile(pmf_a, 0.95) else 0)

        rolling_series: list[dict[str, Any]] = []
        static_alert_days = 0
        adaptive_alert_days = 0
        for i in range(rolling_window - 1, len(days)):
            sl = slice(i - rolling_window + 1, i + 1)
            s_c90 = float(np.mean(st_cov90[sl]))
            a_c90 = float(np.mean(ad_cov90[sl]))
            s_alert = s_c90 < 0.80  # >10pp below 90% nominal coverage
            a_alert = a_c90 < 0.80
            static_alert_days += int(s_alert)
            adaptive_alert_days += int(a_alert)
            rolling_series.append(
                {
                    "day": days[i],
                    "actual_mean_30d": round(float(np.mean(te[sl])), 3),
                    "static_crps_30d": round(float(np.mean(st_crps[sl])), 4),
                    "adaptive_crps_30d": round(float(np.mean(ad_crps[sl])), 4),
                    "static_pinball90_30d": round(float(np.mean(st_pin90[sl])), 4),
                    "adaptive_pinball90_30d": round(float(np.mean(ad_pin90[sl])), 4),
                    "static_cov80_30d": round(float(np.mean(st_cov80[sl])), 4),
                    "static_cov90_30d": round(s_c90, 4),
                    "static_cov95_30d": round(float(np.mean(st_cov95[sl])), 4),
                    "adaptive_cov80_30d": round(float(np.mean(ad_cov80[sl])), 4),
                    "adaptive_cov90_30d": round(a_c90, 4),
                    "adaptive_cov95_30d": round(float(np.mean(ad_cov95[sl])), 4),
                    "static_interval_alert": s_alert,
                    "adaptive_interval_alert": a_alert,
                }
            )

        by_wave[str(end)] = {
            "split_stats": {
                "train": {"n": len(tr), "mean": round(float(tr.mean()), 4), "var": round(float(tr.var(ddof=1)), 4)},
                "val": {"n": len(va), "mean": round(float(va.mean()), 4), "var": round(float(va.var(ddof=1)), 4)},
                "test": {"n": len(te), "mean": round(float(te.mean()), 4), "var": round(float(te.var(ddof=1)), 4)},
                "train_to_test_mean_change_pct": round((float(te.mean()) - float(tr.mean())) / max(1e-6, float(tr.mean())) * 100.0, 2),
                "train_to_test_var_ratio": round(float(te.var(ddof=1)) / max(1e-6, float(tr.var(ddof=1))), 3),
            },
            "drift_tests_train_vs_test": {
                "ks_statistic": round(float(ks_res.statistic), 4),
                "ks_p_value": round(float(ks_res.pvalue), 6),
                "mannwhitney_p_value": round(float(mw_res.pvalue), 6),
                "psi": round(psi_val, 4),
                "psi_severity": "major" if psi_val >= 0.25 else ("moderate" if psi_val >= 0.10 else "minor"),
            },
            "rolling_window_days": rolling_window,
            "adaptive_method": adaptive_label,
            "static_p90_alert_windows": static_alert_days,
            "adaptive_p90_alert_windows": adaptive_alert_days,
            "total_rolling_windows": len(rolling_series),
            "rolling_series": rolling_series,
        }

    return by_wave


def expected_shortage_from_pmf(pmf: list[float], rem_slots: int) -> tuple[float, float]:
    """Analytical E[max(0, D - rem_slots)] and P(D > rem_slots) under discrete `pmf`."""
    exp_short = 0.0
    prob_short = 0.0
    for k, p in enumerate(pmf):
        if k > rem_slots:
            exp_short += (k - rem_slots) * p
            prob_short += p
    return float(exp_short), float(prob_short)


def evaluate_true_pmf_objective_cents(
    stage1_loss_cents: int,
    rem_sd_slots: int,
    pmf: list[float],
    shortage_penalty_cents: int,
) -> float:
    """Exact Stage-1 + Stage-2 objective evaluated under the full analytical PMF."""
    exp_short, _ = expected_shortage_from_pmf(pmf, rem_sd_slots)
    return float(stage1_loss_cents) + float(shortage_penalty_cents) * exp_short


def solve_exact_pmf_wave(
    entries: list[dict[str, Any]],
    slots: dict[str, int],
    budget_cents: int,
    market_caps: dict[str, int],
    pmf: list[float],
    shortage_penalty_cents: int,
    *,
    max_time_seconds: float = 5.0,
) -> dict[str, Any]:
    """Exact-PMF Two-Stage CP-SAT using indicator variables for remaining Same Day slots r.

    Zero Monte Carlo approximation noise:
        min  sum_{i,m} Loss_{i,m} * x_{i,m} + sum_{r=0}^{cap_SD} round(lambda_cents * E[max(0, D - r)]) * y_r
    """
    t0 = time.perf_counter()
    model = cp_model.CpModel()
    x: dict[tuple[int, str], cp_model.IntVar] = {}

    for i, e in enumerate(entries):
        modes = list(e["options"].keys())
        for m in modes:
            x[(i, m)] = model.NewBoolVar(f"x_{i}_{TIERS.index(m)}")
        model.Add(sum(x[(i, m)] for m in modes) == 1)

    for m in TIERS:
        m_vars = [x[(i, m)] for i in range(len(entries)) if (i, m) in x]
        if m_vars:
            model.Add(sum(m_vars) <= int(slots[m]))

    model.Add(
        sum(
            int(entries[i]["options"][m]["upgrade_cost_cents"]) * var
            for (i, m), var in x.items()
        )
        <= int(budget_cents)
    )

    for mkt, cap in market_caps.items():
        mkt_vars = [
            x[(i, m)]
            for i, e in enumerate(entries)
            if e["market"] == mkt
            for m, opt in e["options"].items()
            if opt["is_upgrade"]
        ]
        if mkt_vars:
            model.Add(sum(mkt_vars) <= max(0, int(cap)))

    stage1_loss_expr = sum(
        int(entries[i]["options"][m]["expected_loss_cents"]) * var
        for (i, m), var in x.items()
    )

    sd_cap = max(0, int(slots["Same Day"]))
    sd_used_expr = sum(x[(i, "Same Day")] for i in range(len(entries)) if (i, "Same Day") in x)
    rem_sd_var = model.NewIntVar(0, sd_cap, "rem_sd")
    model.Add(rem_sd_var == sd_cap - sd_used_expr)

    if shortage_penalty_cents > 0 and len(pmf) > 1:
        y = [model.NewBoolVar(f"rem_eq_{r}") for r in range(sd_cap + 1)]
        model.Add(sum(y) == 1)
        model.Add(sum(r * y[r] for r in range(sd_cap + 1)) == rem_sd_var)
        recourse_terms = []
        for r in range(sd_cap + 1):
            exp_sh, _ = expected_shortage_from_pmf(pmf, r)
            cost_r = round(shortage_penalty_cents * exp_sh)
            if cost_r > 0:
                recourse_terms.append(cost_r * y[r])
        model.Minimize(stage1_loss_expr + sum(recourse_terms))
    else:
        model.Minimize(stage1_loss_expr)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(max_time_seconds)
    solver.parameters.num_search_workers = 1
    status = solver.Solve(model)
    status_name = _CP_STATUS_NAMES.get(status, "UNKNOWN")
    ms = round((time.perf_counter() - t0) * 1000, 4)

    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        if status == cp_model.INFEASIBLE:
            base_counts = Counter(e["current_mode"] for e in entries)
            reasons = [
                f"Tier '{m}' wave demand ({base_counts[m]}) exceeds available slots ({slots[m]})."
                for m in TIERS
                if base_counts[m] > slots[m]
            ] or ["Combined wave budget, tier slots, and market limits are infeasible."]
        else:
            reasons = [f"CP-SAT returned {status_name} (not proven infeasible)."]
        return {
            "status": status_name,
            "feasible": False,
            "runtime_ms": ms,
            "reason": reasons,
            "chosen": {},
            "stage1_loss_cents": None,
            "remaining_sd_slots": None,
            "expected_shortage": None,
            "shortage_prob": None,
        }

    chosen = {
        entries[i]["order"]["order_id"]: next(
            m for m in entries[i]["options"] if solver.Value(x[(i, m)]) == 1
        )
        for i in range(len(entries))
    }
    stage1_cents = int(
        sum(
            entries[i]["options"][chosen[entries[i]["order"]["order_id"]]]["expected_loss_cents"]
            for i in range(len(entries))
        )
    )
    rem_sd = int(solver.Value(rem_sd_var))
    exp_sh, sh_prob = expected_shortage_from_pmf(pmf, rem_sd)
    return {
        "status": status_name,
        "feasible": True,
        "runtime_ms": ms,
        "reason": [],
        "chosen": chosen,
        "stage1_loss_cents": stage1_cents,
        "remaining_sd_slots": rem_sd,
        "expected_shortage": round(exp_sh, 4),
        "shortage_prob": round(sh_prob, 4),
    }


def dispatch_exact_pmf(
    rows: list[dict[str, Any]],
    rates: dict[Any, Any],
    config: Policy,
    pmfs_by_end: dict[int, list[float]],
    *,
    shortage_penalty_usd: float = DEFAULT_SHORTAGE_PENALTY_USD,
) -> dict[str, Any]:
    """Run irreversible 3-wave dispatch using Exact-PMF Two-Stage CP-SAT."""
    budget = config.budget_cents
    slots = {m: q.slots for m, q in config.tiers.items()}
    used: Counter[str] = Counter()
    ledger: list[dict[str, Any]] = []
    loss = 0
    risk = 0.0
    runtime = 0.0
    complete = True
    shortage_penalty_cents = round(max(0.0, float(shortage_penalty_usd)) * 100)

    for end in ENDS:
        wave = [r for r in rows if ENDS[r["order_hour"] // 8] == end]
        if not wave:
            continue
        entries, blocked = matrix(wave, rates, config)
        caps = {r["Market"]: config.market_limit - used[r["Market"]] for r in wave}
        pmf = pmfs_by_end.get(end, [1.0])
        res = solve_exact_pmf_wave(
            entries=entries,
            slots=slots,
            budget_cents=budget,
            market_caps=caps,
            pmf=pmf,
            shortage_penalty_cents=shortage_penalty_cents,
        )
        runtime += res["runtime_ms"]

        step: dict[str, Any] = {
            "end": end,
            "orders": len(wave),
            "status": res["status"],
            "blocked": blocked,
            "budget_before": budget,
            "slots_before": slots.copy(),
            "market_remaining": caps,
            "expected_shortage": res["expected_shortage"],
            "shortage_prob": res["shortage_prob"],
            "decisions": [],
        }
        ledger.append(step)
        if not res["feasible"]:
            complete = False
            step["reason"] = res["reason"]
            break

        chosen = res["chosen"]
        subtotal = 0
        for e in entries:
            r = e["order"]
            m = chosen[r["order_id"]]
            opt = e["options"][m]
            slots[m] -= 1
            budget -= opt["upgrade_cost_cents"]
            subtotal += opt["expected_loss_cents"]
            risk += opt["calibrated_prob"]
            if opt["is_upgrade"]:
                used[e["market"]] += 1
            step["decisions"].append(
                {
                    "id": r["order_id"],
                    "original": r[MODE],
                    "selected": m,
                    "promise_days": r[SLA],
                    "risk": opt["calibrated_prob"],
                    "base_risk": e["options"][r[MODE]]["calibrated_prob"],
                    "fee": opt["upgrade_cost_cents"],
                    "support": opt["support"],
                }
            )
        if (
            min(slots.values()) < 0
            or budget < 0
            or max(used.values(), default=0) > config.market_limit
            or subtotal != res["stage1_loss_cents"]
        ):
            raise RuntimeError("Exact-PMF wave resource or objective reconciliation failed")
        loss += subtotal
        step.update(
            budget_after=budget,
            slots_after=slots.copy(),
            market_used=dict(used),
            loss_cents=subtotal,
        )

    return {
        "complete": complete,
        "waves": ledger,
        "loss_cents": loss if complete else None,
        "committed_cents": config.budget_cents - budget,
        "mean_risk": risk / len(rows) if complete else None,
        "solver_ms": round(runtime, 4),
    }


def paired_block_bootstrap_ci(
    deltas_cents: list[int],
    *,
    block_size: int = 7,
    n_boot: int = 1000,
    seed: int = 42,
) -> dict[str, float]:
    """Moving-Block Bootstrap 95% CI on total paired daily loss difference (USD).

    Preserves short-range temporal autocorrelation (e.g., 7-day weekly blocks).
    """
    arr = np.asarray(deltas_cents, dtype=float) / 100.0
    n = len(arr)
    if n == 0:
        return {"total_diff_usd": 0.0, "ci95_low_usd": 0.0, "ci95_high_usd": 0.0}
    b = max(1, min(int(block_size), n))
    n_blocks = math.ceil(n / b)
    max_start = n - b + 1
    rng = np.random.default_rng(seed)

    boot_totals = np.empty(n_boot, dtype=float)
    for k in range(n_boot):
        starts = rng.integers(0, max_start, size=n_blocks)
        idx = np.concatenate([np.arange(s, s + b) for s in starts])[:n]
        boot_totals[k] = arr[idx].sum()

    return {
        "total_diff_usd": round(float(arr.sum()), 2),
        "ci95_low_usd": round(float(np.percentile(boot_totals, 2.5)), 2),
        "ci95_high_usd": round(float(np.percentile(boot_totals, 97.5)), 2),
    }


def calendar_block_bootstrap_ci(
    day_deltas_cents: dict[str, int],
    calendar_days: list[str],
    *,
    block_size: int = 7,
    n_boot: int = 1000,
    seed: int = 42,
) -> dict[str, Any]:
    """Calendar-preserving Moving-Block Bootstrap 95% CI on paired daily loss difference (USD).

    Constructs the full contiguous natural calendar axis from `min(calendar_days)` to
    `max(calendar_days)`, placing `None` masks at any missing/excluded days so blocks never
    stitch across calendar gaps, and computes ratio-normalized bootstrap totals:
        Delta* = |C| * (sum_{v in V*} v) / |V*|.
    """
    if not calendar_days or not day_deltas_cents:
        return {
            "total_diff_usd": 0.0,
            "ci95_low_usd": 0.0,
            "ci95_high_usd": 0.0,
            "ci95_width_usd": 0.0,
            "block_length_calendar_days": int(block_size),
            "calendar_span_days": len(calendar_days),
            "evaluated_common_days": 0,
            "mean_valid_days_per_boot": 0.0,
        }

    ordered_days = sorted(calendar_days)
    full_axis = [
        ts.strftime("%Y-%m-%d")
        for ts in pd.date_range(ordered_days[0], ordered_days[-1], freq="D")
    ]
    t_span = len(full_axis)
    vals = np.zeros(t_span, dtype=float)
    valid = np.zeros(t_span, dtype=bool)
    for idx, d in enumerate(full_axis):
        if d in day_deltas_cents:
            vals[idx] = float(day_deltas_cents[d]) / 100.0
            valid[idx] = True

    c_count = int(valid.sum())
    if c_count == 0:
        return {
            "total_diff_usd": 0.0,
            "ci95_low_usd": 0.0,
            "ci95_high_usd": 0.0,
            "ci95_width_usd": 0.0,
            "block_length_calendar_days": int(block_size),
            "calendar_span_days": t_span,
            "evaluated_common_days": 0,
            "mean_valid_days_per_boot": 0.0,
        }

    observed_total = float(vals[valid].sum())
    b = max(1, min(int(block_size), t_span))
    n_blocks = math.ceil(t_span / b)
    max_start = t_span - b + 1
    rng = np.random.default_rng(seed)

    boot_totals = np.empty(n_boot, dtype=float)
    valid_counts = np.empty(n_boot, dtype=int)
    for k in range(n_boot):
        starts = rng.integers(0, max_start, size=n_blocks)
        idx = np.concatenate([np.arange(s, s + b) for s in starts])[:t_span]
        v_mask = valid[idx]
        n_valid = int(v_mask.sum())
        valid_counts[k] = n_valid
        if n_valid > 0:
            boot_totals[k] = c_count * (float(vals[idx][v_mask].sum()) / n_valid)
        else:
            boot_totals[k] = 0.0

    ci_low = round(float(np.percentile(boot_totals, 2.5)), 2)
    ci_high = round(float(np.percentile(boot_totals, 97.5)), 2)
    return {
        "total_diff_usd": round(observed_total, 2),
        "ci95_low_usd": ci_low,
        "ci95_high_usd": ci_high,
        "ci95_width_usd": round(ci_high - ci_low, 2),
        "block_length_calendar_days": int(block_size),
        "calendar_span_days": t_span,
        "evaluated_common_days": c_count,
        "mean_valid_days_per_boot": round(float(valid_counts.mean()), 2),
    }


def compute_wave_decision_consistency(
    saa_chosen: dict[str, str],
    ref_chosen: dict[str, str],
    current_modes: dict[str, str],
    order_markets: dict[str, str],
    saa_true_obj_cents: float,
    ref_true_obj_cents: float,
    *,
    obj_tol_cents: float = 1e-6,
) -> dict[str, Any]:
    """Compare Wave-1 SAA vs Exact-PMF plans at slot, order, set, market, and objective levels."""
    order_ids = list(ref_chosen.keys())
    n_orders = len(order_ids)
    rem_sd_saa = sum(1 for m in saa_chosen.values() if m == "Same Day")
    rem_sd_ref = sum(1 for m in ref_chosen.values() if m == "Same Day")
    rem_sd_match = rem_sd_saa == rem_sd_ref

    per_order_agreement = (
        sum(1 for oid in order_ids if saa_chosen.get(oid) == ref_chosen.get(oid)) / n_orders
        if n_orders > 0
        else 1.0
    )

    u_saa = {oid for oid in order_ids if saa_chosen.get(oid) != current_modes.get(oid)}
    u_ref = {oid for oid in order_ids if ref_chosen.get(oid) != current_modes.get(oid)}
    union_u = u_saa | u_ref
    upgraded_set_jaccard = len(u_saa & u_ref) / len(union_u) if union_u else 1.0

    all_markets = sorted(set(order_markets.values()))
    c_saa = Counter(order_markets[oid] for oid in u_saa)
    c_ref = Counter(order_markets[oid] for oid in u_ref)
    per_market_abs_delta = {m: abs(c_saa[m] - c_ref[m]) for m in all_markets}
    market_l1_diff = sum(per_market_abs_delta.values())

    obj_diff = abs(float(saa_true_obj_cents) - float(ref_true_obj_cents))
    plans_differ = saa_chosen != ref_chosen
    equal_obj_different_plan = obj_diff <= obj_tol_cents and plans_differ
    near_tie_1cent_different_plan = obj_diff <= 1.0 and plans_differ

    return {
        "rem_sd_match": rem_sd_match,
        "per_order_agreement": float(per_order_agreement),
        "upgraded_set_jaccard": float(upgraded_set_jaccard),
        "market_l1_diff": int(market_l1_diff),
        "per_market_abs_delta": per_market_abs_delta,
        "equal_obj_different_plan": bool(equal_obj_different_plan),
        "near_tie_1cent_different_plan": bool(near_tie_1cent_different_plan),
    }


def audit_common_sample_coverage(
    policy_day_maps: dict[str, dict[str, dict[str, Any]]],
    interior_days: list[str],
    common_days: list[str],
) -> dict[str, Any]:
    """Verify zero silent skipping across all deterministic policies on `common_days`.

    Raises RuntimeError if any policy has an incomplete day or None `loss_cents` inside
    `common_days`.
    """
    common_set = set(common_days)
    policy_coverage: dict[str, dict[str, int]] = {}
    for pid, day_map in policy_day_maps.items():
        missing_common = [
            d
            for d in common_days
            if d not in day_map
            or not day_map[d].get("complete")
            or day_map[d].get("loss_cents") is None
        ]
        if missing_common:
            raise RuntimeError(
                f"Common-sample violation for policy '{pid}': incomplete or missing loss on "
                f"{len(missing_common)} common_days ({missing_common[:5]})"
            )
        completed_total = sum(
            1
            for d in interior_days
            if d in day_map and day_map[d].get("complete") and day_map[d].get("loss_cents") is not None
        )
        policy_coverage[pid] = {
            "completed_days": completed_total,
            "evaluated_days": len(common_days),
            "expected_common_days": len(common_days),
            "skipped_common_days": 0,
            "total_test_days": len(interior_days),
        }

    return {
        "total_interior_days": len(interior_days),
        "common_paired_days": len(common_days),
        "excluded_days_count": len(interior_days) - len(common_days),
        "excluded_dates": [d for d in interior_days if d not in common_set],
        "all_policies_verified_zero_silent_skips": True,
        "policy_coverage": policy_coverage,
    }


def _emp_pmf_from_draws(draws: list[int]) -> list[float]:
    max_k = max(1, max(draws) if draws else 1)
    counts = np.bincount(np.asarray(draws, dtype=int), minlength=max_k + 1)
    probs = counts / max(1, len(draws))
    return [float(p) for p in probs]


def _exact_float_obj_from_draws(
    stage1_cents: int,
    rem_sd_slots: int,
    draws: list[int],
    shortage_penalty_cents: int,
) -> float:
    if not draws:
        return float(stage1_cents)
    mean_shortage = sum(max(0, d - rem_sd_slots) for d in draws) / len(draws)
    return float(stage1_cents) + float(shortage_penalty_cents) * mean_shortage


def _build_synthetic_wave_instance(
    rng: np.random.Generator,
    n_orders: int,
    *,
    markets: tuple[str, ...] = ("Europe", "Pacific Asia"),
) -> tuple[list[dict[str, Any]], dict[str, int], int, dict[str, int]]:
    entries: list[dict[str, Any]] = []
    base_counts: Counter[str] = Counter()
    max_possible_upgrade_cost = 0

    for i in range(n_orders):
        cur_idx = int(rng.integers(0, len(TIERS)))
        cur_mode = TIERS[cur_idx]
        base_counts[cur_mode] += 1
        mkt = markets[int(rng.integers(0, len(markets)))]

        base_loss = int(rng.integers(80, 950))
        options: dict[str, dict[str, Any]] = {}
        fee_accum = 0
        max_order_fee = 0
        for j in range(cur_idx, len(TIERS)):
            m = TIERS[j]
            if j == cur_idx:
                fee = 0
                loss = base_loss
            else:
                fee_accum += int(rng.integers(25, 220))
                fee = fee_accum
                # Upgrading generally lowers risk, occasionally costs slightly more/less
                risk_reduction = int(rng.integers(-60, 420))
                loss = max(5, base_loss - risk_reduction + fee)
                max_order_fee = max(max_order_fee, fee)
            options[m] = {
                "is_upgrade": m != cur_mode,
                "upgrade_cost_cents": fee,
                "expected_loss_cents": loss,
            }
        max_possible_upgrade_cost += max_order_fee
        entries.append(
            {
                "order": {"order_id": f"SYN-{i}"},
                "current_mode": cur_mode,
                "market": mkt,
                "options": options,
            }
        )

    slots = {
        m: int(base_counts[m] + rng.integers(0, 4 if m == "Same Day" else 3))
        for m in TIERS
    }
    if slots["Same Day"] == 0:
        slots["Same Day"] = int(rng.integers(1, 3))
    budget_cents = int(
        rng.integers(max(100, max_possible_upgrade_cost // 3), max(200, max_possible_upgrade_cost + 100))
    )
    market_caps = {m: int(rng.integers(1, n_orders + 1)) for m in markets}
    return entries, slots, budget_cents, market_caps


def _enumerate_feasible_plans(
    entries: list[dict[str, Any]],
    slots: dict[str, int],
    budget_cents: int,
    market_caps: dict[str, int],
    draws: list[int],
    pmf: list[float],
    shortage_penalty_cents: int,
) -> list[dict[str, Any]]:
    option_lists = [list(e["options"].keys()) for e in entries]
    feasible_plans: list[dict[str, Any]] = []
    for combo in itertools.product(*option_lists):
        tier_used: Counter[str] = Counter(combo)
        if any(tier_used[m] > slots[m] for m in TIERS):
            continue
        cost = 0
        stage1 = 0
        mkt_upgrades: Counter[str] = Counter()
        for e, m in zip(entries, combo, strict=True):
            opt = e["options"][m]
            cost += int(opt["upgrade_cost_cents"])
            stage1 += int(opt["expected_loss_cents"])
            if opt["is_upgrade"]:
                mkt_upgrades[e["market"]] += 1
        if cost > budget_cents:
            continue
        if any(mkt_upgrades[mk] > market_caps.get(mk, 0) for mk in mkt_upgrades):
            continue
        rem_sd = int(slots["Same Day"] - tier_used["Same Day"])
        float_obj = _exact_float_obj_from_draws(stage1, rem_sd, draws, shortage_penalty_cents)
        exp_sh, _ = expected_shortage_from_pmf(pmf, rem_sd)
        int_pmf_obj = stage1 + (
            round(shortage_penalty_cents * exp_sh)
            if shortage_penalty_cents > 0 and len(pmf) > 1
            else 0
        )
        feasible_plans.append(
            {
                "chosen": {
                    entries[idx]["order"]["order_id"]: combo[idx] for idx in range(len(entries))
                },
                "stage1_cents": stage1,
                "rem_sd": rem_sd,
                "float_obj_cents": float_obj,
                "int_pmf_obj_cents": int_pmf_obj,
            }
        )
    return feasible_plans


def verify_exact_pmf_vs_saa_equivalence(
    *,
    n_random_instances: int = 1000,
    n_exhaustive_instances: int = 24,
    n_tie_boundary_instances: int = 60,
    seed: int = 2026,
) -> dict[str, Any]:
    """Verify mathematical equivalence between Exact-PMF CP-SAT and explicit S-variable SAA.

    Runs three independent test suites:
    1. `n_random_instances >= 1000` fixed-seed small instances with varied (N, S, lambda, caps).
    2. `n_exhaustive_instances >= 24` brute-force enumerations over every feasible plan.
    3. `n_tie_boundary_instances >= 50` explicit tie/near-tie boundary instances (<= 1 cent).

    Reports true unrounded float objective gaps separately from bounded <= 0.5 cent rounding error.
    """
    if n_random_instances < 1000:
        raise ValueError("n_random_instances must be >= 1000")
    if n_exhaustive_instances < 24:
        raise ValueError("n_exhaustive_instances must be >= 24")
    if n_tie_boundary_instances < 50:
        raise ValueError("n_tie_boundary_instances must be >= 50")

    rng = np.random.default_rng(seed)
    s_choices = (3, 4, 5, 7, 8, 16, 32)
    lambda_choices_cents = (100, 150, 333, 1000, 5000, 15000, 60000)

    # 1. >= 1,000 fixed-seed small random instances
    rand_float_gaps: list[float] = []
    rand_rounding_errors: list[float] = []
    rand_plan_diffs = 0
    rand_rounding_flips = 0
    for _ in range(n_random_instances):
        n_orders = int(rng.integers(3, 9))
        n_scen = int(s_choices[int(rng.integers(0, len(s_choices)))])
        lam_cents = int(lambda_choices_cents[int(rng.integers(0, len(lambda_choices_cents)))])
        entries, slots, budget_cents, market_caps = _build_synthetic_wave_instance(rng, n_orders)
        max_demand = max(2, slots["Same Day"] + 3)
        draws = [int(x) for x in rng.integers(0, max_demand + 1, size=n_scen)]
        emp_pmf = _emp_pmf_from_draws(draws)

        res_saa = _solve_saa_wave(entries, slots, budget_cents, market_caps, draws, lam_cents)
        res_ex = solve_exact_pmf_wave(entries, slots, budget_cents, market_caps, emp_pmf, lam_cents)
        if not (res_saa["feasible"] and res_ex["feasible"]):
            raise RuntimeError("Synthetic equivalence instance unexpectedly infeasible")

        obj_saa = _exact_float_obj_from_draws(
            res_saa["stage1_loss_cents"], res_saa["remaining_sd_slots"], draws, lam_cents
        )
        obj_ex = _exact_float_obj_from_draws(
            res_ex["stage1_loss_cents"], res_ex["remaining_sd_slots"], draws, lam_cents
        )
        gap = abs(obj_ex - obj_saa)
        rand_float_gaps.append(gap)

        exp_sh_ex, _ = expected_shortage_from_pmf(emp_pmf, res_ex["remaining_sd_slots"])
        exact_rec_ex = lam_cents * exp_sh_ex
        rand_rounding_errors.append(abs(round(exact_rec_ex) - exact_rec_ex))

        if res_saa["chosen"] != res_ex["chosen"]:
            rand_plan_diffs += 1
            if gap > 1e-9:
                rand_rounding_flips += 1

    # 2. >= 24 exhaustive brute-force checks
    exh_saa_bf_gaps: list[float] = []
    exh_pmf_bf_int_gaps: list[float] = []
    exh_pmf_bf_float_gaps: list[float] = []
    exh_rounding_errors: list[float] = []
    exh_rounding_flips = 0
    for idx in range(n_exhaustive_instances):
        n_orders = 2 + (idx % 3)  # 2, 3, or 4 orders
        n_scen = int(s_choices[idx % 5])  # 3, 4, 5, 7, 8
        lam_cents = int(lambda_choices_cents[idx % len(lambda_choices_cents)])
        entries, slots, budget_cents, market_caps = _build_synthetic_wave_instance(rng, n_orders)
        draws = [int(x) for x in rng.integers(0, slots["Same Day"] + 3, size=n_scen)]
        emp_pmf = _emp_pmf_from_draws(draws)

        plans = _enumerate_feasible_plans(
            entries, slots, budget_cents, market_caps, draws, emp_pmf, lam_cents
        )
        best_float = min(p["float_obj_cents"] for p in plans)
        best_int_pmf = min(p["int_pmf_obj_cents"] for p in plans)

        res_saa = _solve_saa_wave(entries, slots, budget_cents, market_caps, draws, lam_cents)
        res_ex = solve_exact_pmf_wave(entries, slots, budget_cents, market_caps, emp_pmf, lam_cents)
        if not (res_saa["feasible"] and res_ex["feasible"]):
            raise RuntimeError("Exhaustive equivalence instance unexpectedly infeasible")

        obj_saa = _exact_float_obj_from_draws(
            res_saa["stage1_loss_cents"], res_saa["remaining_sd_slots"], draws, lam_cents
        )
        obj_ex = _exact_float_obj_from_draws(
            res_ex["stage1_loss_cents"], res_ex["remaining_sd_slots"], draws, lam_cents
        )
        exp_sh_ex, _ = expected_shortage_from_pmf(emp_pmf, res_ex["remaining_sd_slots"])
        int_pmf_ex = res_ex["stage1_loss_cents"] + (
            round(lam_cents * exp_sh_ex) if lam_cents > 0 and len(emp_pmf) > 1 else 0
        )

        exh_saa_bf_gaps.append(abs(obj_saa - best_float))
        exh_pmf_bf_int_gaps.append(abs(int_pmf_ex - best_int_pmf))
        exh_pmf_bf_float_gaps.append(abs(obj_ex - best_float))
        exh_rounding_errors.append(abs(round(lam_cents * exp_sh_ex) - lam_cents * exp_sh_ex))
        if abs(obj_ex - obj_saa) > 1e-9:
            exh_rounding_flips += 1

    # 3. >= 50 explicit tie / near-tie boundary cost tests
    tie_saa_bf_gaps: list[float] = []
    tie_pmf_saa_float_gaps: list[float] = []
    tie_rounding_errors: list[float] = []
    tie_flip_count = 0
    # Deterministic boundary configs yielding exact deltas in {0.0, 0.25, 0.33, 0.50, 0.67, 0.75, 1.0} cents
    boundary_specs = [
        # (draws, lam_cents, stage1_upgrade_delta_cents)
        ([0, 1, 2], 100, -67),       # E(r=0)=1.0, E(r=1)=1/3 => diff 66.67c vs -67c => 0.33c
        ([0, 1, 2], 100, -66),       # diff 66.67c vs -66c => 0.67c
        ([0, 0, 1, 2], 101, -50),    # E(r=0)=0.75*101=75.75, E(r=1)=25.25 => diff 50.50c vs -50c => 0.50c
        ([0, 0, 1, 2], 100, -50),    # E(r=0)=75, E(r=1)=25 => diff 50.0c vs -50c => exact 0.0c tie
        ([0, 1, 1, 2], 101, -75),    # E(r=0)=101, E(r=1)=25.25 => diff 75.75c vs -75c => 0.75c
        ([0, 1, 1, 2], 101, -76),    # diff 75.75c vs -76c => 0.25c
        ([0, 1, 2, 2], 100, -75),    # E(r=0)=125, E(r=1)=50 => diff 75.0c vs -75c => exact 0.0c tie
        ([0, 0, 1, 1, 2], 102, -41), # E(r=0)=81.6, E(r=1)=20.4 => diff 61.2c vs -41c -> try exact 1c boundary
        ([0, 1, 1, 2, 3], 102, -82), # E(r=0)=1.4*102=142.8, E(r=1)=0.6*102=61.2 => diff 81.6c vs -82c => 0.40c
        ([0, 0, 0, 1], 100, -24),    # E(r=0)=25, E(r=1)=0 => diff 25.0c vs -24c => 1.0c
    ]
    for idx in range(n_tie_boundary_instances):
        draws, lam_cents, d_stage1 = boundary_specs[idx % len(boundary_specs)]
        base_loss = 300 + (idx % 7) * 25
        upgrade_fee = 50 + (idx % 5) * 10
        entries = [
            {
                "order": {"order_id": f"TIE-{idx}-0"},
                "current_mode": "Standard Class",
                "market": "Europe",
                "options": {
                    "Standard Class": {
                        "is_upgrade": False,
                        "upgrade_cost_cents": 0,
                        "expected_loss_cents": base_loss,
                    },
                    "Same Day": {
                        "is_upgrade": True,
                        "upgrade_cost_cents": upgrade_fee,
                        "expected_loss_cents": base_loss + d_stage1,
                    },
                },
            },
            {
                "order": {"order_id": f"TIE-{idx}-1"},
                "current_mode": "Second Class",
                "market": "Pacific Asia",
                "options": {
                    "Second Class": {
                        "is_upgrade": False,
                        "upgrade_cost_cents": 0,
                        "expected_loss_cents": 200,
                    },
                    "First Class": {
                        "is_upgrade": True,
                        "upgrade_cost_cents": 14,
                        "expected_loss_cents": 214,
                    },
                },
            },
        ]
        slots = {"Standard Class": 1, "Second Class": 1, "First Class": 1, "Same Day": 1}
        budget_cents = upgrade_fee + 50
        market_caps = {"Europe": 1, "Pacific Asia": 1}
        emp_pmf = _emp_pmf_from_draws(draws)

        plans = _enumerate_feasible_plans(
            entries, slots, budget_cents, market_caps, draws, emp_pmf, lam_cents
        )
        best_float = min(p["float_obj_cents"] for p in plans)

        res_saa = _solve_saa_wave(entries, slots, budget_cents, market_caps, draws, lam_cents)
        res_ex = solve_exact_pmf_wave(entries, slots, budget_cents, market_caps, emp_pmf, lam_cents)
        obj_saa = _exact_float_obj_from_draws(
            res_saa["stage1_loss_cents"], res_saa["remaining_sd_slots"], draws, lam_cents
        )
        obj_ex = _exact_float_obj_from_draws(
            res_ex["stage1_loss_cents"], res_ex["remaining_sd_slots"], draws, lam_cents
        )
        tie_saa_bf_gaps.append(abs(obj_saa - best_float))
        gap = abs(obj_ex - obj_saa)
        tie_pmf_saa_float_gaps.append(gap)

        exp_sh_ex, _ = expected_shortage_from_pmf(emp_pmf, res_ex["remaining_sd_slots"])
        tie_rounding_errors.append(abs(round(lam_cents * exp_sh_ex) - lam_cents * exp_sh_ex))
        if gap > 1e-9:
            tie_flip_count += 1

    all_gaps = rand_float_gaps + exh_pmf_bf_float_gaps + tie_pmf_saa_float_gaps
    all_round_errs = rand_rounding_errors + exh_rounding_errors + tie_rounding_errors
    total_tie_flips = rand_rounding_flips + exh_rounding_flips + tie_flip_count
    total_instances = n_random_instances + n_exhaustive_instances + n_tie_boundary_instances

    return {
        "seed": seed,
        "random_instances_tested": n_random_instances,
        "exhaustive_instances_tested": n_exhaustive_instances,
        "tie_boundary_instances_tested": n_tie_boundary_instances,
        "total_instances_tested": total_instances,
        "saa_vs_bruteforce_max_float_gap_cents": round(
            float(max(exh_saa_bf_gaps + tie_saa_bf_gaps)), 9
        ),
        "exact_pmf_vs_bruteforce_int_max_gap_cents": round(float(max(exh_pmf_bf_int_gaps)), 9),
        "exact_pmf_vs_saa_mean_float_gap_cents": round(float(np.mean(all_gaps)), 6),
        "exact_pmf_vs_saa_max_float_gap_cents": round(float(max(all_gaps)), 6),
        "random_suite_max_float_gap_cents": round(float(max(rand_float_gaps)), 6),
        "random_suite_plan_diff_count": rand_plan_diffs,
        "tie_boundary_max_float_gap_cents": round(float(max(tie_pmf_saa_float_gaps)), 6),
        "tie_boundary_flip_count": tie_flip_count,
        "cent_rounding_error_report": {
            "mean_abs_cents": round(float(np.mean(all_round_errs)), 6),
            "max_abs_cents": round(float(max(all_round_errs)), 6),
            "theoretical_bound_cents": 0.5,
            "tie_flip_count": total_tie_flips,
            "tie_flip_rate_pct": round(total_tie_flips / total_instances * 100.0, 2),
        },
        "equivalence_verified": (
            max(exh_saa_bf_gaps + tie_saa_bf_gaps) < 1e-6
            and max(exh_pmf_bf_int_gaps) < 1e-6
            and max(all_gaps) <= 1.0 + 1e-9
            and max(all_round_errs) <= 0.5 + 1e-9
        ),
    }

