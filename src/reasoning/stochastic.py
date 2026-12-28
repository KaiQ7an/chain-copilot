"""Probabilistic demand forecasting, Monte Carlo future-order simulation,
and Two-Stage Stochastic Programming (SAA CP-SAT) for online wave dispatch.

Design & leakage guarantees:
1. All demand models and Monte Carlo bootstrap pools are fitted STRICTLY on the
   training split (`order_date < val_min - 7 days`), matching `src.reasoning.dispatch`.
2. Wave decisions at cutoff `end in (7, 15, 23)` observe ONLY orders arrived up to
   `end` and the day-of-week; zero future-wave orders or test outcomes leak in.
3. Monte Carlo scenario generation uses an explicit `np.random.Generator(PCG64(seed))`
   so every run is 100% bit-reproducible for a given `(day, end, seed, n_scenarios)`.
4. Stage-1 (here-and-now) and Stage-2 (shortage recourse) are solved jointly in exact
   integer arithmetic via Google OR-Tools CP-SAT (`S * Loss_cents + sum_s lambda_cents * u_s`).
"""

from __future__ import annotations

import json
import math
import time
from collections import Counter
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
from ortools.sat.python import cp_model

from src.config import settings
from src.data.leakage_audit import SHIPPING_MODE_TIERS as TIERS
from src.reasoning.dispatch import (
    ENDS,
    MODE,
    SLA,
    Policy,
    dispatch,
    inputs,
    matrix,
    policy,
)

# Empirical Bayes shrinkage pseudo-count for weekday-conditioned demand models
SHRINKAGE_PRIOR_DAYS = 14.0


def _negbin_or_poisson_pmf(mean: float, var: float, max_k: int = 30) -> list[float]:
    """Return exact discrete PMF for k = 0..max_k using Negative Binomial (if overdispersed)
    or Poisson (if var <= mean), normalized to sum to 1.0."""
    mu = max(1e-6, float(mean))
    v = float(var)
    ks = np.arange(max_k + 1, dtype=int)

    if v > mu + 1e-6:
        # Negative Binomial: mean = mu, var = mu + mu^2 / r  =>  r = mu^2 / (v - mu)
        r = (mu * mu) / (v - mu)
        p = r / (r + mu)  # success probability
        log_probs = np.array(
            [
                math.lgamma(k + r)
                - math.lgamma(r)
                - math.lgamma(k + 1)
                + r * math.log(p)
                + k * math.log(1.0 - p)
                for k in ks
            ],
            dtype=float,
        )
    else:
        log_probs = np.array(
            [k * math.log(mu) - mu - math.lgamma(k + 1) for k in ks],
            dtype=float,
        )

    probs = np.exp(log_probs - np.max(log_probs))
    probs /= probs.sum()
    return [float(x) for x in probs]


def pmf_quantile(pmf: list[float], q: float) -> int:
    """Smallest integer k such that CDF(k) >= q."""
    cdf = 0.0
    for k, p in enumerate(pmf):
        cdf += p
        if cdf >= q - 1e-12:
            return k
    return len(pmf) - 1


def discrete_crps(pmf: list[float], actual: int) -> float:
    """Exact Continuous Ranked Probability Score for a discrete count distribution:
    CRPS(F, y) = sum_{k=0}^{K} (F(k) - 1{k >= y})^2."""
    max_k = max(len(pmf) - 1, int(actual))
    cdf = 0.0
    total = 0.0
    for k in range(max_k + 1):
        if k < len(pmf):
            cdf += pmf[k]
        indicator = 1.0 if k >= actual else 0.0
        total += (cdf - indicator) ** 2
    return float(total)


def pinball_loss(actual: float, q_pred: float, q: float) -> float:
    diff = actual - q_pred
    return float(max(q * diff, (q - 1.0) * diff))


