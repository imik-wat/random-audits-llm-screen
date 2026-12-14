"""The bound when random rows show lures, and the published sample's allocation (post hoc P6)."""
from __future__ import annotations
import argparse
import importlib.util
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import adequacy, frame, release
from llr import posthoc_exact as pe
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
BRANCH = 'iccs-llm-lure-raters'
FRAME_FILE = PAPER / 'data' / 'frame.jsonl'
SHEET_MANIFEST = PAPER / 'results' / 'second_round.manifest.json'
TIERS = PAPER / 'results' / 'second_round_tiers.json'
OUTPUT = PAPER / 'results' / 'posthoc_exact.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'posthoc_exact.manifest.json'
REFERENCES = {'tiebreaker': 'adjudicated', 'pair': 'agreed'}
NOTE = 'Post hoc analysis P6 (docs/DEVIATIONS.md), not a registered analysis. Tie-breaker reading.'
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'posthoc_exact.py', _PAPER_REL / 'scripts' / 'posthoc_exact.py', _PAPER_REL / 'llr' / 'estimators.py', _PAPER_REL / 'llr' / 'second_analysis.py', _PAPER_REL / 'llr' / 'release.py', _PAPER_REL / 'llr' / 'adequacy.py', _PAPER_REL / 'llr' / 'frame.py', _PAPER_REL / 'scripts' / 'analyse_second_round.py')))

def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, PAPER / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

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
    round_dir = args.runs_root / 'second_round'
    sheet_path, key_path = (round_dir / 'sample_blinded.csv', round_dir / 'key.json')
    recorded = json.loads(SHEET_MANIFEST.read_text(encoding='utf-8'))['outputs_sha256']
    for path in (sheet_path, key_path):
        if release.sha256(path) != recorded[path.name]:
            raise ValueError(f'{path.name} differs from the manifest of the sheet')
    digests = second.tier_sheets(json.loads(TIERS.read_text(encoding='utf-8')))
    blinded = second.sheet_strings(sheet_path)
    sheets = {name: second.load_returned(second.returned_sheet(round_dir / 'returned', digest), blinded) for name, digest in digests.items()}
    key = json.loads(key_path.read_text(encoding='utf-8'))
    key_rows = [{'row_id': r['row_id'], 'contract': r['contract'], 'group': r['group']} for r in key['rows']]
    if [r['row_id'] for r in key_rows] != [row_id for row_id, _, _ in blinded]:
        raise ValueError('the rows of the key and of the sheet differ')
    h = [member['contract'] for member in key['h']['members']]
    records = frame.from_json_lines(FRAME_FILE.read_text(encoding='utf-8'))
    design = release.load_design(release.RELEASE_ROOT)
    for cell, size in design.population.items():
        if sum((1 for r in records if (r['chain'], r['stratum']) == cell)) != size:
            raise ValueError(f'stratum {cell}: the frame and the published design disagree')
    roles = release.tier_roles(release.RELEASE_ROOT)
    raters = [*roles['pair'], roles['adjudicator']]
    published_sheets = {r: release.load_sheet(release.sheet_path(r, release.RELEASE_ROOT), set(design.rows)) for r in raters}
    references = adequacy.reference_labels(design, published_sheets, roles)
    published = {reading: references[name] for reading, name in REFERENCES.items()}
    tables = pe.band_tables(records, published, key_rows, h, sheets, 'tiebreaker')
    registered = json.loads((PAPER / 'results' / 'second_round_analysis.json').read_text(encoding='utf-8'))['readings']['tiebreaker']
    if tables['final']['upper_bound'] != registered['B3']['upper_bound']:
        raise ValueError('the bound rebuilt here differs from the registered B3')
    result = {'note': NOTE, 'trial': False, **pe.analyse(tables, 0.95)}
    result['final']['registered_b3_outside_h'] = registered['B3']['outside_h']['bound']
    result['final']['registered_b3_unresolved_as_lures_outside_h'] = registered['B3_unresolved_random_rows_as_lures']['outside_h']['bound']
    inputs = {'data/frame.jsonl': release.sha256(FRAME_FILE), 'results/second_round.manifest.json': release.sha256(SHEET_MANIFEST), 'results/second_round_tiers.json': release.sha256(TIERS), 'results/second_round_analysis.json': release.sha256(PAPER / 'results' / 'second_round_analysis.json'), 'runs:second_round/sample_blinded.csv': release.sha256(sheet_path), 'runs:second_round/key.json': release.sha256(key_path), **{f'returned:{name}': digest for name, digest in digests.items()}, 'release:answer_key': release.sha256(release.RELEASE_ROOT / release.ANSWER_KEY), 'release:tier': release.sha256(release.RELEASE_ROOT / release.TIER), **{f'release:ratings_{r}': release.sha256(release.sheet_path(r, release.RELEASE_ROOT)) for r in raters}}
    manifest = {'producer': 'papers/llm-lure-raters/scripts/posthoc_exact.py', 'note': NOTE, 'trial': False, 'branch': args.branch, 'branch_commit': second.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': inputs}
    OUTPUT.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {OUTPUT} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
