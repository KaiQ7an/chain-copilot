"""ChainCopilot V2.4 — P1 Freight Forwarding Exception Remediation Benchmark.

Evaluates all 6 remediation actions (A-F) across the 147 interior DataCo test days
(2017-09-06..2018-01-30, 9,766 orders) modeled as Tianjin-to-Europe (CNTSN -> NLRTM/DEHAM)
LCL shipments using clearly labeled illustrative sample business parameters.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Literal

from src.config import ROOT_DIR, settings
from src.reasoning.provenance import build_experiment_metadata, infer_artifact_role
from src.reasoning.remediation import (
    IS_SAMPLE_BUSINESS_PARAMETERS,
    PARAMETER_SOURCE,
    SAMPLE_PARAMETERS_NOTICE,
    run_147_day_remediation,
)


def evaluate_remediation_suite(
    *,
    artifact_role: Literal["frozen_docs_audit", "rebuilt_artifacts_dir"] = "rebuilt_artifacts_dir",
    solver_backend: Literal["cp_sat", "highs"] = "cp_sat",
) -> dict[str, Any]:
    """Run full 147-day P1 freight remediation evaluation + no-remediation baseline."""
    meta = build_experiment_metadata(artifact_role=artifact_role)
    optimal = run_147_day_remediation(
        policy_mode="optimal",
        solver_backend=solver_backend,
        include_order_details=False,
    )
    baseline = run_147_day_remediation(
        policy_mode="no_remediation",
        solver_backend=solver_backend,
        include_order_details=False,
    )

    opt_sum = optimal["summary"]
    base_sum = baseline["summary"]
    comparison = {
        "optimal_vs_no_remediation": {
            "total_cost_savings_usd": round(
                base_sum["total_cost_usd"] - opt_sum["total_cost_usd"], 2
            ),
            "net_gross_profit_gain_usd": round(
                opt_sum["net_gross_profit_usd"] - base_sum["net_gross_profit_usd"], 2
            ),
            "gross_margin_gain_pct": round(
                opt_sum["gross_margin_pct"] - base_sum["gross_margin_pct"], 2
            ),
            "unresolved_orders_reduced": (
                base_sum["unresolved_count"] - opt_sum["unresolved_count"]
            ),
            "fulfillment_rate_gain_pct": round(
                opt_sum["fulfillment_rate_pct"] - base_sum["fulfillment_rate_pct"], 2
            ),
        },
        "no_remediation_summary": base_sum,
    }

    return {
        **meta,
        "generated_at": meta["generated_at_utc"],
        "data_source": "kaggle_dataco_real_csv",
        "is_sample_business_parameters": IS_SAMPLE_BUSINESS_PARAMETERS,
        "parameter_source": PARAMETER_SOURCE,
        "sample_parameters_notice": SAMPLE_PARAMETERS_NOTICE,
        **optimal,
        "baseline_comparison": comparison,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run 147-day ChainCopilot V2.4 P1 Freight Remediation benchmark."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Explicit output JSON path. Defaults to $ARTIFACTS_DIR/remediation.json (requires audit-env.sh).",
    )
    parser.add_argument(
        "--backend",
        choices=("cp_sat", "highs"),
        default="cp_sat",
        help="Daily solver backend (default: cp_sat).",
    )
    args = parser.parse_args()

    out_path = args.out
    if out_path is None:
        if settings.artifacts_path.resolve() == (ROOT_DIR / "artifacts").resolve():
            raise SystemExit(
                "Source scripts/audit-env.sh first or pass --out explicitly so published docs/audit/ is protected."
            )
        out_path = settings.artifacts_path / "remediation.json"

    artifact_role = infer_artifact_role(out_path)
    report = evaluate_remediation_suite(
        artifact_role=artifact_role,
        solver_backend=args.backend,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")

    s = report["summary"]
    print(f"Saved P1 remediation report -> {out_path} (load_source={report['load_source']})")
    print(
        f"Days evaluated: {report['days_evaluated']} | Orders: {s['total_orders']} "
        f"(Normal={s['normal_count']}, Remediated={s['remediated_count']}, Unresolved={s['unresolved_count']})"
    )
    print(
        f"Revenue=${s['total_selling_revenue_usd']:,.2f} | Total Cost=${s['total_cost_usd']:,.2f} | "
        f"Net GP=${s['net_gross_profit_usd']:,.2f} ({s['gross_margin_pct']:.2f}%, "
        f"delta={s['gross_margin_change_pct']:+.2f}pp)"
    )
    print("Action A-F counts:", report["action_counts"])
    print("Approval counts:", report["approval_counts"])


if __name__ == "__main__":
    main()
