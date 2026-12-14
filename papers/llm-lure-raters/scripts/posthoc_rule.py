"""The released rule scored as a rater on the published sample (post hoc P2, not registered)."""
from __future__ import annotations
import argparse
import importlib.util
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import frame, release
from llr import posthoc_rule as pr
from llr import sample_analysis as sa
BRANCH = 'iccs-llm-lure-raters'
FRAME_FILE = PAPER / 'data' / 'frame.jsonl'
OUTPUT = PAPER / 'results' / 'posthoc_rule.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'posthoc_rule.manifest.json'
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'posthoc_rule.py', _PAPER_REL / 'scripts' / 'posthoc_rule.py', _PAPER_REL / 'llr' / 'sample_analysis.py', _PAPER_REL / 'llr' / 'agreement.py', _PAPER_REL / 'llr' / 'release.py', _PAPER_REL / 'llr' / 'frame.py', _PAPER_REL / 'scripts' / 'build_frame.py', _PAPER_REL / 'scripts' / 'analyse_sample.py')))

def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, PAPER / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def published_strings(records, design) -> dict:
    out = {}
    for record in records:
        row_id = record['sampled_row_id']
        if not row_id:
            continue
        if row_id in out:
            raise ValueError(f'row {row_id} appears twice in the frame')
        out[row_id] = (record['name'], record['symbol'], record['band'])
    missing = set(design.rows) - set(out)
    if missing:
        raise ValueError(f'{len(missing)} published rows are not in the frame')
    return out

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--branch', default=BRANCH)
    parser.add_argument('--trial', action='store_true')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--replicates', type=int, default=sa.REPLICATES, help='for trials only')
    args = parser.parse_args(argv)
    sample = _script('analyse_sample')
    build = _script('build_frame')
    results_dir = (PAPER / 'results').resolve()
    if args.trial:
        if args.out is None or args.out.resolve().is_relative_to(results_dir):
            print('a trial needs --out outside results/', file=sys.stderr)
            return 2
        output, manifest_path = (args.out, args.out.with_suffix('.manifest.json'))
    else:
        if args.out is not None or args.replicates != sa.REPLICATES:
            print('--out and --replicates are for trials only', file=sys.stderr)
            return 2
        output, manifest_path = (OUTPUT, OUTPUT_MANIFEST)
        differing = sample.committed_differences(CODE, args.branch, release.REPO_ROOT)
        if differing:
            print('the code differs from its committed version; nothing read:', *differing, sep='\n  ', file=sys.stderr)
            return 3
    if output.exists() or manifest_path.exists():
        print(f'{output} or its manifest exists; nothing written', file=sys.stderr)
        return 2
    design = release.load_design()
    roles = release.tier_roles()
    first, second = roles['pair']
    named = dict(zip(sa.RATERS, (first, second, roles['adjudicator'])))
    sheets = {name: release.load_sheet(release.sheet_path(rid), set(design.rows)) for name, rid in named.items()}
    rows = sorted(design.rows)
    humans = sa.human_values(sheets, rows)
    strata: dict = {}
    for row in rows:
        strata.setdefault(design.stratum_of(row), []).append(row)
    draw, detector_file = build.load_release_draw_script()
    records = frame.from_json_lines(FRAME_FILE.read_text(encoding='utf-8'))
    strings = published_strings(records, design)
    answers = {}
    for row in rows:
        name, symbol, frame_band = strings[row]
        found = pr.rule_answers(draw.ml.classify(name, symbol))
        if pr.band_of(found) != design.rows[row].band or frame_band != design.rows[row].band:
            raise ValueError(f"row {row}: the rule's band differs from the published design")
        answers[row] = found
    settings = sa.Settings(replicates=args.replicates)
    result = pr.analyse(answers, humans, strata, settings)
    result['trial'] = bool(args.trial)
    manifest = {'producer': 'papers/llm-lure-raters/scripts/posthoc_rule.py', 'trial': bool(args.trial), 'branch': args.branch, 'branch_commit': None if args.trial else sample.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {'data/frame.jsonl': release.sha256(FRAME_FILE), 'release:detector': release.sha256(detector_file), 'release:answer_key': release.sha256(release.RELEASE_ROOT / release.ANSWER_KEY), 'release:tier': release.sha256(release.RELEASE_ROOT / release.TIER), **{f'release:ratings_{name}': release.sha256(release.sheet_path(rid)) for name, rid in named.items()}}}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {output} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
