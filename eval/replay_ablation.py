"""Compare independent ablation executions, excluding measured timing fields only."""
import argparse
import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path

TIMING_KEYS = {'evaluation_seconds', 'runtime_seconds', 'preparation_seconds', 'solver_ms'}


def without_timing(value):
    if isinstance(value, dict):
        return {k: without_timing(v) for k, v in value.items() if k not in TIMING_KEYS}
    if isinstance(value, list):
        return [without_timing(v) for v in value]
    return value


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('first', type=Path)
    parser.add_argument('second', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    first, second = (json.loads(p.read_text()) for p in (args.first, args.second))
    assert without_timing(first) == without_timing(second), 'Non-timing result changed'
    sources = [Path('eval/policy_ablation.py'), Path('eval/replay_ablation.py'),
               *sorted(Path('src/reasoning').glob('*ablation*.py')),
               *sorted(Path('tests').glob('*ablation*.py'))]
    result = {'non_timing_exact_match': True,
              'excluded_fields': sorted(TIMING_KEYS),
              'runs': [{'sha256': hashlib.sha256(p.read_bytes()).hexdigest(),
                        'path': str(p), 'runtime_seconds': r['runtime_seconds']}
                       for p, r in zip((args.first, args.second), (first, second), strict=True)],
              'python': platform.python_version(),
              'packages': {p: importlib.metadata.version(p) for p in ('numpy', 'pandas', 'scipy', 'ortools')},
              'source_sha256': {str(p): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
              'constraint_checked_policy_days_per_run': sum(c['constraints_checked_days']
                  for m in first['matrix'].values() for c in m.values()),
              'paired_comparisons': sum(len(p) for p in first['paired_differences'].values())}
    args.out.write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
