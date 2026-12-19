"""Run the models of P19 over the reviews (docs/DEVIATIONS.md, ``llr/screening.py``)."""
from __future__ import annotations
import argparse
import json
import sys
import time
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
sys.path.insert(0, str(PAPER / 'scripts'))
from llr import memory, queue, release, runner, screening, server
from llr.backends import OllamaBackend
import describe_screen as p9
REL = 'papers/llm-lure-raters/'
CODE = tuple((REL + name for name in ('llr/screening.py', 'scripts/run_screening.py', 'config/screening_data.json', 'config/models.json', 'llr/backends.py', 'llr/runner.py', 'llr/server.py')))
DATA_FILE = PAPER / 'config' / 'screening_data.json'
RESERVE_BYTES = 12 * memory.GIB
CHECK_EVERY = 50
WAIT_SECONDS = 60
ATTEMPTS = 3

def say(text: str) -> None:
    print(time.strftime('%Y-%m-%d %H:%M:%S'), text, flush=True)

def check_data(root: Path) -> None:
    recorded = json.loads(DATA_FILE.read_text(encoding='utf-8'))['sha256']
    wrong = [name for name, digest in recorded.items() if release.sha256(root / name) != digest]
    if wrong:
        raise ValueError(f'data files differ from the record: {wrong}')

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--runs-root', type=Path, default=p9.RUNS_ROOT)
    parser.add_argument('--branch', default=p9.BRANCH)
    parser.add_argument('--limit', type=int, default=None, help='requests per review (trial)')
    args = parser.parse_args(argv)
    differing = p9._script('analyse_second_round').committed_differences(CODE, args.branch, release.REPO_ROOT)
    if differing:
        print('the code differs from its committed version; not starting:', *differing, sep='\n  ', file=sys.stderr)
        return 3
    root = args.runs_root / 'synergy'
    out_root = args.runs_root / 'screening'
    check_data(root)
    inventory = json.loads(p9.INVENTORY_FILE.read_text(encoding='utf-8'))
    settings = queue.server_settings(args.runs_root / 'server' / 'server.json', server.DEFAULT_PORT)
    backend = OllamaBackend(f'http://127.0.0.1:{server.DEFAULT_PORT}')
    stop = out_root / 'STOP'
    open_left = 0
    for model in screening.MODELS:
        size = int(backend.describe(model)['size'])
        seen = {'requests': 0}

        def ready(model: str=model, size: int=size, seen: dict=seen) -> bool:
            if stop.exists():
                return False
            if seen['requests'] % CHECK_EVERY == 0:
                loaded = seen['requests'] > 0
                if not (memory.available_bytes() >= RESERVE_BYTES if loaded else memory.may_load(memory.available_bytes(), size, RESERVE_BYTES)):
                    say('waiting for memory, model unloaded')
                    backend.unload(model)
                    while not memory.may_load(memory.available_bytes(), size, RESERVE_BYTES):
                        if stop.exists():
                            return False
                        time.sleep(WAIT_SECONDS)
            seen['requests'] += 1
            return True
        for review in screening.REVIEWS:
            items = screening.records(root / 'data_v1', review)
            system = screening.system_message(screening.description(root / 'data' / 'reviews.csv', review))
            out = out_root / queue.slug(model) / review
            say(f'{model} {review}: {len(items)} records')
            for _ in range(1 if args.limit else ATTEMPTS):
                counts = screening.run(backend, model, review, items, system, out, inventory=inventory, server_settings=settings, before_request=ready, limit=args.limit)
                say(f"{model} {review}: {sum((v for k, v in counts.items() if k != 'open'))} requests, {counts[runner.STATUS_ERROR]} errors, {counts['open']} open")
                if not counts['open'] or stop.exists():
                    break
            open_left += counts['open']
            if stop.exists():
                say('STOPPED on request')
                return 1
        backend.unload(model)
    say('QUEUE FINISHED' if not open_left else f'QUEUE ENDED with {open_left} records open')
    return 0 if not open_left else 1
if __name__ == '__main__':
    raise SystemExit(main())
