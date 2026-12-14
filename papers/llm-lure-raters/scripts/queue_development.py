"""Run the development pass (the earlier Base sample, two repeats) for every model, one at a time."""
from __future__ import annotations
import argparse
import json
import os
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import memory, prompt, queue, runner, server
from llr.backends import OllamaBackend
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
OTHER_QUEUE_DIRS = (Path('/Volumes/Crucial X9/ptl_runs'),)
INVENTORY_FILE = PAPER / 'config' / 'models.json'
FREEZE_FILE = PAPER / 'docs' / 'prereg_freeze.json'
PASS = 'development'
REPEATS = 2
BASE_SEED = 20270101
RESERVE_GIB = 24
FLOOR_GIB = 8

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--models', default='', help='comma-separated subset; default all')
    parser.add_argument('--host', default=f'http://127.0.0.1:{server.DEFAULT_PORT}')
    parser.add_argument('--limit', type=int, default=None, help='requests per model (smoke test)')
    parser.add_argument('--runs-root', type=Path, default=RUNS_ROOT)
    parser.add_argument('--timeout', type=float, default=600.0)
    args = parser.parse_args()
    runs_root = args.runs_root
    pid_file = runs_root / 'queue_llr_development.pid'
    stop_file = runs_root / 'STOP_development'
    backend = OllamaBackend(args.host)
    try:
        settings = queue.preflight(backend, runs_root, OTHER_QUEUE_DIRS, stop_file, server.port_of(args.host), server.RUNTIME_VERSION)
    except ValueError as error:
        print(f'not starting: {error}', file=sys.stderr)
        return 3
    log = queue.file_logger(runs_root / 'logs' / 'queue_development.log')
    inventory = json.loads(INVENTORY_FILE.read_text(encoding='utf-8'))
    models = queue.order_models(inventory, [m for m in args.models.split(',') if m] or None)
    items = runner.development_items()
    step = queue.Step(PASS, tuple(models), tuple(items), REPEATS, BASE_SEED)
    pid_file.write_text(f'{os.getpid()}\n', encoding='utf-8')
    log(f'QUEUE STARTED pass={PASS} models={len(models)} items={len(items)} repeats={REPEATS} seed={BASE_SEED} limit={args.limit} server={server.RUNTIME_VERSION}')
    try:
        result = queue.run_steps(backend, [step], runs_root=runs_root, protocol=prompt.protocol_text(), freeze_file=FREEZE_FILE, inventory=inventory, settings=settings, stop_file=stop_file, log=log, reserve_bytes=RESERVE_GIB * memory.GIB, floor_bytes=FLOOR_GIB * memory.GIB, timeout=args.timeout, limit=args.limit)
        if not result['stopped']:
            log(f"QUEUE FINISHED refused={result['refused']}")
        return 0 if result['refused'] == 0 else 1
    finally:
        pid_file.unlink(missing_ok=True)
if __name__ == '__main__':
    raise SystemExit(main())
