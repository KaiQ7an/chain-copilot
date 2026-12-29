"""Historical joint replay. Run one scenario per process, then aggregate."""

import itertools
import json
import math
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path
from time import perf_counter
from unittest.mock import patch

import numpy as np
import ortools
import scipy
from scipy.stats import wilcoxon

from src.config import settings as s
from src.optimization import online_allocation as oa
from src.reasoning import forecast_ablation as fa
from src.reasoning import remediation_ablation_support as rem
from src.reasoning.experiment_registry import Experiment, dataset_digest, git_commit, save_registry
from src.reasoning.temporal_validation import check_resources

OUT = Path("docs/audit/v32_joint_ablation.json")
TEMP = Path(".audit")
SCENARIOS = [*fa.cv.STRESS_SCENARIOS, "combined"]
PACE = "dynamic_budget_pacing"
BASE = "myopic_online"
CASH = "cash_oracle"
NAMES = [*oa.ALL_POLICY_NAMES, "offline_clairvoyant_exact", CASH, "flat_pacing", "priced_pacing"]
BUF = fa.fixed_standby_buffers(24)
ARGS = {"prebooked_buffers": BUF, "reservation_cost_usd": 192.0}
MILP = rem.milp
GEN = rem.generate_action_options
PACER = oa._decide_dynamic_budget_pacing


def cash_options(order, **kwargs):
    opts = GEN(order, **kwargs)
    p = order["selling_rate"] * rem.UNFULFILLED_PENALTY_FACTOR[order["customer_priority"]]
    # The solver charges p+50 if unresolved. Add the same constant to shipped alternatives.
    for opt in opts:
        opt["solver_obj_cost_usd"] = (
            order["buying_rate"]
            + opt["extra_cost_usd"]
            + opt["sla_penalty_usd"]
            + 50
            + p
            - round(p, 2)
        )
    return opts


def priced(order, opts, pools, init, state, prior, cfg):
    marked = [
        {
            **o,
            "solver_obj_cost_usd": o["solver_obj_cost_usd"]
            + oa._option_dual_surcharge(order, o, prior.dual_prior),
        }
        for o in opts
    ]
    pick = PACER(order, marked, pools, init, state, prior, cfg)
    return None if pick is None else opts[marked.index(pick)]


