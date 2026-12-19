"""Post hoc description P15: the panel's votes on the weak band (docs/DEVIATIONS.md)."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
sys.path.insert(0, str(PAPER / 'scripts'))
from llr import queue, release, runner
from llr import second_round as sr
from llr import weak_votes as wv
import describe_screen as p9
WEAK = 'weak'
OUTPUT = PAPER / 'results' / 'weak_votes.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'weak_votes.manifest.json'
REL = 'papers/llm-lure-raters/'
CODE = (REL + 'llr/weak_votes.py', REL + 'scripts/describe_weak_votes.py') + p9.CODE

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--runs-root', type=Path, default=p9.RUNS_ROOT)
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
    loaded = p9._script('posthoc_rounds_exact').load(args.runs_root, second)
    builder = p9._script('build_second_round')
    records = loaded['records']
    inventory = json.loads(p9.INVENTORY_FILE.read_text(encoding='utf-8'))
    panel = list(json.loads(p9.REPORT_FILE.read_text(encoding='utf-8'))['compute_rule']['frame_readers'])
    weak = sorted((sr.contract_key(r) for r in records if r['band'] == WEAK))
    row_to_key = {str(r['sampled_row_id']): sr.contract_key(r) for r in records if r['sampled_row_id']}
    labels_by_model = {}
    for model in panel:
        found = builder.panel_labels(model, args.runs_root, inventory, weak, row_to_key)
        if isinstance(found, int):
            raise ValueError(f'{model}: {found} labels of record are missing')
        labels_by_model[model] = found
    result = wv.describe(labels_by_model, p9.readings(loaded), set(row_to_key.values()) & set(weak))
    manifest = {'producer': REL + 'scripts/describe_weak_votes.py', 'note': wv.NOTE, 'trial': False, 'branch': args.branch, 'branch_commit': second.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {**{k: v for k, v in loaded['inputs'].items() if k not in p9.NOT_READ_HERE}, 'config/models.json': release.sha256(p9.INVENTORY_FILE), 'results/development_report.json': release.sha256(p9.REPORT_FILE), **{f'episodes:{p}/{queue.slug(m)}': release.sha256(args.runs_root / p / queue.slug(m) / runner.EPISODES_FILE) for m in panel for p in ('frame', 'sample')}}}
    OUTPUT.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {OUTPUT} and its manifest', file=sys.stderr)
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
