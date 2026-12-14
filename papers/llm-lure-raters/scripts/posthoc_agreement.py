"""Model answers against human labels on the rows of the second round (post hoc, not registered)."""
from __future__ import annotations
import argparse
import importlib.util
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import adequacy, frame, freeze, prompt, queue, release, runner, server
from llr import posthoc_agreement as pa
from llr import sample_analysis as sa
from llr import second_analysis, second_round
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
BRANCH = 'iccs-llm-lure-raters'
FRAME_FILE = PAPER / 'data' / 'frame.jsonl'
SHEET_MANIFEST = PAPER / 'results' / 'second_round.manifest.json'
TIERS = PAPER / 'results' / 'second_round_tiers.json'
INVENTORY = PAPER / 'config' / 'models.json'
DEVELOPMENT_REPORT = PAPER / 'results' / 'development_report.json'
FREEZE_RECORD = PAPER / freeze.FREEZE_FILE
OUTPUT = PAPER / 'results' / 'posthoc_agreement.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'posthoc_agreement.manifest.json'
TIMEOUT = 600.0
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'posthoc_agreement.py', _PAPER_REL / 'scripts' / 'posthoc_agreement.py', _PAPER_REL / 'llr' / 'sample_analysis.py', _PAPER_REL / 'llr' / 'agreement.py', _PAPER_REL / 'llr' / 'release.py', _PAPER_REL / 'llr' / 'adequacy.py', _PAPER_REL / 'llr' / 'second_analysis.py', _PAPER_REL / 'llr' / 'second_round.py', _PAPER_REL / 'llr' / 'frame.py', _PAPER_REL / 'scripts' / 'analyse_second_round.py', _PAPER_REL / 'scripts' / 'analyse_sample.py')))