def run(sc):
    TEMP.mkdir(exist_ok=True)
    configs = (
        json.loads((TEMP / "locked.json").read_text())
        if (TEMP / "locked.json").exists()
        else json.loads(OUT.read_text())["configs"]
    )
    iso = fa.iso
    root = s.processed_path
    lock = iso.lock_policy(root, s.raw_dataco_path, backend="cp_sat")
    rates = lock["rates"]
    history = iso.panel(lock["validation_frame"], rates)
    test = iso.interior(iso.read_split(root, "test"))
    iso.check_separation(lock["validation_frame"], test)
    panel = iso.panel(test, rates)
    shocks = iso.stress_draws(list(panel), 2028)
    rows = {k: [] for k in NAMES}
    lat = {k: [] for k in rows}
    caches = {}
    flat = None
    for day, orders in panel.items():
        kw = {}
        for name in SCENARIOS[1:5] if sc == "combined" else [sc]:
            kw.update(fa.cv._day_shock_kwargs(name, shocks[day]))
        cap = kw.get("capacity_overrides", {})
        mult = cap.get("slot_multiplier", 1)
        cancel = kw.get("sailing_cancelled", False)
        pools = rem._resolve_effective_pools(
            capacity_overrides=cap,
            prebooked_buffers=BUF,
            budget_override_usd=None,
            sailing_cancelled=cancel,
        )
        dc, ds = caches.setdefault(cancel, ({}, {}))
        prior = oa.build_historical_prior(
            history,
            init_pools=pools,
            primary_slot_caps={
                k: max(1, math.floor(v * mult)) for k, v in rem.PRIMARY_SLOT_CAPS.items()
            },
            primary_cbm_caps={k: round(v * mult, 2) for k, v in rem.PRIMARY_CBM_CAPS.items()},
            sailing_cancelled=cancel,
            rate_multipliers=kw.get("rate_multipliers"),
            dual_cache=dc,
            day_summary_cache=ds,
        )
        assert prior.last_day < day
        if flat is None:
            flat = replace(
                prior,
                intraday_hour_counts=np.full(24, prior.mean_daily_exceptions / 24),
                intraday_hour_cdf=np.arange(1, 25) / 24,
            )
        for name, records in rows.items():
            gaps = []

            def tracked(name=name, gaps=gaps, **args):
                if name == CASH:
                    args["options"] = {"mip_rel_gap": 0.0}
                result = MILP(**args)
                gaps.append(float(result.mip_gap))
                return result

            policy = configs.get(name, configs[PACE] if name.endswith("_pacing") else None)
            policy = (
                oa.PolicyConfig(**policy)
                if policy
                else ("offline_clairvoyant_exact" if name == CASH else name)
            )
            start = perf_counter()
            with (
                patch.object(rem, "milp", tracked),
                patch.object(rem, "generate_action_options", cash_options if name == CASH else GEN),
                patch.object(
                    oa,
                    "_decide_dynamic_budget_pacing",
                    priced if name == "priced_pacing" else PACER,
                ),
            ):
                r = oa.solve_day_online_policy(
                    day,
                    orders,
                    policy=policy,
                    prior=flat if name == "flat_pacing" else prior,
                    **ARGS,
                    **kw,
                )
            ms = (perf_counter() - start) * 1000
            check_resources(r)
            if sc == "nominal" and name == BASE:
                ref = fa.solve_day_remediation_online(
                    day, orders, arrival_mode="online_sequential", **ARGS
                )
                for key in (
                    "normal_allocation",
                    "remediation_actions",
                    "unresolved_orders",
                    "accounting",
                ):
                    assert ref[key] == r[key]
            lat[name].extend(r["decision_latencies_ms"])
            records.append(
                {
                    **r["accounting"],
                    "day": day,
                    "ms": ms,
                    "status": r["solver_status"],
                    "gap": max(gaps, default=None),
                    "vip": r["vip_total_count"],
                    "vf": r["vip_fulfilled_count"],
                    "obj": r["solver_obj_total_usd"],
                    "budget": pools["daily_remediation_budget_usd"],
                    "slots": sum(pools["total_slots"].values()),
                }
            )
        history[day] = orders
    periods = [
        [str(df.day.min()), str(df.day.max())]
        for df in (lock["train"], lock["validation_frame"], test)
    ]
    (TEMP / f"joint_{sc}.json").write_text(json.dumps([rows, lat, periods, configs]))


def verify_risk():
    """Compare the risk MILP with default and zero relative gaps on the nominal panel."""
    iso = fa.iso
    lock = iso.lock_policy(s.processed_path, s.raw_dataco_path, backend="cp_sat")
    panel = iso.panel(iso.interior(iso.read_split(s.processed_path, "test")), lock["rates"])
    records = {}
    for d, orders in panel.items():
        values = {}
        for label, options in (("default", {}), ("strict", {"mip_rel_gap": 0.0})):

            def capture(options=options, values=values, label=label, **args):
                res = MILP(**args, options=options)
                values[label] = {"objective": float(res.fun), "gap": float(res.mip_gap)}
                return res

            with patch.object(rem, "milp", capture):
                result = oa.solve_day_online_policy(
                    d, orders, policy="offline_clairvoyant_exact", **ARGS
                )
            values[label]["telemetry_J"] = result["solver_obj_total_usd"]
        records[d] = values
    return records


