"""The freeze record of the registration, and its check."""
from __future__ import annotations
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Mapping
from . import prompt
FREEZE_FILE = Path('docs') / 'prereg_freeze.json'
FROZEN_FILES = ('docs/PREREG.md', 'data/frame.jsonl', 'config/models.json', 'llr/prompt.py', 'llr/runner.py', 'llr/backends.py', 'llr/server.py', 'llr/release.py', 'llr/queue.py', 'scripts/queue_confirmatory.py')
DRAFT_MARK = 'DRAFT'

def file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def build_record(paper: Path, protocol: str, now: 'str | None'=None) -> dict:
    files = {}
    for relative in FROZEN_FILES:
        path = paper / relative
        if not path.is_file():
            raise ValueError(f'frozen file missing: {relative}')
        files[relative] = file_sha256(path)
    return {'files': files, 'instrument_digest': prompt.instrument_digest(protocol), 'instrument_version': prompt.INSTRUMENT_VERSION, 'protocol_sha256': hashlib.sha256(protocol.encode('utf-8')).hexdigest(), 'frozen_utc': now or datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}

def differences(paper: Path, record: Mapping, instrument: str) -> list[str]:
    try:
        files = dict(record['files'])
        frozen_instrument = record['instrument_digest']
    except (KeyError, TypeError) as error:
        raise ValueError('freeze record without files or instrument digest') from error
    found = []
    if frozen_instrument != instrument:
        found.append('instrument')
    for relative in FROZEN_FILES:
        if relative not in files:
            found.append(f'{relative} (not in the record)')
            continue
        path = paper / relative
        if not path.is_file():
            found.append(f'{relative} (missing)')
        elif file_sha256(path) != files[relative]:
            found.append(relative)
    return found

def is_draft(registration_text: str) -> bool:
    head = '\n'.join(registration_text.splitlines()[:4])
    return DRAFT_MARK in head