def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, PAPER / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def checked_frame_run(run_dir: Path, model: str, inventory: dict, instrument: str, items: int) -> dict:
    run = json.loads((run_dir / runner.RUN_FILE).read_text(encoding='utf-8'))
    expected = {'pass': pa.FRAME_PASS, 'model': model, 'base_seed': pa.BASE_SEED, 'repeats': 1, 'items': items, 'instrument_digest': instrument, 'timeout': TIMEOUT, 'server_version': server.RUNTIME_VERSION, 'server_settings': server.settings()}
    wrong = [name for name, value in expected.items() if run.get(name) != value]
    if run.get('server_settings_sha256') != runner.settings_digest(run.get('server_settings', {})):
        wrong.append('server_settings_sha256')
    if wrong:
        raise ValueError(f"{run_dir}: {', '.join(wrong)} not as registered")
    runner.check_inventory(model, run['model_digest'], inventory)
    return run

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
    parser.add_argument('--inventory', type=Path, default=INVENTORY, help='for trials only')
    parser.add_argument('--development-report', type=Path, default=DEVELOPMENT_REPORT, help='for trials only')
    parser.add_argument('--replicates', type=int, default=pa.REPLICATES, help='for trials only')
    args = parser.parse_args(argv)
    second = _script('analyse_second_round')
    sample = _script('analyse_sample')
    results_dir = (PAPER / 'results').resolve()
    trial_only = ((args.frame, FRAME_FILE), (args.release_root, release.RELEASE_ROOT), (args.sheet_manifest, SHEET_MANIFEST), (args.tiers, TIERS), (args.inventory, INVENTORY), (args.development_report, DEVELOPMENT_REPORT), (args.replicates, pa.REPLICATES))
    if args.trial:
        if args.out is None or args.out.resolve().is_relative_to(results_dir):
            print('a trial needs --out outside results/', file=sys.stderr)
            return 2
        if args.runs_root.resolve() == RUNS_ROOT.resolve() or args.tiers.resolve() == TIERS:
            print('a trial reads made-up inputs only: give --runs-root and --tiers', file=sys.stderr)
            return 2
        output, manifest_path = (args.out, args.out.with_suffix('.manifest.json'))
    else:
        if any((given != default for given, default in trial_only)):
            print('other inputs are for trials only', file=sys.stderr)
            return 2
        if args.out is not None:
            print('--out is for trials only', file=sys.stderr)
            return 2
        output, manifest_path = (OUTPUT, OUTPUT_MANIFEST)
        differing = second.committed_differences(CODE, args.branch, release.REPO_ROOT)
        if differing:
            print('the code differs from its committed version; nothing read:', *differing, sep='\n  ', file=sys.stderr)
            return 3
    if output.exists() or manifest_path.exists():
        print(f'{output} or its manifest exists; nothing written', file=sys.stderr)
        return 2
    record = json.loads(FREEZE_RECORD.read_text(encoding='utf-8'))
    instrument = prompt.instrument_digest(prompt.protocol_text())
    drift = freeze.differences(PAPER, record, instrument)
    if drift:
        print('the frozen files or the instrument differ from the freeze record:', *drift, sep='\n  ', file=sys.stderr)
        return 3
    round_dir = args.runs_root / 'second_round'
    sheet_path, key_path = (round_dir / 'sample_blinded.csv', round_dir / 'key.json')
    recorded = json.loads(args.sheet_manifest.read_text(encoding='utf-8'))['outputs_sha256']
    for path in (sheet_path, key_path):
        if release.sha256(path) != recorded[path.name]:
            raise ValueError(f'{path.name} differs from the manifest of the sheet')
    digests = second.tier_sheets(json.loads(args.tiers.read_text(encoding='utf-8')))
    blinded = second.sheet_strings(sheet_path)
    round_sheets = {name: second.load_returned(second.returned_sheet(round_dir / 'returned', digest), blinded) for name, digest in digests.items()}
    key = json.loads(key_path.read_text(encoding='utf-8'))
    key_rows = [{'row_id': r['row_id'], 'contract': r['contract'], 'group': r['group']} for r in key['rows']]
    if [r['row_id'] for r in key_rows] != [row_id for row_id, _, _ in blinded]:
        raise ValueError('the rows of the key and of the sheet differ')
    reading = second_analysis.sheet_labels(round_sheets['P1'], round_sheets['P2'], round_sheets['T'])['tiebreaker']
    report = json.loads(args.development_report.read_text(encoding='utf-8'))
    panel = list(report['compute_rule']['frame_readers'])
    if sorted(key['panel']) != sorted(panel):
        raise ValueError('the panel of the key is not the panel of the development report')
    inventory = json.loads(args.inventory.read_text(encoding='utf-8'))
    if not set(panel) <= set(inventory['models']):
        raise ValueError('a panel model is not in the inventory')
    records = frame.from_json_lines(args.frame.read_text(encoding='utf-8'))
    frame_keys = sorted((second_round.contract_key(r) for r in records if not r['sampled_row_id']))
    design = release.load_design(args.release_root)
    roles = release.tier_roles(args.release_root)
    raters = [*roles['pair'], roles['adjudicator']]
    published_sheets = {r: release.load_sheet(release.sheet_path(r, args.release_root), set(design.rows)) for r in raters}
    reference = adequacy.reference_labels(design, published_sheets, roles)['adjudicated']
    by_band = {band: sorted((r for r, row in design.rows.items() if row.band == band)) for band in pa.PUBLISHED_BANDS}
    strata: dict = {}
    for band in pa.PUBLISHED_BANDS:
        for row in by_band[band]:
            strata.setdefault(design.stratum_of(row), []).append(row)
    named = dict(zip(pa.PUBLISHED_RATERS, raters))
    wanted = sorted((r['contract'] for r in key_rows))
    frame_runs, sample_runs, inputs_runs = ({}, {}, {})
    for model in panel:
        run_dir = args.runs_root / pa.FRAME_PASS / queue.slug(model)
        run = checked_frame_run(run_dir, model, inventory, instrument, len(frame_keys))
        frame_runs[model] = pa.frame_episodes(runner.read_records(run_dir / runner.EPISODES_FILE), model, run['model_digest'], instrument, frame_keys, wanted)
        sample_dir = args.runs_root / sa.PASS / queue.slug(model)
        sample_run = sample.checked_run(sample_dir, model, inventory, instrument, len(design.rows))
        sample_runs[model] = sa.episodes(runner.read_records(sample_dir / runner.EPISODES_FILE), model, sample_run['model_digest'], instrument, sorted(design.rows))
        for directory, pass_name in ((run_dir, pa.FRAME_PASS), (sample_dir, sa.PASS)):
            for name in (runner.RUN_FILE, runner.EPISODES_FILE):
                inputs_runs[f'runs:{pass_name}/{queue.slug(model)}/{name}'] = release.sha256(directory / name)
    settings = pa.Settings(replicates=args.replicates)
    result = pa.analyse(key_rows, round_sheets, reading, frame_runs, by_band, strata, {name: published_sheets[r] for name, r in named.items()}, reference, sample_runs, panel, settings, progress=lambda what: print(f'  {what}', file=sys.stderr))
    result['trial'] = bool(args.trial)
    inputs = {'data/frame.jsonl': release.sha256(args.frame), 'config/models.json': release.sha256(args.inventory), 'docs/prereg_freeze.json': release.sha256(FREEZE_RECORD), 'results/development_report.json': release.sha256(args.development_report), 'results/second_round.manifest.json': release.sha256(args.sheet_manifest), 'results/second_round_tiers.json': release.sha256(args.tiers), 'runs:second_round/sample_blinded.csv': release.sha256(sheet_path), 'runs:second_round/key.json': release.sha256(key_path), **{f'returned:{name}': digest for name, digest in digests.items()}, 'release:answer_key': release.sha256(args.release_root / release.ANSWER_KEY), 'release:tier': release.sha256(args.release_root / release.TIER), **{f'release:ratings_{name}': release.sha256(release.sheet_path(r, args.release_root)) for name, r in named.items()}, **inputs_runs}
    manifest = {'producer': 'papers/llm-lure-raters/scripts/posthoc_agreement.py', 'note': pa.NOTE, 'trial': bool(args.trial), 'branch': args.branch, 'branch_commit': None if args.trial else second.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': inputs, 'instrument_digest': instrument}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {output} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
