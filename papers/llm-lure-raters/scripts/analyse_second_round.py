"""Run the registered analyses B1 to B5 of the second human round (registration, section 7)."""
from __future__ import annotations
import argparse
import csv
import json
import subprocess
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import adequacy, frame, release
from llr import second_analysis as sa
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
BRANCH = 'iccs-llm-lure-raters'
FRAME_FILE = PAPER / 'data' / 'frame.jsonl'
SHEET_MANIFEST = PAPER / 'results' / 'second_round.manifest.json'
TIERS = PAPER / 'results' / 'second_round_tiers.json'
OUTPUT = PAPER / 'results' / 'second_round_analysis.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'second_round_analysis.manifest.json'
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'second_analysis.py', _PAPER_REL / 'scripts' / 'analyse_second_round.py', _PAPER_REL / 'llr' / 'estimators.py', _PAPER_REL / 'llr' / 'agreement.py', _PAPER_REL / 'llr' / 'release.py', _PAPER_REL / 'llr' / 'adequacy.py', _PAPER_REL / 'llr' / 'frame.py', Path('analysis') / 'src' / 'stats.py')))
REFERENCES = {'tiebreaker': 'adjudicated', 'pair': 'agreed'}

def committed_differences(paths, branch: str, root: Path) -> list[str]:
    out = []
    for path in paths:
        shown = subprocess.run(['git', '-C', str(root), 'show', f'{branch}:{path}'], capture_output=True)
        local = root / path
        if shown.returncode != 0 or not local.exists() or shown.stdout != local.read_bytes():
            out.append(str(path))
    return out

def branch_commit(branch: str, root: Path) -> str:
    return subprocess.run(['git', '-C', str(root), 'rev-parse', branch], check=True, capture_output=True, text=True).stdout.strip()

def tier_sheets(tiers: dict) -> dict[str, str]:
    pair = [r for r in tiers['raters'] if r['tier'] == 'pair']
    breaker = [r for r in tiers['raters'] if r['tier'] == 'tie-breaker']
    if len(pair) != 2 or len(breaker) != 1 or len(tiers['raters']) != 3:
        raise ValueError('the tier record must hold two raters of the pair and one tie-breaker')
    if any((r['author'] for r in pair)):
        raise ValueError('a rater of the pair is an author; the registration forbids it')
    out = {}
    for name, rater in (('P1', pair[0]), ('P2', pair[1]), ('T', breaker[0])):
        if not rater.get('sheet_sha256'):
            raise ValueError(f'no sheet recorded for {name}; every sheet must be in first')
        out[name] = rater['sheet_sha256']
    if len(set(out.values())) != 3:
        raise ValueError('two raters have the same sheet')
    return out

def returned_sheet(directory: Path, digest: str) -> Path:
    found = [p for p in sorted(directory.glob('*.csv')) if release.sha256(p) == digest]
    if len(found) != 1:
        raise ValueError(f'{len(found)} returned files have the digest {digest[:12]}')
    return found[0]

def sheet_strings(path: Path) -> list[tuple[str, str, str]]:
    with path.open(encoding='utf-8-sig', newline='') as handle:
        reader = csv.DictReader(handle)
        if tuple(reader.fieldnames or ()) != release.SHEET_HEADER:
            raise ValueError(f'{path.name}: unexpected header')
        return [(r['row_id'], r['name'], r['symbol']) for r in reader]

def load_returned(path: Path, blinded: list[tuple[str, str, str]]) -> dict:
    if sheet_strings(path) != blinded:
        raise ValueError(f'{path.name}: rows, order or strings differ from the sheet')
    return release.load_sheet(path, {row_id for row_id, _, _ in blinded})