def aggregate():
    seed = 2026032
    idx = (np.random.default_rng(seed).integers(147, size=(10000, 21, 1)) + np.arange(7)) % 147

    def contrast(before, after):
        diff = before - after
        lo, hi = np.quantile(diff[idx].mean(axis=(1, 2)), [0.025, 0.975])
        return [round(float(x), 2) for x in (diff.mean(), lo, hi)]

    digest = dataset_digest(
        [s.processed_path / f"{k}.csv" for k in ("train", "val", "test")] + [s.raw_dataco_path]
    )
    commit = git_commit()
    experiments = []
    report = {"block_length": 7, "draws": 10000, "bootstrap_seed": seed, "scenarios": {}}
    report["nominal_risk_check"] = verify_risk()
    for sc in SCENARIOS:
        rows, lat, periods, configs = json.loads((TEMP / f"joint_{sc}.json").read_text())
        report["configs"] = configs
        costs = {n: np.array([r["total_cost_usd"] for r in rr]) for n, rr in rows.items()}
        summary = {}
        for n, rr in rows.items():
            assert len(rr) == 147 and [r["day"] for r in rr] == [r["day"] for r in rows[BASE]]

            def total(key, rr=rr):
                return sum(r[key] for r in rr)

            c = costs[n]
            assert np.all(c >= costs[CASH] - 0.001)
            gaps = [r["gap"] for r in rr if r["gap"] is not None]
            gap = max(gaps, default=None)
            if n == CASH:
                assert gap < 1e-8
            is_online = n in oa.ONLINE_POLICY_NAMES or n.endswith("_pacing")
            solver = "online rule" if is_online else f"CP-SAT {ortools.__version__}"
            if n in (CASH, "offline_clairvoyant_exact", "rolling_horizon_mpc"):
                solver = f"SciPy HiGHS {scipy.__version__}"
            experiments.append(
                Experiment(
                    f"{sc}.{n}",
                    commit,
                    digest,
                    *periods,
                    2028,
                    solver,
                    dict(Counter(r["status"] for r in rr)),
                    round(total("ms"), 2),
                    total("obj") if n != CASH else round(c.sum(), 2),
                    gap,
                    {
                        "study": "historical_reanalysis",
                        "parameter_source": "simulated_assumption",
                        "standby": 24,
                        "daily_fee": 192,
                        "scenario": sc,
                        "policy": n,
                        "generator": "deterministic_streaming",
                    },
                )
            )
            base = costs[BASE]

            def recovery(ref, base=base, c=c, costs=costs):
                return 100 * (base - c).mean() / (base - costs[ref]).mean()

            stats = {
                "mean": c.mean(),
                "cvar95": fa.cv.compute_discrete_cvar95(c.tolist()),
                "fulfillment_pct": 100 * (1 - total("unresolved_count") / total("total_orders")),
                "vip_pct": 100 * total("vf") / total("vip"),
                "budget_pct": 100 * total("total_remediation_cost_usd") / total("budget"),
                "slot_pct": 100 * total("remediated_count") / total("slots"),
                "unused_slots_day": (total("slots") - total("remediated_count")) / 147,
                "unused_budget_day": (total("budget") - total("total_remediation_cost_usd")) / 147,
                "regret": (c - costs[CASH]).mean(),
                "recovery_pct": recovery(CASH),
                "reported_basis_recovery_pct": recovery("offline_clairvoyant"),
                "mean_J": total("obj") / 147,
                "orders": total("total_orders"),
                "days_cheaper_than_cp": int((c < costs["offline_clairvoyant"]).sum()),
                "day_p95_ms": np.percentile([r["ms"] for r in rr], 95),
                "nonzero_gap_days": sum(g > 1e-10 for g in gaps),
                "violations": 0,
            }
            summary[n] = {k: round(float(v), 5) for k, v in stats.items()}
            summary[n]["decision_p95_ms"] = (
                round(float(np.percentile(lat[n], 95)), 5) if lat[n] else None
            )
            summary[n]["savings_ci"] = contrast(base, c)
            for ref in (BASE, "online_wave_8h"):
                d = c - costs[ref]
                nz = d[abs(d) > 1e-9]
                summary[n]["p_vs_" + ref] = float(wilcoxon(nz).pvalue) if len(nz) else None
            summary[n]["daily_cost"] = c.tolist()
            summary[n]["daily_status_gap_ms"] = [
                [r["status"], r["gap"], round(r["ms"], 3)] for r in rr
            ]
        chain = [BASE, "flat_pacing", PACE, "priced_pacing"]
        report["scenarios"][sc] = {
            "days": [r["day"] for r in rows[BASE]],
            "policies": summary,
            "ablation": {b: contrast(costs[a], costs[b]) for a, b in itertools.pairwise(chain)},
        }
    save_registry(OUT, experiments, report)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions required")
    if sys.argv[1] == "aggregate":
        aggregate()
    else:
        run(sys.argv[1])
