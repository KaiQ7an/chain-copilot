"""Reproduce V3.1 from prepared public DataCo splits via python -m eval.temporal_audit."""

import argparse
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from time import perf_counter

import numpy as np
import ortools

from src.config import settings
from src.reasoning import forecast_ablation as fa
from src.reasoning.arrival_process import (
    DEFAULT_SEED,
    PROFILES,
    NegativeBinomial,
    NonHomogeneousPoissonProcess,
    business_assumptions,
    deterministic_streaming,
    legacy_benchmark,
)
from src.reasoning.experiment_registry import Experiment, dataset_digest, git_commit, save_registry
from src.reasoning.temporal_validation import SCENARIOS, audit_day, verify_selection


def comparison():
    result = {}
    for name, profile in PROFILES.items():
        row = {"parameters": asdict(profile)}
        for model in (NonHomogeneousPoissonProcess, NegativeBinomial):
            counts = np.array(model(DEFAULT_SEED).generate(profile, 24 * 1000)).reshape(-1, 24)
            daily = counts.sum(axis=1)
            row[model.__name__] = {
                "daily_mean": float(daily.mean()),
                "daily_variance": round(float(daily.var()), 4),
                "p95_daily_peak_hour_count": float(np.percentile(counts.max(axis=1), 95)),
            }
        result[name] = row
    return result


def period(frame):
    return [frame.day.min(), frame.day.max()]


def run(root, raw, out):
    if not __debug__:
        raise RuntimeError("Audit requires Python assertions")
    lock = verify_selection(root, raw)
    frame = fa.iso.interior(fa.iso.read_split(root, "test"))
    fa.iso.check_separation(lock["validation_frame"], frame)
    panel = fa.iso.panel(frame, lock["rates"])
    assert len(panel) == 147 and sum(map(len, panel.values())) == 9766
    shocks = fa.iso.stress_draws(list(panel), DEFAULT_SEED)
    digest = dataset_digest([root / f"{s}.csv" for s in ("train", "val", "test")] + [raw])
    commit = git_commit()
    evidence = {
        "selection": {
            "alpha": lock["selected"]["alpha"],
            "buffers": lock["selected"]["optimal_buffers"],
        },
        "simulation": {"days": 1000, "seed": DEFAULT_SEED, "profiles": comparison()},
        "temporal": {},
        "replay": {},
        "prefix": {},
    }
    experiments = []
    for generator in (legacy_benchmark, deterministic_streaming):
        label = generator.__name__
        streams = {}
        bad = cuts = 0
        for day, orders in panel.items():
            m = fa.cv._day_shock_kwargs("demand_surge", shocks[day])["demand_multiplier"]
            streams[day] = generator(orders, m)
            tagged = [{**o, "source": i} for i, o in enumerate(orders)]
            full = generator(tagged, m)
            for k in range(1, len(orders)):
                cuts += 1
                bad += generator(tagged[:k], m) != [o for o in full if o["source"] < k]
        evidence["prefix"][label] = {"cuts": cuts, "mismatches": bad}
        assert bad > 0 if generator is legacy_benchmark else bad == 0
        for mode in fa.ONLINE_MODES:
            started = perf_counter()
            rows = []
            for day, stream in streams.items():
                result = fa.solve_day_remediation_online(day, stream, arrival_mode=mode)
                fa.check_day_result(result)
                rows.append(fa._day_record_from_result(result))
            elapsed = perf_counter() - started
            metrics = fa.summarize_daily_rows(rows, eval_seconds=elapsed)
            metrics.pop("evaluation_seconds")
            eid = f"demand_surge.D.{label}.{mode}"
            evidence["replay"][eid] = metrics
            statuses = Counter(row["status"] for row in rows)
            experiments.append(
                Experiment(
                    eid,
                    commit,
                    digest,
                    period(lock["train"]),
                    period(lock["validation_frame"]),
                    period(frame),
                    DEFAULT_SEED,
                    f"ortools {ortools.__version__}"
                    if mode != "online_sequential"
                    else "sequential rule v3.1",
                    dict(statuses),
                    round(elapsed * 1000, 2),
                    metrics["total_cost_usd"],
                    0.0 if mode == "oracle_batch" and set(statuses) == {"OPTIMAL"} else None,
                    {
                        **business_assumptions,
                        "study": "historical_reanalysis",
                        "policy": "D",
                        "generator": label,
                        "arrival_mode": mode,
                        "scenario": "demand_surge",
                    },
                )
            )
            print(eid, metrics["total_cost_usd"], flush=True)
    for scenario in SCENARIOS:
        checks = Counter()
        hours = 0
        for day, orders in panel.items():
            report = audit_day(day, orders, scenario)
            checks.update(report["checks"])
            hours += report["hours_checked"]
        checks["test_isolation"] = len(panel)
        evidence["temporal"][scenario] = {
            "days": len(panel),
            "hourly_prefixes": hours,
            "checks": {k: v == len(panel) for k, v in checks.items()},
            "resource_violations": 0,
        }
        print(scenario, hours, flush=True)
    save_registry(out, experiments, evidence)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, default=settings.processed_path)
    parser.add_argument("--raw", type=Path, default=settings.raw_dataco_path)
    parser.add_argument("--out", type=Path, default=Path("docs/audit/v31_temporal_audit.json"))
    args = parser.parse_args()
    run(args.processed, args.raw, args.out)
