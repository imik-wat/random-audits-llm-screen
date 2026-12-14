"""Post hoc description P9: the panel's votes on the screened set and the cost of the screen."""
from __future__ import annotations
import argparse
import importlib.util
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import queue, release, runner
from llr import screen_votes as sv
from llr import second_analysis as sa
from llr import second_round as sr
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
BRANCH = 'iccs-llm-lure-raters'
INVENTORY_FILE = PAPER / 'config' / 'models.json'
REPORT_FILE = PAPER / 'results' / 'development_report.json'
DESIGN_RECORD = PAPER / 'results' / 'design_record.json'
NOT_READ_HERE = ('results/second_round_analysis.json', 'results/design_simulation.json', 'results/posthoc_exact.json')
OUTPUT = PAPER / 'results' / 'screen_votes.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'screen_votes.manifest.json'
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'screen_votes.py', _PAPER_REL / 'scripts' / 'describe_screen.py', _PAPER_REL / 'scripts' / 'posthoc_rounds_exact.py', _PAPER_REL / 'scripts' / 'build_second_round.py', _PAPER_REL / 'scripts' / 'analyse_second_round.py', _PAPER_REL / 'llr' / 'second_round.py', _PAPER_REL / 'llr' / 'second_analysis.py', _PAPER_REL / 'llr' / 'release.py', _PAPER_REL / 'llr' / 'adequacy.py', _PAPER_REL / 'llr' / 'frame.py', _PAPER_REL / 'llr' / 'runner.py', _PAPER_REL / 'llr' / 'queue.py')))

def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, PAPER / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def readings(loaded: dict) -> dict[str, dict]:
    records, sheets = (loaded['records'], loaded['sheets'])
    published_keys = {str(r['sampled_row_id']): sr.contract_key(r) for r in records if r['sampled_row_id']}
    sheet_keys = {str(row['row_id']): str(row['contract']) for row in loaded['key_rows']}
    round_labels = sa.sheet_labels(sheets['P1'], sheets['P2'], sheets['T'])
    return {reading: sa.labels_by_contract(loaded['published'][reading], published_keys, round_labels[reading], sheet_keys) for reading in sa.READINGS}

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--runs-root', type=Path, default=RUNS_ROOT)
    parser.add_argument('--branch', default=BRANCH)
    args = parser.parse_args(argv)
    second = _script('analyse_second_round')
    differing = second.committed_differences(CODE, args.branch, release.REPO_ROOT)
    if differing:
        print('the code differs from its committed version; nothing read:', *differing, sep='\n  ', file=sys.stderr)
        return 3
    if OUTPUT.exists() or OUTPUT_MANIFEST.exists():
        print(f'{OUTPUT} or its manifest exists; nothing written', file=sys.stderr)
        return 2
    loaded = _script('posthoc_rounds_exact').load(args.runs_root, second)
    builder = _script('build_second_round')
    records = loaded['records']
    inventory = json.loads(INVENTORY_FILE.read_text(encoding='utf-8'))
    panel = list(json.loads(REPORT_FILE.read_text(encoding='utf-8'))['compute_rule']['frame_readers'])
    unflagged = sorted((sr.contract_key(r) for r in records if r['band'] == sr.UNFLAGGED))
    row_to_key = {str(r['sampled_row_id']): sr.contract_key(r) for r in records if r['sampled_row_id']}
    labels_by_model = {}
    for model in panel:
        found = builder.panel_labels(model, args.runs_root, inventory, unflagged, row_to_key)
        if isinstance(found, int):
            raise ValueError(f'{model}: {found} labels of record are missing')
        labels_by_model[model] = found
    key_path = args.runs_root / 'second_round' / 'key.json'
    key = json.loads(key_path.read_text(encoding='utf-8'))
    design_record = json.loads(DESIGN_RECORD.read_text(encoding='utf-8'))
    tiers = json.loads(second.TIERS.read_text(encoding='utf-8'))
    result = sv.describe(labels_by_model, key['votes'], loaded['h'], readings(loaded), design_record['runs']['frame'], tiers['raters'], len(key['rows']))
    episodes = {f'episodes:{p}/{queue.slug(m)}': release.sha256(args.runs_root / p / queue.slug(m) / runner.EPISODES_FILE) for m in panel for p in ('frame', 'sample')}
    manifest = {'producer': 'papers/llm-lure-raters/scripts/describe_screen.py', 'note': sv.NOTE, 'trial': False, 'branch': args.branch, 'branch_commit': second.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {**{k: v for k, v in loaded['inputs'].items() if k not in NOT_READ_HERE}, 'config/models.json': release.sha256(INVENTORY_FILE), 'results/development_report.json': release.sha256(REPORT_FILE), 'results/design_record.json': release.sha256(DESIGN_RECORD), **episodes}}
    OUTPUT.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {OUTPUT} and its manifest', file=sys.stderr)
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
