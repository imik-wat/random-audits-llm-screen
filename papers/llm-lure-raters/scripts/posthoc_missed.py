"""Post hoc analysis P17: the bound when the human rating misses lures (docs/DEVIATIONS.md)."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
sys.path.insert(0, str(PAPER / 'scripts'))
from llr import missed_positives as mp, release
import describe_screen as p9
ANALYSIS = PAPER / 'results' / 'second_round_analysis.json'
OUTPUT = PAPER / 'results' / 'posthoc_missed.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'posthoc_missed.manifest.json'
REL = 'papers/llm-lure-raters/'
CODE = tuple((REL + name for name in ('llr/missed_positives.py', 'scripts/posthoc_missed.py', 'llr/exact_bound.py', 'llr/posthoc_exact.py', 'llr/estimators.py')))

def strata_of(table: dict) -> list[tuple[int, int, int]]:
    if table['outside_h']['strata_without_random_rows']:
        raise ValueError('a stratum has no random row')
    return [(s['contracts_outside_h'], s['random_rows_used'], s['lures']) for s in table['strata']]

def analyse(table: dict) -> dict:
    rows = mp.describe(strata_of(table), table['h']['rows'], table['h']['lures'])
    if (rows[0]['q'], rows[0]['outside_h'], rows[0]['with_h_at_least']) != (1.0, table['outside_h']['bound'], table['upper_bound']):
        raise ValueError('a perfect rating does not give the registered bound')
    return {'confidence': 0.95, 'contracts_in_h': table['h']['rows'], 'lures_found_in_h': table['h']['lures'], 'levels': rows, 'note': mp.NOTE, 'trial': False}

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--branch', default=p9.BRANCH)
    args = parser.parse_args(argv)
    second = p9._script('analyse_second_round')
    differing = second.committed_differences(CODE, args.branch, release.REPO_ROOT)
    if differing:
        print('the code differs from its committed version; nothing read:', *differing, sep='\n  ', file=sys.stderr)
        return 3
    if OUTPUT.exists() or OUTPUT_MANIFEST.exists():
        print(f'{OUTPUT} or its manifest exists; nothing written', file=sys.stderr)
        return 2
    result = analyse(json.loads(ANALYSIS.read_text(encoding='utf-8'))['readings']['tiebreaker']['B3'])
    manifest = {'producer': REL + 'scripts/posthoc_missed.py', 'note': mp.NOTE, 'trial': False, 'branch': args.branch, 'branch_commit': second.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {'results/second_round_analysis.json': release.sha256(ANALYSIS)}}
    OUTPUT.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {OUTPUT} and its manifest', file=sys.stderr)
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
