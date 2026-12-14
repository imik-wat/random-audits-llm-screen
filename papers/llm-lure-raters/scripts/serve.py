"""Start, inspect or stop the model server of this study (see ``llr/server.py`` for the choices)."""
from __future__ import annotations
import argparse
import json
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import server
from llr.backends import BackendError, OllamaBackend
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
INVENTORY_FILE = PAPER / 'config' / 'models.json'
WAIT_SECONDS = 90

def record_path(runs_root: Path) -> Path:
    return runs_root / 'server' / 'server.json'

def answering_version(port: int) -> 'str | None':
    try:
        return OllamaBackend(f'http://127.0.0.1:{port}').version()
    except BackendError:
        return None

def start(port: int, runs_root: Path) -> int:
    if answering_version(port) is not None:
        print(f'port {port} already answers; not starting', file=sys.stderr)
        return 2
    if server.file_sha256(server.BINARY) != server.BINARY_SHA256:
        print(f'{server.BINARY} does not have the pinned SHA-256; not starting', file=sys.stderr)
        return 2
    logs = runs_root / 'logs'
    logs.mkdir(parents=True, exist_ok=True)
    env = {key: value for key, value in os.environ.items() if not key.startswith('OLLAMA_')}
    env.update(server.environment(port))
    with (logs / 'server.log').open('ab') as log:
        process = subprocess.Popen([str(server.BINARY), 'serve'], env=env, stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True)
    deadline = time.monotonic() + WAIT_SECONDS
    version = None
    while time.monotonic() < deadline and version is None:
        if process.poll() is not None:
            print(f"server exited with {process.returncode}; see {logs / 'server.log'}", file=sys.stderr)
            return 1
        time.sleep(1)
        version = answering_version(port)
    if version != server.RUNTIME_VERSION:
        process.terminate()
        print(f'server reports {version!r}, expected {server.RUNTIME_VERSION}', file=sys.stderr)
        return 1
    backend = OllamaBackend(f'http://127.0.0.1:{port}')
    inventory = json.loads(INVENTORY_FILE.read_text(encoding='utf-8'))
    wrong = []
    for model, entry in sorted(inventory['models'].items()):
        try:
            digest = backend.describe(model)['digest']
        except BackendError as error:
            wrong.append(f'{model}: {error}')
            continue
        if digest != entry['served_manifest_sha256']:
            wrong.append(f'{model}: digest {digest[:12]}... differs from the inventory')
    if wrong:
        process.terminate()
        print('the server does not serve the inventoried weights:', *wrong, sep='\n  ', file=sys.stderr)
        return 1
    record = {**server.settings(port), 'pid': process.pid, 'port': port, 'started_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'models_checked': len(inventory['models'])}
    path = record_path(runs_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(record, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    temporary.replace(path)
    print(f"server {version} on port {port}, pid {process.pid}, {len(inventory['models'])} models with the inventoried digests")
    return 0

def status(port: int, runs_root: Path) -> int:
    print(f'port {port} answers: {answering_version(port)}')
    path = record_path(runs_root)
    print(path.read_text(encoding='utf-8') if path.exists() else 'no server record')
    return 0

def stop(port: int, runs_root: Path) -> int:
    path = record_path(runs_root)
    if not path.exists():
        print('no server record', file=sys.stderr)
        return 2
    record = json.loads(path.read_text(encoding='utf-8'))
    if record.get('port') != port:
        print(f"the record is for port {record.get('port')}", file=sys.stderr)
        return 2
    try:
        os.kill(int(record['pid']), signal.SIGTERM)
    except ProcessLookupError:
        print('the recorded process is gone')
    for _ in range(30):
        if answering_version(port) is None:
            print('stopped')
            return 0
        time.sleep(1)
    print('the port still answers', file=sys.stderr)
    return 1

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('action', choices=('start', 'status', 'stop'))
    parser.add_argument('--port', type=int, default=server.DEFAULT_PORT)
    parser.add_argument('--runs-root', type=Path, default=RUNS_ROOT)
    args = parser.parse_args()
    return {'start': start, 'status': status, 'stop': stop}[args.action](args.port, args.runs_root)
if __name__ == '__main__':
    raise SystemExit(main())
