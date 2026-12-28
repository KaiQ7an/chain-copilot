"""Run isolated retrospective CVaR audit without overwriting frozen baselines."""
import argparse
import json
from pathlib import Path

from src.reasoning.cvar_isolation import run_isolated_audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--processed", required=True, type=Path)
    parser.add_argument("--raw", required=True, type=Path)
    parser.add_argument("--out", type=Path, default=Path("docs/audit/cvar_isolation_95a77d0.json"))
    parser.add_argument("--scenarios", type=int, default=64)
    parser.add_argument("--backend", choices=("highs", "cp_sat"), default="highs")
    args = parser.parse_args()
    if args.out.name != "cvar_isolation_95a77d0.json":
        parser.error("Use the separate cvar_isolation_95a77d0.json audit filename")
    report = run_isolated_audit(args.processed, args.raw, args.scenarios, args.backend)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(f"Saved isolated retrospective CVaR audit to {args.out}")


if __name__ == "__main__":
    main()