@lru_cache(maxsize=1)
def demand_artifacts() -> dict[str, Any]:
    """Fit probabilistic remaining-day Same Day demand models strictly on training split."""
    prep = json.loads((settings.artifacts_path / "data_prep_report.json").read_text())
    if prep["data_source"] != "kaggle_dataco_real_csv":
        raise ValueError("Requires the public DataCo split")

    train = pd.read_csv(
        settings.processed_path / "train.csv",
        usecols=["Order Id", MODE, SLA, "order_date", "order_hour", "Market", "Sales"],
    )
    boundary = pd.Timestamp(prep["splits"]["val_calibration"]["date_min"])
    train = train[pd.to_datetime(train.order_date) < boundary - pd.Timedelta(days=7)].copy()

    dates = train["order_date"].str[:10]
    interior_days = sorted(dates.unique())[1:-1]
    day_index = pd.Index(interior_days, name="day")
    day_dow = pd.to_datetime(day_index).day_of_week.to_numpy()

    # Build daily remaining-Same-Day count tables for each wave boundary
    pooled_models: dict[int, dict[str, Any]] = {}
    weekday_models: dict[tuple[int, int], dict[str, Any]] = {}
    empirical_quantiles: dict[int, dict[str, int]] = {}

    for end in ENDS:
        if end == 23:
            pmf_zero = [1.0]
            pooled_models[end] = {
                "family": "degenerate_zero",
                "mean": 0.0,
                "var": 0.0,
                "n_days": len(interior_days),
                "pmf": pmf_zero,
                "quantiles": {"p50": 0, "p80": 0, "p90": 0, "p95": 0, "p99": 0},
            }
            empirical_quantiles[end] = {
                f"p{q}": 0 for q in (50, 75, 80, 85, 90, 95, 99)
            }
            for dow in range(7):
                weekday_models[(end, dow)] = dict(pooled_models[end])
            continue

        future_sd = train[(train[MODE] == "Same Day") & (train["order_hour"] > end)]
        counts = (
            future_sd.groupby(future_sd["order_date"].str[:10])
            .size()
            .reindex(day_index, fill_value=0)
        )
        vals = counts.to_numpy(dtype=float)
        p_mean = float(vals.mean())
        p_var = float(vals.var(ddof=1)) if len(vals) > 1 else p_mean
        max_k = max(25, int(vals.max()) + 12)
        p_pmf = _negbin_or_poisson_pmf(p_mean, p_var, max_k=max_k)

        pooled_models[end] = {
            "family": "negative_binomial" if p_var > p_mean + 1e-6 else "poisson",
            "mean": round(p_mean, 4),
            "var": round(p_var, 4),
            "dispersion_ratio": round(p_var / max(1e-6, p_mean), 4),
            "n_days": len(vals),
            "pmf": p_pmf,
            "quantiles": {
                f"p{int(q * 100)}": pmf_quantile(p_pmf, q) for q in (0.50, 0.80, 0.90, 0.95, 0.99)
            },
        }
        empirical_quantiles[end] = {
            f"p{int(q * 100)}": int(counts.quantile(q, interpolation="higher"))
            for q in (0.50, 0.75, 0.80, 0.85, 0.90, 0.95, 0.99)
        }

        # Weekday-conditioned model with Empirical Bayes shrinkage toward pooled (end,)
        for dow in range(7):
            sub = vals[day_dow == dow]
            n_sub = len(sub)
            w = n_sub / (n_sub + SHRINKAGE_PRIOR_DAYS)
            raw_mean = float(sub.mean()) if n_sub > 0 else p_mean
            raw_var = float(sub.var(ddof=1)) if n_sub > 1 else p_var
            shrunk_mean = w * raw_mean + (1.0 - w) * p_mean
            shrunk_var = w * raw_var + (1.0 - w) * p_var
            w_pmf = _negbin_or_poisson_pmf(shrunk_mean, shrunk_var, max_k=max_k)
            weekday_models[(end, dow)] = {
                "family": "negative_binomial" if shrunk_var > shrunk_mean + 1e-6 else "poisson",
                "mean": round(shrunk_mean, 4),
                "var": round(shrunk_var, 4),
                "dispersion_ratio": round(shrunk_var / max(1e-6, shrunk_mean), 4),
                "n_days": int(n_sub),
                "pmf": w_pmf,
                "quantiles": {
                    f"p{int(q * 100)}": pmf_quantile(w_pmf, q)
                    for q in (0.50, 0.80, 0.90, 0.95, 0.99)
                },
            }

    # Training-only bootstrap pool of future Same Day order values & markets per wave boundary
    # Used for Monte Carlo future order simulation (zero test data leakage!)
    future_pools: dict[int, dict[str, Any]] = {}
    for end in ENDS:
        sub = train[(train[MODE] == "Same Day") & (train["order_hour"] > end)]
        future_pools[end] = {
            "sales": sub["Sales"].to_numpy(dtype=float),
            "markets": sub["Market"].astype(str).to_numpy(),
            "hours": sub["order_hour"].to_numpy(dtype=int),
            "n_pool": len(sub),
        }

    return {
        "train_interior_days": len(interior_days),
        "train_cutoff_boundary": str(boundary - pd.Timedelta(days=7)),
        "pooled_models": pooled_models,
        "weekday_models": weekday_models,
        "empirical_quantiles": empirical_quantiles,
        "future_pools": future_pools,
    }


