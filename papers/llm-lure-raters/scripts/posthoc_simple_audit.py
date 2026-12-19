"""Post hoc analysis P20: the textbook exact bound on the labelled reviews (docs/DEVIATIONS.md)."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
sys.path.insert(0, str(PAPER / 'scripts'))
from llr import release, simple_audit
import describe_screen as p9
SCREENING = PAPER / 'results' / 'screening.json'
OUTPUT = PAPER / 'results' / 'posthoc_simple_audit.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'posthoc_simple_audit.manifest.json'
REL = 'papers/llm-lure-raters/'
CODE = tuple((REL + name for name in ('llr/simple_audit.py', 'scripts/posthoc_simple_audit.py')))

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
    stored = json.loads(SCREENING.read_text(encoding='utf-8'))
    if stored['trial'] is not False:
        print('the stored result of P19 is a trial', file=sys.stderr)
        return 2
    result = {'note': simple_audit.NOTE, 'trial': False, 'confidence': simple_audit.CONFIDENCE, 'reviews': simple_audit.describe(stored)}
    manifest = {'producer': REL + 'scripts/posthoc_simple_audit.py', 'note': simple_audit.NOTE, 'trial': False, 'branch': args.branch, 'branch_commit': second.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {'repository:' + REL + 'results/screening.json': release.sha256(SCREENING)}}
    OUTPUT.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {OUTPUT} and its manifest', file=sys.stderr)
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
