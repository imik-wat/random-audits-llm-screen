"""The alternative annotator test on the published sample (post hoc P10, not registered)."""
from __future__ import annotations
import argparse
import importlib.util
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import alttest, freeze, frame, prompt, queue, release, runner
from llr import posthoc_rule as pr
from llr import sample_analysis as sa
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
BRANCH = 'iccs-llm-lure-raters'
INVENTORY = PAPER / 'config' / 'models.json'
FREEZE_RECORD = PAPER / freeze.FREEZE_FILE
FRAME_FILE = PAPER / 'data' / 'frame.jsonl'
OUTPUT = PAPER / 'results' / 'posthoc_alttest.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'posthoc_alttest.manifest.json'
RULE = 'rule'
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'alttest.py', _PAPER_REL / 'scripts' / 'posthoc_alttest.py', _PAPER_REL / 'llr' / 'sample_analysis.py', _PAPER_REL / 'llr' / 'posthoc_rule.py', _PAPER_REL / 'llr' / 'agreement.py', _PAPER_REL / 'llr' / 'release.py', _PAPER_REL / 'llr' / 'frame.py', _PAPER_REL / 'llr' / 'prompt.py', _PAPER_REL / 'llr' / 'runner.py', _PAPER_REL / 'llr' / 'queue.py', _PAPER_REL / 'llr' / 'freeze.py', _PAPER_REL / 'llr' / 'server.py', _PAPER_REL / 'scripts' / 'analyse_sample.py', _PAPER_REL / 'scripts' / 'posthoc_rule.py', _PAPER_REL / 'scripts' / 'build_frame.py')))

def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, PAPER / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def answered_values(run: sa.Episodes, rows) -> dict:
    values = sa.model_values(run, rows)
    answered = [row for row in rows if isinstance(run.answers.get((row, 0)), dict)]
    return {measure: {row: values[measure][row] for row in answered} for measure in sa.MEASURES}

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--runs-root', type=Path, default=RUNS_ROOT)
    parser.add_argument('--branch', default=BRANCH)
    args = parser.parse_args(argv)
    sample = _script('analyse_sample')
    differing = sample.committed_differences(CODE, args.branch, release.REPO_ROOT)
    if differing:
        print('the code differs from its committed version; nothing read:', *differing, sep='\n  ', file=sys.stderr)
        return 3
    if OUTPUT.exists() or OUTPUT_MANIFEST.exists():
        print(f'{OUTPUT} or its manifest exists; nothing written', file=sys.stderr)
        return 2
    record = json.loads(FREEZE_RECORD.read_text(encoding='utf-8'))
    instrument = prompt.instrument_digest(prompt.protocol_text())
    drift = freeze.differences(PAPER, record, instrument)
    if drift:
        print('the frozen files or the instrument differ from the freeze record:', *drift, sep='\n  ', file=sys.stderr)
        return 3
    design = release.load_design()
    roles = release.tier_roles()
    first, second = roles['pair']
    named = dict(zip(sa.RATERS, (first, second, roles['adjudicator'])))
    sheets = {name: release.load_sheet(release.sheet_path(rid), set(design.rows)) for name, rid in named.items()}
    rows = sorted(design.rows)
    humans = sa.human_values(sheets, rows)
    inventory = json.loads(INVENTORY.read_text(encoding='utf-8'))
    judges, inputs_runs = ({}, {})
    for model in sorted(inventory['models']):
        run_dir = args.runs_root / sa.PASS / queue.slug(model)
        run = sample.checked_run(run_dir, model, inventory, instrument, len(design.rows))
        records = runner.read_records(run_dir / runner.EPISODES_FILE)
        episodes = sa.episodes(records, model, run['model_digest'], instrument, rows)
        judges[model] = answered_values(episodes, rows)
        for name in (runner.RUN_FILE, runner.EPISODES_FILE):
            inputs_runs[f'runs:{sa.PASS}/{queue.slug(model)}/{name}'] = release.sha256(run_dir / name)
    rule_script, build = (_script('posthoc_rule'), _script('build_frame'))
    draw, detector_file = build.load_release_draw_script()
    strings = rule_script.published_strings(frame.from_json_lines(FRAME_FILE.read_text(encoding='utf-8')), design)
    answers = {}
    for row in rows:
        name, symbol, frame_band = strings[row]
        found = pr.rule_answers(draw.ml.classify(name, symbol))
        if pr.band_of(found) != design.rows[row].band or frame_band != design.rows[row].band:
            raise ValueError(f"row {row}: the rule's band differs from the published design")
        answers[row] = found
    judges[RULE] = pr.rule_values(answers, rows)
    result = alttest.analyse(judges, humans)
    result['trial'] = False
    result['rows'] = len(rows)
    manifest = {'producer': 'papers/llm-lure-raters/scripts/posthoc_alttest.py', 'note': alttest.NOTE, 'trial': False, 'branch': args.branch, 'branch_commit': sample.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {'config/models.json': release.sha256(INVENTORY), 'docs/prereg_freeze.json': release.sha256(FREEZE_RECORD), 'data/frame.jsonl': release.sha256(FRAME_FILE), 'release:detector': release.sha256(detector_file), 'release:answer_key': release.sha256(release.RELEASE_ROOT / release.ANSWER_KEY), 'release:tier': release.sha256(release.RELEASE_ROOT / release.TIER), **{f'release:ratings_{name}': release.sha256(release.sheet_path(rid)) for name, rid in named.items()}, **inputs_runs}, 'instrument_digest': instrument}
    OUTPUT.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {OUTPUT} and its manifest', file=sys.stderr)
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