def forecast_remaining_demand(
    day: str, end: int, *, weekday_aware: bool = True
) -> dict[str, Any]:
    """Return probabilistic forecast of remaining-day Same Day demand after wave `end`."""
    art = demand_artifacts()
    dow = int(pd.Timestamp(day).day_of_week)
    model = art["weekday_models"][(end, dow)] if weekday_aware else art["pooled_models"][end]
    return {
        "day": day,
        "dayofweek": dow,
        "end": end,
        "weekday_aware": weekday_aware,
        **model,
    }


def simulate_future_scenarios(
    day: str,
    end: int,
    *,
    n_scenarios: int = 128,
    seed: int = 42,
    weekday_aware: bool = True,
) -> dict[str, Any]:
    """Monte Carlo simulation of remaining-day Same Day arrivals and order attributes.

    Draws `n_scenarios` counts from the training-fitted discrete PMF and bootstraps
    simulated order sales/markets strictly from the training future-wave pool.
    """
    fc = forecast_remaining_demand(day, end, weekday_aware=weekday_aware)
    if end == 23:
        return {
            "day": day,
            "end": end,
            "n_scenarios": n_scenarios,
            "seed": seed,
            "demand_counts": [0] * n_scenarios,
            "mean_demand": 0.0,
            "p50": 0,
            "p90": 0,
            "p95": 0,
            "max_demand": 0,
            "mean_simulated_sales_usd": 0.0,
        }

    # Deterministic per-(day, end, seed) RNG so wave decisions never depend on call order
    day_int = int(day.replace("-", ""))
    rng = np.random.default_rng(int(seed) * 1000003 + day_int * 31 + int(end))

    pmf = np.asarray(fc["pmf"], dtype=float)
    pmf = pmf / pmf.sum()
    support = np.arange(len(pmf), dtype=int)
    counts = rng.choice(support, size=n_scenarios, replace=True, p=pmf)

    # Bootstrap simulated future Same Day order sales from training pool
    pool = demand_artifacts()["future_pools"][end]
    sales_pool = pool["sales"]
    sim_sales_totals = []
    for c in counts:
        if c > 0 and len(sales_pool) > 0:
            drawn_sales = rng.choice(sales_pool, size=int(c), replace=True)
            sim_sales_totals.append(float(drawn_sales.sum()))
        else:
            sim_sales_totals.append(0.0)

    return {
        "day": day,
        "end": end,
        "n_scenarios": int(n_scenarios),
        "seed": int(seed),
        "demand_counts": [int(x) for x in counts],
        "mean_demand": round(float(np.mean(counts)), 3),
        "p50": int(np.percentile(counts, 50)),
        "p90": int(np.percentile(counts, 90)),
        "p95": int(np.percentile(counts, 95)),
        "max_demand": int(np.max(counts)),
        "mean_simulated_sales_usd": round(float(np.mean(sim_sales_totals)), 2),
    }


_CP_STATUS_NAMES: dict[int, str] = {
    cp_model.OPTIMAL: "OPTIMAL",
    cp_model.FEASIBLE: "FEASIBLE",
    cp_model.INFEASIBLE: "INFEASIBLE",
    cp_model.MODEL_INVALID: "MODEL_INVALID",
    cp_model.UNKNOWN: "UNKNOWN",
}

