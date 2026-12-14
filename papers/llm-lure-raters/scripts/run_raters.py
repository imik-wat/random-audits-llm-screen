"""Run one model rater over one pass. See ``llr/runner.py`` for the record and the guards."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import frame, prompt, queue, runner, server
from llr.backends import OllamaBackend
DEFAULT_RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
DEFAULT_BUSY_DIRS = (Path('/Volumes/Crucial X9/ptl_runs'),)
FRAME_FILE = PAPER / 'data' / 'frame.jsonl'
FREEZE_FILE = PAPER / 'docs' / 'prereg_freeze.json'
INVENTORY_FILE = PAPER / 'config' / 'models.json'

def slug(model: str) -> str:
    return model.replace(':', '_').replace('/', '_')

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--pass', dest='pass_name', required=True, choices=runner.PASSES)
    parser.add_argument('--model', required=True)
    parser.add_argument('--host', required=True, help='http://<loopback address>:<port>')
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--base-seed', type=int, required=True)
    parser.add_argument('--timeout', type=float, default=600.0)
    parser.add_argument('--limit', type=int, default=None, help='stop after this many requests')
    parser.add_argument('--runs-root', type=Path, default=DEFAULT_RUNS_ROOT)
    parser.add_argument('--busy-pid-dir', type=Path, action='append', default=None)
    parser.add_argument('--allow-busy', action='store_true')
    args = parser.parse_args()
    busy = runner.other_queues_running(args.busy_pid_dir or DEFAULT_BUSY_DIRS)
    if busy and (not args.allow_busy):
        print('another queue is running; not starting:', file=sys.stderr)
        for line in busy:
            print('  ' + line, file=sys.stderr)
        return 3
    protocol = prompt.protocol_text()
    if args.pass_name == 'development':
        items = runner.development_items()
    else:
        records = frame.from_json_lines(FRAME_FILE.read_text(encoding='ascii'))
        items = runner.frame_items(records, args.pass_name)
    out_dir = args.runs_root / args.pass_name / slug(args.model)
    inventory = json.loads(INVENTORY_FILE.read_text(encoding='utf-8'))
    try:
        settings = queue.server_settings(args.runs_root / 'server' / 'server.json', server.port_of(args.host))
        counts = runner.run_pass(OllamaBackend(args.host), args.model, items, args.pass_name, args.repeats, args.base_seed, out_dir, protocol, FREEZE_FILE, timeout=args.timeout, limit=args.limit, inventory=inventory, server_settings=settings)
    except (runner.RegistrationError, runner.RunMismatchError, runner.InventoryError, ValueError) as error:
        print(f'refused: {error}', file=sys.stderr)
        return 4
    print(json.dumps(counts, sort_keys=True))
    return 0 if counts['error'] == 0 else 1
if __name__ == '__main__':
    raise SystemExit(main())
