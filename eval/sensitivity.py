"""Offline one-factor sensitivity audit; never overwrites frozen audit files."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from src.reasoning.sensitivity import render_markdown, run_sensitivity


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", type=Path, required=True)
    parser.add_argument("--raw", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("docs/audit/sensitivity_95a77d0.json"))
    parser.add_argument("--backend", choices=("highs", "cp_sat"), default="highs")
    args = parser.parse_args()
    if args.out.name != "sensitivity_95a77d0.json":
        parser.error("output must use isolated sensitivity_95a77d0.json filename")
    with TemporaryDirectory(prefix="chain-copilot-sensitivity-") as scratch:
        previous = os.environ.get("TMPDIR")
        try:
            os.environ["TMPDIR"] = scratch
            result = run_sensitivity(args.processed, args.raw, args.backend)
        finally:
            if previous is None:
                os.environ.pop("TMPDIR", None)
            else:
                os.environ["TMPDIR"] = previous
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    args.out.with_suffix(".md").write_text(render_markdown(result))
    print(f"Saved {args.out}; {result['unique_evaluations']} unique evaluations")


if __name__ == "__main__":
    main()