DEFAULT_SHORTAGE_PENALTY_USD = 600.0


def _solve_saa_wave(
    entries: list[dict[str, Any]],
    slots: dict[str, int],
    budget_cents: int,
    market_caps: dict[str, int],
    scenario_sd_demands: list[int],
    shortage_penalty_cents: int,
    *,
    max_time_seconds: float = 5.0,
) -> dict[str, Any]:
    """Solve Two-Stage SAA CP-SAT for a single wave in exact integer arithmetic.

    Stage 1 (here-and-now): x[i, m] in {0, 1} for each arrived order i and eligible tier m.
    Stage 2 (recourse across S MC scenarios):
        u_s >= D_s - remaining_sd_slots,  u_s >= 0
    Exact integer objective:
        min  S * sum_{i, m} Loss_{i,m} * x_{i,m}  +  sum_{s=1}^S shortage_penalty_cents * u_s
    """
    t0 = time.perf_counter()
    model = cp_model.CpModel()
    x: dict[tuple[int, str], cp_model.IntVar] = {}

    for i, e in enumerate(entries):
        modes = list(e["options"].keys())
        for m in modes:
            x[(i, m)] = model.NewBoolVar(f"x_{i}_{TIERS.index(m)}")
        model.Add(sum(x[(i, m)] for m in modes) == 1)

    # Hard tier capacities for this wave
    for m in TIERS:
        m_vars = [x[(i, m)] for i in range(len(entries)) if (i, m) in x]
        if m_vars:
            model.Add(sum(m_vars) <= int(slots[m]))

    # Hard remaining daily budget (exact cents)
    model.Add(
        sum(
            int(entries[i]["options"][m]["upgrade_cost_cents"]) * var
            for (i, m), var in x.items()
        )
        <= int(budget_cents)
    )

    # Hard per-market express upgrade limits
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

    # Stage-1 objective (exact cents)
    stage1_loss_expr = sum(
        int(entries[i]["options"][m]["expected_loss_cents"]) * var
        for (i, m), var in x.items()
    )

    # Stage-2 recourse variables (only when future scenarios & positive shortage penalty exist)
    s_count = max(1, len(scenario_sd_demands))
    sd_used_expr = sum(x[(i, "Same Day")] for i in range(len(entries)) if (i, "Same Day") in x)
    rem_sd_var = model.NewIntVar(0, max(0, int(slots["Same Day"])), "rem_sd")
    model.Add(rem_sd_var == int(slots["Same Day"]) - sd_used_expr)

    shortage_vars: list[cp_model.IntVar] = []
    if shortage_penalty_cents > 0 and scenario_sd_demands and max(scenario_sd_demands) > 0:
        for s_idx, d_s in enumerate(scenario_sd_demands):
            u_s = model.NewIntVar(0, int(d_s), f"u_{s_idx}")
            model.Add(u_s >= int(d_s) - rem_sd_var)
            shortage_vars.append(u_s)
        model.Minimize(
            s_count * stage1_loss_expr
            + sum(int(shortage_penalty_cents) * u_s for u_s in shortage_vars)
        )
    else:
        model.Minimize(stage1_loss_expr)

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(max_time_seconds)
    solver.parameters.num_search_workers = 1  # Deterministic single-thread solve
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
            ]
            if not reasons:
                reasons = ["Combined wave budget, tier slots, and market limits are infeasible."]
        elif status == cp_model.MODEL_INVALID:
            reasons = ["CP-SAT reported MODEL_INVALID (check integer bounds or constraints)."]
        else:
            reasons = [
                f"CP-SAT returned {status_name} (solver time/search limit reached; not proven infeasible)."
            ]
        return {
            "status": status_name,
            "feasible": False,
            "runtime_ms": ms,
            "reason": reasons,
            "chosen": {},
            "stage1_loss_cents": None,
            "expected_shortage": None,
            "shortage_prob": None,
            "remaining_sd_slots": None,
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
    shortages = [max(0, d - rem_sd) for d in scenario_sd_demands] if scenario_sd_demands else [0]
    exp_shortage = float(np.mean(shortages))
    shortage_prob = float(np.mean([1.0 if sh > 0 else 0.0 for sh in shortages]))

    return {
        "status": "OPTIMAL" if status == cp_model.OPTIMAL else "FEASIBLE",
        "feasible": True,
        "runtime_ms": ms,
        "reason": [],
        "chosen": chosen,
        "stage1_loss_cents": stage1_cents,
        "expected_shortage": round(exp_shortage, 4),
        "shortage_prob": round(shortage_prob, 4),
        "remaining_sd_slots": rem_sd,
    }


def dispatch_stochastic(
    day: str,
    rows: list[dict[str, Any]],
    rates: dict[Any, Any],
    config: Policy,
    *,
    shortage_penalty_usd: float = DEFAULT_SHORTAGE_PENALTY_USD,
    n_scenarios: int = 128,
    seed: int = 42,
    weekday_aware: bool = True,
) -> dict[str, Any]:
    """Run irreversible 3-wave dispatch using Two-Stage Stochastic CP-SAT (SAA).

    Strictly obeys the same physical rules as `src.reasoning.dispatch.dispatch`:
    - Only arrived orders in wave `end` are visible.
    - Committed waves cannot be revoked.
    - Budget, tier slots, and per-market express caps carry forward atomically.
    - Stops without consuming resources if a wave is infeasible.
    """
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

        # Simulate remaining-day Same Day arrivals strictly from training-fitted model
        sim = simulate_future_scenarios(
            day,
            end,
            n_scenarios=n_scenarios,
            seed=seed,
            weekday_aware=weekday_aware,
        )
        res = _solve_saa_wave(
            entries=entries,
            slots=slots,
            budget_cents=budget,
            market_caps=caps,
            scenario_sd_demands=sim["demand_counts"],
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
            "mc_mean_future_sd": sim["mean_demand"],
            "mc_p90_future_sd": sim["p90"],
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
            raise RuntimeError("Stochastic wave resource or objective reconciliation failed")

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


def compare_day_stochastic(
    day: str,
    config: Policy | None = None,
    *,
    shortage_penalty_usd: float = DEFAULT_SHORTAGE_PENALTY_USD,
    n_scenarios: int = 128,
    seed: int = 42,
) -> dict[str, Any]:
    """Compare Wave CP-SAT, Static p90 Reserve CP-SAT, Two-Stage Stochastic SAA CP-SAT,
    and Full-Day Oracle on a single test day, alongside probabilistic demand forecasts."""
    cfg = config or policy()
    rates, reserves, days = inputs()
    if day not in days:
        raise ValueError("Day outside test split")
    rows = days[day]

    forecasts = {
        str(end): {
            "forecast": forecast_remaining_demand(day, end, weekday_aware=True),
            "simulation": simulate_future_scenarios(
                day, end, n_scenarios=n_scenarios, seed=seed, weekday_aware=True
            ),
            "actual_remaining_sd": int(
                sum(r[MODE] == "Same Day" and r["order_hour"] > end for r in rows)
            ),
        }
        for end in (7, 15)
    }

    return {
        "day": day,
        "dayofweek": int(pd.Timestamp(day).day_of_week),
        "orders": len(rows),
        "config": cfg.model_dump(),
        "stochastic_params": {
            "shortage_penalty_usd": shortage_penalty_usd,
            "n_scenarios": n_scenarios,
            "seed": seed,
            "weekday_aware": True,
        },
        "demand_forecasts": forecasts,
        "cp": dispatch(rows, rates, cfg, "cp_sat"),
        "protected": dispatch(rows, rates, cfg, "cp_sat", reserve=reserves),
        "saa": dispatch_stochastic(
            day,
            rows,
            rates,
            cfg,
            shortage_penalty_usd=shortage_penalty_usd,
            n_scenarios=n_scenarios,
            seed=seed,
            weekday_aware=True,
        ),
        "oracle": dispatch(rows, rates, cfg, "cp_sat", oracle=True),
    }
