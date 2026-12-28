"""ChainCopilot V2.4 — P2 CVaR95 Risk Optimization & Extreme Stress Benchmark.

Evaluates 5 policies (no-remediation, static heuristic, risk-neutral alpha=0.0,
CVaR95 balanced alpha=0.50, CVaR95 conservative alpha=0.85) across 5 regimes
(nominal, demand_surge, slot_reduction, freight_rate_spike, sailing_cancellation)
over the full 147-day P1 Tianjin-to-Europe freight remediation horizon.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Literal

from src.config import ROOT_DIR, settings
from src.reasoning.cvar_stress import (
    DEFAULT_ENSEMBLE_SCENARIOS,
    DEFAULT_ENSEMBLE_SEED,
    IS_SAMPLE_BUSINESS_PARAMETERS,
    PARAMETER_SOURCE,
    POLICY_NAMES,
    SAMPLE_PARAMETERS_NOTICE,
    STRESS_SCENARIOS,
    run_cvar_stress_suite,
)
from src.reasoning.provenance import build_experiment_metadata, infer_artifact_role


def evaluate_cvar_stress_suite(
    *,
    artifact_role: Literal["frozen_docs_audit", "rebuilt_artifacts_dir"] = "rebuilt_artifacts_dir",
    seed: int = DEFAULT_ENSEMBLE_SEED,
    n_scenarios: int = DEFAULT_ENSEMBLE_SCENARIOS,
    solver_backend: Literal["cp_sat", "highs"] = "cp_sat",
) -> dict[str, Any]:
    """Run full 147-day P2 CVaR95 optimization & stress-test matrix with provenance."""
    meta = build_experiment_metadata(artifact_role=artifact_role)
    suite = run_cvar_stress_suite(
        seed=seed,
        n_scenarios=n_scenarios,
        solver_backend=solver_backend,
    )
    return {
        **meta,
        "generated_at": meta["generated_at_utc"],
        "data_source": "kaggle_dataco_real_csv",
        "is_sample_business_parameters": IS_SAMPLE_BUSINESS_PARAMETERS,
        "parameter_source": PARAMETER_SOURCE,
        "sample_parameters_notice": SAMPLE_PARAMETERS_NOTICE,
        **suite,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run 147-day ChainCopilot V2.4 P2 CVaR95 & Extreme Stress benchmark."
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=None,
        help="Explicit output JSON path. Defaults to $ARTIFACTS_DIR/cvar_stress.json (requires audit-env.sh).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_ENSEMBLE_SEED,
        help=f"PCG64 ensemble seed (default: {DEFAULT_ENSEMBLE_SEED}).",
    )
    parser.add_argument(
        "--scenarios",
        type=int,
        default=DEFAULT_ENSEMBLE_SCENARIOS,
        help=f"Number of Stage-2 scenarios in MILP ensemble (default: {DEFAULT_ENSEMBLE_SCENARIOS}).",
    )
    parser.add_argument(
        "--backend",
        choices=("cp_sat", "highs"),
        default="cp_sat",
        help="Daily P1 remediation solver backend (default: cp_sat).",
    )
    args = parser.parse_args()

    out_path = args.out
    if out_path is None:
        if settings.artifacts_path.resolve() == (ROOT_DIR / "artifacts").resolve():
            raise SystemExit(
                "Source scripts/audit-env.sh first or pass --out explicitly so published docs/audit/ is protected."
            )
        out_path = settings.artifacts_path / "cvar_stress.json"

    artifact_role = infer_artifact_role(out_path)
    report = evaluate_cvar_stress_suite(
        artifact_role=artifact_role,
        seed=args.seed,
        n_scenarios=args.scenarios,
        solver_backend=args.backend,
    )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")

    print(
        f"Saved P2 CVaR & stress report -> {out_path} "
        f"(load_source={report['load_source']}, runtime={report['runtime_seconds']}s)"
    )
    for pname, opt in report["cvar_optimization"].items():
        print(
            f"  MILP {pname:22s} (alpha={opt['alpha']:.2f}): "
            f"buffers={opt['optimal_buffers']}, fee=${opt['upfront_reservation_cost_per_day_usd']:.2f}/d"
        )
    for sname in STRESS_SCENARIOS:
        print(f"=== Scenario: {sname} ===")
        for pname in POLICY_NAMES:
            cell = report["matrix"][sname][pname]
            print(
                f"  {pname:30s}: mean=${cell['mean_total_cost_usd']:>9,.2f} | "
                f"p95=${cell['p95_total_cost_usd']:>10,.2f} | "
                f"cvar95=${cell['cvar95_total_cost_usd']:>10,.2f} | "
                f"unful={cell['unfulfilled_order_ratio']:.4f} | "
                f"gm_chg={cell['gross_margin_change_pct']:+6.2f}pp"
            )


if __name__ == "__main__":
    main()
