"""CLI runner for V2.6 Research Track B: Clean D+ ablation, rolling forecasting,
walk-forward validation, and intraday online arrival audit.

Never overwrites frozen V2.4/V2.5 artifacts or mutates legacy entry points.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from src.reasoning.forecast_ablation import render_markdown_report, run_forecast_ablation


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path("docs/audit/forecast_ablation_05782e8.json"),
    )
    parser.add_argument("--md-out", type=Path, default=None)
    parser.add_argument(
        "--v25-ref",
        type=Path,
        default=Path("docs/audit/policy_ablation_95a77d0.json"),
    )
    parser.add_argument(
        "--sensitivity-ref",
        type=Path,
        default=Path("docs/audit/sensitivity_95a77d0.json"),
    )
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    if "forecast_ablation" not in args.out.name:
        parser.error("Output filename must contain 'forecast_ablation' to protect frozen artifacts")

    md_path = args.md_out if args.md_out is not None else args.out.with_suffix(".md")
    if "forecast_ablation" not in md_path.name:
        parser.error("Markdown output filename must contain 'forecast_ablation'")

    v25_ref = args.v25_ref if args.v25_ref and args.v25_ref.exists() else None
    sens_ref = args.sensitivity_ref if args.sensitivity_ref and args.sensitivity_ref.exists() else None

    report = run_forecast_ablation(
        args.processed,
        args.raw,
        v25_policy_ablation_json=v25_ref,
        v25_sensitivity_json=sens_ref,
        verbose=not args.quiet,
    )

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(render_markdown_report(report))

    if not args.quiet:
        print(
            f"Saved {args.out} and {md_path} "
            f"(runtime={report['runtime_seconds']:.2f}s, "
            f"v25_parity={report['v25_parity'].get('all_exact_match')})",
            flush=True,
        )


if __name__ == "__main__":
    main()