def shared_bound():
    sys.path.insert(0, str(release.REPO_ROOT / 'analysis'))
    from src import stats

    def bound(strata, confidence):
        return stats.stratified_exact_upper_bound(list(strata), confidence)[0]
    return bound

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--runs-root', type=Path, default=RUNS_ROOT)
    parser.add_argument('--branch', default=BRANCH)
    parser.add_argument('--trial', action='store_true')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--frame', type=Path, default=FRAME_FILE, help='for trials only')
    parser.add_argument('--release-root', type=Path, default=release.RELEASE_ROOT, help='for trials only')
    parser.add_argument('--sheet-manifest', type=Path, default=SHEET_MANIFEST, help='for trials only')
    parser.add_argument('--tiers', type=Path, default=TIERS, help='for trials only')
    args = parser.parse_args(argv)
    results_dir = (PAPER / 'results').resolve()
    if args.trial:
        if args.out is None or args.out.resolve().is_relative_to(results_dir):
            print('a trial needs --out outside results/', file=sys.stderr)
            return 2
        if args.runs_root.resolve() == RUNS_ROOT.resolve() or args.tiers.resolve() == TIERS:
            print('a trial reads made-up inputs only: give --runs-root and --tiers', file=sys.stderr)
            return 2
        output, manifest_path = (args.out, args.out.with_suffix('.manifest.json'))
    else:
        if any((v != d for v, d in ((args.frame, FRAME_FILE), (args.sheet_manifest, SHEET_MANIFEST), (args.tiers, TIERS), (args.release_root, release.RELEASE_ROOT)))):
            print('other inputs are for trials only', file=sys.stderr)
            return 2
        if args.out is not None:
            print('--out is for trials only', file=sys.stderr)
            return 2
        output, manifest_path = (OUTPUT, OUTPUT_MANIFEST)
        differing = committed_differences(CODE, args.branch, release.REPO_ROOT)
        if differing:
            print('the analysis code differs from its committed version; nothing read:', *differing, sep='\n  ', file=sys.stderr)
            return 3
    if output.exists() or manifest_path.exists():
        print(f'{output} or its manifest exists; nothing written', file=sys.stderr)
        return 2
    round_dir = args.runs_root / 'second_round'
    sheet_path, key_path = (round_dir / 'sample_blinded.csv', round_dir / 'key.json')
    recorded = json.loads(args.sheet_manifest.read_text(encoding='utf-8'))['outputs_sha256']
    for path in (sheet_path, key_path):
        if release.sha256(path) != recorded[path.name]:
            raise ValueError(f'{path.name} differs from the manifest of the sheet')
    digests = tier_sheets(json.loads(args.tiers.read_text(encoding='utf-8')))
    returned = {name: returned_sheet(round_dir / 'returned', digest) for name, digest in digests.items()}
    blinded = sheet_strings(sheet_path)
    sheets = {name: load_returned(path, blinded) for name, path in returned.items()}
    key = json.loads(key_path.read_text(encoding='utf-8'))
    records = frame.from_json_lines(args.frame.read_text(encoding='utf-8'))
    design = release.load_design(args.release_root)
    for cell, size in design.population.items():
        if sum((1 for r in records if (r['chain'], r['stratum']) == cell)) != size:
            raise ValueError(f'stratum {cell}: the frame and the published design disagree')
    roles = release.tier_roles(args.release_root)
    raters = [*roles['pair'], roles['adjudicator']]
    published_sheets = {r: release.load_sheet(release.sheet_path(r, args.release_root), set(design.rows)) for r in raters}
    references = adequacy.reference_labels(design, published_sheets, roles)
    published = {reading: references[name] for reading, name in REFERENCES.items()}
    h = [member['contract'] for member in key['h']['members']]
    result = sa.analyse(records, published, key['rows'], h, sheets, shared_bound())
    result['trial'] = bool(args.trial)
    inputs = {'data/frame.jsonl': release.sha256(args.frame), 'results/second_round.manifest.json': release.sha256(args.sheet_manifest), 'results/second_round_tiers.json': release.sha256(args.tiers), 'runs:second_round/sample_blinded.csv': release.sha256(sheet_path), 'runs:second_round/key.json': release.sha256(key_path), **{f'returned:{name}': digest for name, digest in digests.items()}, 'release:answer_key': release.sha256(args.release_root / release.ANSWER_KEY), 'release:tier': release.sha256(args.release_root / release.TIER), **{f'release:ratings_{r}': release.sha256(release.sheet_path(r, args.release_root)) for r in raters}}
    manifest = {'producer': 'papers/llm-lure-raters/scripts/analyse_second_round.py', 'trial': bool(args.trial), 'branch': args.branch, 'branch_commit': None if args.trial else branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': inputs, 'returned_sheets_kept_outside_the_repository': str(round_dir / 'returned')}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {output} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
