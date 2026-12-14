"""Write ``config/models.json``: the candidate models and the manifests the pinned server serves."""
from __future__ import annotations
import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import models, server
from llr.backends import BackendError, OllamaBackend
OUTPUT = PAPER / 'config' / 'models.json'
SPARE_PORT = 11437

def reported_digests(port: int=SPARE_PORT) -> dict:
    if server.file_sha256(server.BINARY) != server.BINARY_SHA256:
        raise ValueError(f'{server.BINARY} does not have the pinned SHA-256')
    backend = OllamaBackend(f'http://127.0.0.1:{port}')
    try:
        backend.version()
    except BackendError:
        pass
    else:
        raise ValueError(f'port {port} already answers')
    env = {key: value for key, value in os.environ.items() if not key.startswith('OLLAMA_')}
    env.update(server.environment(port))
    process = subprocess.Popen([str(server.BINARY), 'serve'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        for _ in range(90):
            try:
                version = backend.version()
                break
            except BackendError:
                time.sleep(1)
        else:
            raise ValueError('the pinned server did not answer')
        if version != server.RUNTIME_VERSION:
            raise ValueError(f'the pinned server reports {version}')
        listed = backend.listed()
    finally:
        process.terminate()
        process.wait(timeout=60)
    return {entry['name']: entry['digest'] for entry in listed}

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    previous = json.loads(OUTPUT.read_text(encoding='utf-8')) if OUTPUT.exists() else None
    if previous is not None and (not args.force):
        print(f'{OUTPUT} exists; pass --force to overwrite', file=sys.stderr)
        return 2
    found = models.inventory(reported_digests())
    if previous is not None:
        changed = []
        for tag, entry in found['models'].items():
            old = previous['models'].get(tag, {})
            recorded = old.get('legacy_manifest_sha256') or old.get('manifest_sha256')
            if recorded != entry['legacy_manifest_sha256']:
                changed.append(tag)
        if changed or set(previous['models']) != set(found['models']):
            print(f'the store differs from the previous inventory: {changed}', file=sys.stderr)
            return 1
    found['rule'] = "every model in the local store, one tag per model; tags listed under 'excluded' are left out for the reason given"
    found['identity'] = 'served_manifest_sha256 is the digest the pinned server reports and the runner checks; legacy_manifest_sha256 is the per-tag manifest file, which the first inventory (2026-11-18) recorded as manifest_sha256'
    found['server'] = {'runtime_version': server.RUNTIME_VERSION, 'binary_sha256': server.BINARY_SHA256}
    OUTPUT.write_text(json.dumps(found, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    for tag, entry in found['models'].items():
        print(f"  {tag:28s} {entry['layer_bytes'] / 1000000000.0:6.1f} GB  served {entry['served_manifest_sha256'][:12]}  {entry['runner'] or '-':9s} params {json.dumps(entry['default_params'], sort_keys=True)}")
    print(f"  {len(found['models'])} models, {len(found['excluded'])} tag excluded")
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
