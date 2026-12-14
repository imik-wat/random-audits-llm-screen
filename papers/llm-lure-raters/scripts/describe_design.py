"""Describe the design and the runs for the manuscript: ``results/design_record.json``."""
from __future__ import annotations
import argparse
import datetime
import importlib.util
import json
import subprocess
import sys
import urllib.request
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import design_record as dr
from llr import freeze, prompt, queue, release, runner, server
from llr.development import GATE, HOURS_PER_MODEL
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
OUTPUT = PAPER / 'results' / 'design_record.json'
BLOCKS = PAPER / 'results' / 'timestamp_blocks.json'
INVENTORY = PAPER / 'config' / 'models.json'
REPORT = PAPER / 'results' / 'development_report.json'
SEED_CHECK = PAPER / 'results' / 'seed_check.json'
SEED_CHECK_DIR = 'seedcheck'
FREEZE_RECORD = PAPER / freeze.FREEZE_FILE
PROOF = FREEZE_RECORD.with_name(FREEZE_RECORD.name + '.ots')
QUEUE_LOG = 'logs/queue_confirmatory.log'
EXPLORER = 'https://blockstream.info/api'
PASSES = ('development', 'frame', 'sample')
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'design_record.py', _PAPER_REL / 'scripts' / 'describe_design.py')))

