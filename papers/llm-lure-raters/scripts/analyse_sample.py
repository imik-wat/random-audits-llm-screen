"""Run the registered analyses A1 to A3 on the published sample (registration, section 5)."""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import adequacy, freeze, prompt, queue, release, runner, server
from llr import sample_analysis as sa
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
BRANCH = 'iccs-llm-lure-raters'
INVENTORY = PAPER / 'config' / 'models.json'
SEED_CHECK = PAPER / 'results' / 'seed_check.json'
DEVELOPMENT_REPORT = PAPER / 'results' / 'development_report.json'
FREEZE_RECORD = PAPER / freeze.FREEZE_FILE
OUTPUT = PAPER / 'results' / 'sample_analysis.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'sample_analysis.manifest.json'
TIMEOUT = 600.0
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'sample_analysis.py', _PAPER_REL / 'scripts' / 'analyse_sample.py', _PAPER_REL / 'llr' / 'agreement.py', _PAPER_REL / 'llr' / 'release.py', _PAPER_REL / 'llr' / 'adequacy.py', _PAPER_REL / 'llr' / 'estimators.py')))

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

def not_reproducible(seed_check: dict, models) -> set[str]:
    out = set()
    for model in models:
        entry = seed_check['models'][model]
        if entry['errors'] or entry['same_content'] != entry['requests'] or entry['same_thinking'] != entry['requests']:
            out.add(model)
    return out

def checked_run(run_dir: Path, model: str, inventory: dict, instrument: str, rows: int) -> dict:
    run = json.loads((run_dir / runner.RUN_FILE).read_text(encoding='utf-8'))
    expected = {'pass': sa.PASS, 'model': model, 'base_seed': sa.BASE_SEED, 'repeats': sa.REPEATS, 'items': rows, 'instrument_digest': instrument, 'timeout': TIMEOUT, 'server_version': server.RUNTIME_VERSION, 'server_settings': server.settings()}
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
    parser.add_argument('--release-root', type=Path, default=release.RELEASE_ROOT, help='for trials only')
    parser.add_argument('--inventory', type=Path, default=INVENTORY, help='for trials only')
    parser.add_argument('--seed-check', type=Path, default=SEED_CHECK, help='for trials only')
    parser.add_argument('--development-report', type=Path, default=DEVELOPMENT_REPORT, help='for trials only')
    parser.add_argument('--replicates', type=int, default=sa.REPLICATES, help='for trials only')
    args = parser.parse_args(argv)
    results_dir = (PAPER / 'results').resolve()
    trial_only = ((args.release_root, release.RELEASE_ROOT), (args.inventory, INVENTORY), (args.seed_check, SEED_CHECK), (args.development_report, DEVELOPMENT_REPORT), (args.replicates, sa.REPLICATES))
    if args.trial:
        if args.out is None or args.out.resolve().is_relative_to(results_dir):
            print('a trial needs --out outside results/', file=sys.stderr)
            return 2
        if args.runs_root.resolve() == RUNS_ROOT.resolve():
            print('a trial reads made-up runs only: give --runs-root', file=sys.stderr)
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
        differing = committed_differences(CODE, args.branch, release.REPO_ROOT)
        if differing:
            print('the analysis code differs from its committed version; nothing read:', *differing, sep='\n  ', file=sys.stderr)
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
    inventory = json.loads(args.inventory.read_text(encoding='utf-8'))
    models = sorted(inventory['models'])
    seed_check = json.loads(args.seed_check.read_text(encoding='utf-8'))
    if not_reproducible(seed_check, models) != set(sa.NOT_REPRODUCIBLE) & set(models):
        raise ValueError('the seed check and registration item 3a name different models')
    report = json.loads(args.development_report.read_text(encoding='utf-8'))
    panel = list(report['compute_rule']['frame_readers'])
    if not set(panel) <= set(models):
        raise ValueError('a panel model is not in the inventory')
    design = release.load_design(args.release_root)
    roles = release.tier_roles(args.release_root)
    raters = [*roles['pair'], roles['adjudicator']]
    sheets = {r: release.load_sheet(release.sheet_path(r, args.release_root), set(design.rows)) for r in raters}
    references = adequacy.reference_labels(design, sheets, roles)
    runs, inputs_runs = ({}, {})
    for model in models:
        run_dir = args.runs_root / sa.PASS / queue.slug(model)
        run = checked_run(run_dir, model, inventory, instrument, len(design.rows))
        records = runner.read_records(run_dir / runner.EPISODES_FILE)
        runs[model] = sa.episodes(records, model, run['model_digest'], instrument, sorted(design.rows))
        for name in (runner.RUN_FILE, runner.EPISODES_FILE):
            inputs_runs[f'runs:{sa.PASS}/{queue.slug(model)}/{name}'] = release.sha256(run_dir / name)
    settings = sa.Settings(replicates=args.replicates)
    result = sa.analyse(design, sheets, roles, references, runs, panel, settings, progress=lambda what: print(f'  {what}', file=sys.stderr))
    result['trial'] = bool(args.trial)
    inputs = {'config/models.json': release.sha256(args.inventory), 'docs/prereg_freeze.json': release.sha256(FREEZE_RECORD), 'results/seed_check.json': release.sha256(args.seed_check), 'results/development_report.json': release.sha256(args.development_report), 'release:answer_key': release.sha256(args.release_root / release.ANSWER_KEY), 'release:tier': release.sha256(args.release_root / release.TIER), **{f'release:ratings_{name}': release.sha256(release.sheet_path(r, args.release_root)) for name, r in zip(sa.RATERS, raters)}, **inputs_runs}
    manifest = {'producer': 'papers/llm-lure-raters/scripts/analyse_sample.py', 'trial': bool(args.trial), 'branch': args.branch, 'branch_commit': None if args.trial else branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': inputs, 'instrument_digest': instrument, 'runs_kept_outside_the_repository': str(args.runs_root / sa.PASS)}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {output} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
