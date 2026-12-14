"""Does a model give the same reply to the same request with the same seed? (registration item 3a)"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import prompt, queue, runner, server
from llr.backends import BackendError, OllamaBackend
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
OTHER_QUEUE_DIRS = (Path('/Volumes/Crucial X9/ptl_runs'),)
INVENTORY_FILE = PAPER / 'config' / 'models.json'
OUTPUT = PAPER / 'results' / 'seed_check.json'

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--items', type=int, default=20)
    parser.add_argument('--models', default='')
    parser.add_argument('--host', default=f'http://127.0.0.1:{server.DEFAULT_PORT}')
    parser.add_argument('--runs-root', type=Path, default=RUNS_ROOT)
    args = parser.parse_args()
    busy = runner.other_queues_running([*OTHER_QUEUE_DIRS, args.runs_root])
    if busy:
        print('a queue is running; not starting:', *busy, sep='\n  ', file=sys.stderr)
        return 3
    settings = queue.server_settings(args.runs_root / 'server' / 'server.json', server.port_of(args.host))
    backend = OllamaBackend(args.host)
    inventory = json.loads(INVENTORY_FILE.read_text(encoding='utf-8'))
    protocol = prompt.protocol_text()
    system, schema = (prompt.system_message(protocol), prompt.answer_schema())
    items = {item.key: item for item in runner.development_items()}
    names = [m for m in args.models.split(',') if m] or None
    summary = {}
    for model in queue.order_models(inventory, names):
        run_dir = args.runs_root / 'development' / model.replace(':', '_').replace('/', '_')
        if not (run_dir / runner.RUN_FILE).exists():
            continue
        run = json.loads((run_dir / runner.RUN_FILE).read_text(encoding='utf-8'))
        if run['server_settings'] != settings or run['server_version'] != backend.version():
            print(f'{model}: the server differs from the one of its run; skipped', file=sys.stderr)
            continue
        runner.check_inventory(model, backend.describe(model)['digest'], inventory)
        recorded = [r for r in runner.read_records(run_dir / runner.EPISODES_FILE) if r['repeat'] == 0 and r['status'] in ('ok', 'invalid')]
        recorded.sort(key=lambda r: r['item_key'])
        recorded = recorded[:args.items]
        out = args.runs_root / 'seedcheck' / f'{run_dir.name}.jsonl'
        out.parent.mkdir(parents=True, exist_ok=True)
        same_content = same_thinking = errors = 0
        with out.open('w', encoding='utf-8') as handle:
            for record in recorded:
                item = items[record['item_key']]
                user = prompt.user_message(item.name, item.symbol)
                digest = runner.request_digest(model, system, user, schema, record['options'])
                if digest != record['request_sha256']:
                    raise ValueError(f'{model} {item.key}: the request differs from the recorded one')
                try:
                    reply = backend.chat(model, system, user, schema, record['options'], 600.0)
                except BackendError as error:
                    errors += 1
                    handle.write(json.dumps({'item_key': item.key, 'error': str(error)}) + '\n')
                    continue
                content = reply.content == record['content']
                thinking = reply.thinking == record['thinking']
                same_content += content
                same_thinking += thinking
                handle.write(json.dumps({'item_key': item.key, 'same_content': content, 'same_thinking': thinking, 'content': reply.content, 'thinking': reply.thinking}, ensure_ascii=True) + '\n')
        try:
            backend.unload(model)
        except BackendError:
            pass
        summary[model] = {'requests': len(recorded), 'errors': errors, 'same_content': same_content, 'same_thinking': same_thinking, 'runner': inventory['models'][model].get('runner', '')}
        print(f'{model:28s} same reply {same_content}/{len(recorded)}, same reasoning {same_thinking}/{len(recorded)}, errors {errors}')
    OUTPUT.write_text(json.dumps({'note': 'development rows only; registration item 3a', 'models': summary}, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