def _queue_script():
    spec = importlib.util.spec_from_file_location('queue_confirmatory', PAPER / 'scripts' / 'queue_confirmatory.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def _analysis_script():
    spec = importlib.util.spec_from_file_location('analyse_second_round', PAPER / 'scripts' / 'analyse_second_round.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def read_lines(path: Path) -> list[dict]:
    with path.open(encoding='utf-8') as handle:
        return [json.loads(line) for line in handle if line.strip()]

def ots_info(ots: Path) -> str:
    shown = subprocess.run([str(ots), 'info', str(PROOF)], capture_output=True, text=True, check=True)
    return shown.stdout + shown.stderr

def _get(url: str) -> bytes:
    with urllib.request.urlopen(url, timeout=30) as response:
        return response.read()

def lookup(heights) -> dict:
    out = {}
    for height in heights:
        block_hash = _get(f'{EXPLORER}/block-height/{int(height)}').decode('ascii').strip()
        data = json.loads(_get(f'{EXPLORER}/block/{block_hash}'))
        if data['height'] != height:
            raise ValueError(f"the explorer answered block {data['height']} for {height}")
        time = datetime.datetime.fromtimestamp(data['timestamp'], datetime.timezone.utc)
        out[str(height)] = {'hash': block_hash, 'merkle_root': data['merkle_root'], 'time_utc': time.strftime('%Y-%m-%dT%H:%M:%SZ')}
    return out

def machine() -> dict:

    def read(name: str) -> str:
        return subprocess.run(['sysctl', '-n', name], capture_output=True, text=True, check=True).stdout.strip()
    return {'chip': read('machdep.cpu.brand_string'), 'memory_bytes': int(read('hw.memsize')), 'logical_cores': int(read('hw.ncpu'))}

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--runs-root', type=Path, default=RUNS_ROOT)
    parser.add_argument('--lookup', action='store_true')
    parser.add_argument('--branch', default='iccs-llm-lure-raters')
    args = parser.parse_args(argv)
    confirmatory = _queue_script()
    info = ots_info(confirmatory.OTS)
    attested = dr.proof_blocks(info)
    if not attested:
        raise ValueError('the timestamp proof holds no block attestation')
    if args.lookup:
        BLOCKS.write_text(json.dumps({'source': EXPLORER, 'note': 'looked up by scripts/describe_design.py --lookup', 'blocks': lookup((b['height'] for b in attested))}, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    blocks = dr.anchored_blocks(attested, json.loads(BLOCKS.read_text(encoding='utf-8'))['blocks'])
    record = json.loads(FREEZE_RECORD.read_text(encoding='utf-8'))
    inventory = json.loads(INVENTORY.read_text(encoding='utf-8'))
    report = json.loads(REPORT.read_text(encoding='utf-8'))
    seed_check = json.loads(SEED_CHECK.read_text(encoding='utf-8'))
    panel = list(report['compute_rule']['frame_readers'])
    if dr.proof_file_digest(info) != release.sha256(FREEZE_RECORD):
        raise ValueError('the proof does not cover the freeze record')
    passes, accounts_by_pass, all_runs, development_records = ({}, {}, [], {})
    for name in PASSES:
        runs, accounts = ({}, {})
        for run_dir in sorted((args.runs_root / name).iterdir()):
            if not (run_dir / runner.RUN_FILE).exists():
                continue
            run = json.loads((run_dir / runner.RUN_FILE).read_text(encoding='utf-8'))
            if run['pass'] != name or queue.slug(run['model']) != run_dir.name:
                raise ValueError(f'{run_dir}: a run of another pass or model')
            if run['instrument_digest'] != record['instrument_digest']:
                raise ValueError(f'{run_dir}: not the frozen instrument')
            if run['server_settings'] != server.settings():
                raise ValueError(f'{run_dir}: not the pinned server')
            runner.check_inventory(run['model'], run['model_digest'], inventory)
            records = runner.read_records(run_dir / runner.EPISODES_FILE)
            if name == 'development':
                development_records[run['model']] = records
            runs[run['model']] = run
            accounts[run['model']] = dr.accounting(records, run['items'], run['repeats'])
            all_runs.append(run)
        passes[name] = dr.pass_summary(runs, accounts)
        accounts_by_pass[name] = accounts
    log = (args.runs_root / QUEUE_LOG).read_text(encoding='utf-8')
    seed_answers = {model: dr.seed_check_answers(read_lines(args.runs_root / SEED_CHECK_DIR / f'{queue.slug(model)}.jsonl'), records) for model, records in sorted(development_records.items())}
    result = {'note': dr.NOTE, 'machine': machine(), 'server': dr.same_server(all_runs), 'instrument': dr.instrument(record, prompt.protocol_text()), 'passes': passes, 'runs': accounts_by_pass, 'models': dr.model_rows(inventory, report, seed_check, panel), 'inventory_rule': inventory['rule'], 'excluded_tags': sorted(inventory.get('excluded', {})), 'gate': {'threshold': GATE, 'failed': report['compute_rule']['failed_gate']}, 'compute_rule': {'hours_per_model': HOURS_PER_MODEL, 'frame_readers': panel, 'sample_only': report['compute_rule']['sample_only'], 'predicted_total_hours': report['compute_rule']['total_hours']}, 'development_reference': {'rows': report['reference_rows'], 'lures': report['reference_lures']}, 'seed_check_requests': sorted({m['requests'] for m in seed_check['models'].values()}), 'seed_check_answers': seed_answers, 'request_timeout_seconds': dr.shared_value(all_runs, 'timeout'), 'freeze': {'frozen_utc': record['frozen_utc'], 'record_sha256': release.sha256(FREEZE_RECORD), 'registration_sha256': record['files']['docs/PREREG.md'], 'proof_blocks': blocks}, 'queue': dr.queue_events(log)}
    OUTPUT.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    sa = _analysis_script()
    manifest = {'producer': 'papers/llm-lure-raters/scripts/describe_design.py', 'branch': args.branch, 'branch_commit': sa.branch_commit(args.branch, release.REPO_ROOT), 'code_equals_branch': not sa.committed_differences(CODE, args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {'config/models.json': release.sha256(INVENTORY), 'results/development_report.json': release.sha256(REPORT), 'results/seed_check.json': release.sha256(SEED_CHECK), 'docs/prereg_freeze.json': release.sha256(FREEZE_RECORD), 'docs/prereg_freeze.json.ots': release.sha256(PROOF), 'results/timestamp_blocks.json': release.sha256(BLOCKS), f'runs:{QUEUE_LOG}': release.sha256(args.runs_root / QUEUE_LOG), **{f'runs:{SEED_CHECK_DIR}/{queue.slug(m)}.jsonl': release.sha256(args.runs_root / SEED_CHECK_DIR / f'{queue.slug(m)}.jsonl') for m in seed_answers}, **{f'runs:{name}/{queue.slug(m)}/{f}': release.sha256(args.runs_root / name / queue.slug(m) / f) for name in PASSES for m in accounts_by_pass[name] for f in (runner.RUN_FILE, runner.EPISODES_FILE)}}}
    OUTPUT.with_suffix('.manifest.json').write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {OUTPUT} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
