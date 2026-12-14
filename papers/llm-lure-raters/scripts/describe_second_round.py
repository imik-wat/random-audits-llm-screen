"""Describe the second human round: counts the paper needs beside the registered analyses."""
from __future__ import annotations
import argparse
import importlib.util
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import frame, release, second_round
from llr import second_description as sd
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
OUTPUT = PAPER / 'results' / 'second_round_description.json'
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'second_description.py', _PAPER_REL / 'scripts' / 'describe_second_round.py', _PAPER_REL / 'scripts' / 'analyse_second_round.py', _PAPER_REL / 'llr' / 'release.py', _PAPER_REL / 'llr' / 'frame.py', _PAPER_REL / 'llr' / 'second_round.py')))

def _analysis_script():
    spec = importlib.util.spec_from_file_location('analyse_second_round', PAPER / 'scripts' / 'analyse_second_round.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--runs-root', type=Path, default=RUNS_ROOT)
    parser.add_argument('--frame', type=Path, default=PAPER / 'data' / 'frame.jsonl')
    parser.add_argument('--sheet-manifest', type=Path, default=PAPER / 'results' / 'second_round.manifest.json')
    parser.add_argument('--tiers', type=Path, default=PAPER / 'results' / 'second_round_tiers.json')
    parser.add_argument('--out', type=Path, default=OUTPUT)
    parser.add_argument('--branch', default='iccs-llm-lure-raters')
    args = parser.parse_args(argv)
    sa = _analysis_script()
    round_dir = args.runs_root / 'second_round'
    sheet_path, key_path = (round_dir / 'sample_blinded.csv', round_dir / 'key.json')
    recorded = json.loads(args.sheet_manifest.read_text(encoding='utf-8'))['outputs_sha256']
    for path in (sheet_path, key_path):
        if release.sha256(path) != recorded[path.name]:
            raise ValueError(f'{path.name} differs from the manifest of the sheet')
    tiers = json.loads(args.tiers.read_text(encoding='utf-8'))
    digests = sa.tier_sheets(tiers)
    blinded = sa.sheet_strings(sheet_path)
    sheets = {name: sa.load_returned(sa.returned_sheet(round_dir / 'returned', digest), blinded) for name, digest in digests.items()}
    by_digest = {r['sheet_sha256']: r.get('minutes_reported') for r in tiers['raters']}
    minutes = {name: by_digest[digest] for name, digest in digests.items()}
    key = json.loads(key_path.read_text(encoding='utf-8'))
    records = frame.from_json_lines(args.frame.read_text(encoding='utf-8'))
    unflagged = {second_round.contract_key(r) for r in records if r['band'] == 'none'}
    sampled = {second_round.contract_key(r) for r in records if r['sampled_row_id']}
    strings = {row_id: (name, symbol) for row_id, name, symbol in blinded}
    result = sd.describe(sheets, key['rows'], key['panel'], key['votes'], unflagged, sampled, minutes, key['allocation'], strings)
    clean = not sa.committed_differences(CODE, args.branch, release.REPO_ROOT)
    manifest = {'producer': 'papers/llm-lure-raters/scripts/describe_second_round.py', 'note': sd.NOTE, 'branch': args.branch, 'branch_commit': sa.branch_commit(args.branch, release.REPO_ROOT), 'code_equals_branch': clean, 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {'data/frame.jsonl': release.sha256(args.frame), 'results/second_round.manifest.json': release.sha256(args.sheet_manifest), 'results/second_round_tiers.json': release.sha256(args.tiers), 'runs:second_round/sample_blinded.csv': release.sha256(sheet_path), 'runs:second_round/key.json': release.sha256(key_path), **{f'returned:{name}': digest for name, digest in digests.items()}}}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    args.out.with_suffix('.manifest.json').write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {args.out} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
