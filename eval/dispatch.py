"""Compare wave policies on all interior days. Reports never include local quote values."""

import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median

import pandas as pd

from src.config import settings
from src.reasoning.dispatch import MODE, SLA, compare, failures, inputs, outcomes, policy


def evaluate(config):
    rates, reserves, days = inputs()
    records = []
    for day in sorted(days)[1:-1]:
        result = compare(day, config)
        record = {"day": day, "orders": result["orders"]}
        for key in ("cp", "greedy", "protected", "protected_greedy", "oracle"):
            plan = result[key]
            waves = plan.pop("waves")
            record[key] = {
                **plan,
                "statuses": [w["status"] for w in waves],
                "failure": waves[-1].get("reason", []),
            }
        records.append(record)
    pairs = [
        r
        for r in records
        if all(r[k]["complete"] for k in ("cp", "greedy", "protected", "protected_greedy"))
        and r["oracle"]["statuses"] == ["OPTIMAL"]
    ]

    def delta(r, x, y):
        return r[x]["loss_cents"] - r[y]["loss_cents"]

    summary = {
        "reserve_p90": reserves,
        "days": len(records),
        "orders": sum(r["orders"] for r in records),
        "paired": len(pairs),
        "cp_wins": sum(delta(r, "greedy", "cp") > 0 for r in pairs),
        "ties": sum(delta(r, "greedy", "cp") == 0 for r in pairs),
        "greedy_wins": sum(delta(r, "greedy", "cp") < 0 for r in pairs),
    }
    for key in ("cp", "greedy", "protected", "protected_greedy", "oracle"):
        summary[key] = {
            "completed": sum(r[key]["complete"] for r in records),
            "statuses": dict(Counter(s for r in records for s in r[key]["statuses"])),
            "paired_loss_usd": sum(r[key]["loss_cents"] for r in pairs) / 100 if pairs else None,
            "paired_spend_usd": sum(r[key]["committed_cents"] for r in pairs) / 100
            if pairs
            else None,
            "paired_risk": sum(r[key]["mean_risk"] * r["orders"] for r in pairs)
            / sum(r["orders"] for r in pairs)
            if pairs
            else None,
            "paired_median_ms": median(r[key]["solver_ms"] for r in pairs) if pairs else None,
        }
    summary["protected_wins"] = sum(delta(r, "protected_greedy", "protected") > 0 for r in pairs)
    summary["protected_ties"] = sum(delta(r, "protected_greedy", "protected") == 0 for r in pairs)
    summary["protected_greedy_wins"] = sum(
        delta(r, "protected_greedy", "protected") < 0 for r in pairs
    )
    assert all(delta(r, k, "oracle") >= 0 for r in pairs for k in ("protected", "protected_greedy"))
    assert all(delta(r, "cp", "oracle") >= 0 and delta(r, "greedy", "oracle") >= 0 for r in pairs)
    # Evaluate observed bookings only. Outcomes are joined after all decisions.
    test = pd.read_csv(settings.processed_path / "test.csv").join(
        outcomes(), on="Order Id", validate="one_to_one"
    )
    observed = failures(test, test[SLA])
    pred = pd.Series(
        [
            rates[m, h >= 12, d][0]
            for m, h, d in zip(test[MODE], test.order_hour, test[SLA], strict=True)
        ]
    )
    summary["observed_only"] = {
        "n": len(test),
        "rate": float(observed.mean()),
        "prediction": float(pred.mean()),
        "brier": float(((pred - observed) ** 2).mean()),
    }
    return {"source": config.source, "summary": summary, "records": records}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--policy", type=Path)
    args = parser.parse_args()
    report = evaluate(policy(args.policy))
    root = settings.artifacts_path
    if root.resolve() == Path("artifacts").resolve():
        raise SystemExit("Source scripts/audit-env.sh first")
    name = "dispatch_local.json" if args.policy else "dispatch.json"
    (root / name).write_text(json.dumps(report, indent=2, allow_nan=False))
    print(report["summary"])
