"""Run the retrospective CVaR risk-weight diagnostic without modifying frozen baselines."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.reasoning.cvar_weight_diagnostic import SEEDS, run_weight_diagnostic


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("docs/audit/cvar_weight_diagnostic_95a77d0.json"),
    )
    parser.add_argument(
        "--frozen",
        type=Path,
        default=Path("docs/audit/cvar_stress.json"),
    )
    parser.add_argument("--scenarios", type=int, default=64)
    parser.add_argument("--seed", type=int, default=SEEDS["optimization"])
    args = parser.parse_args()

    if "weight_diagnostic" not in args.out.name:
        parser.error("Output filename must contain 'weight_diagnostic' to avoid overwriting baselines")

    report = run_weight_diagnostic(
        args.processed,
        args.raw,
        n_scenarios=args.scenarios,
        seed=args.seed,
        frozen_cvar_stress_path=args.frozen if args.frozen.exists() else None,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(f"Saved CVaR weight diagnostic report to {args.out}")


if __name__ == "__main__":
    main()
