"""Check a copy of the release against its manifest and the code digests it records."""
from __future__ import annotations
import argparse
import hashlib
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import codehash
SKIPPED = ('.git', 'papers/lure-broadcast/release_repo', '__pycache__')

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--root', type=Path, default=PAPER.parents[1])
    args = parser.parse_args(argv)
    root = args.root
    listed = json.loads((root / 'RELEASE_MANIFEST.json').read_text(encoding='utf-8'))['files']
    edits = json.loads((root / 'RELEASE_EDITS.json').read_text(encoding='utf-8'))
    problems = []
    for path, entry in sorted(listed.items()):
        target = root / path
        if not target.is_file():
            problems.append(f'missing: {path}')
        elif sha256(target) != entry['sha256']:
            problems.append(f'digest differs: {path}')
    present = {p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file()}
    extra = sorted((p for p in present - set(listed) - {'RELEASE_MANIFEST.json'} if not any((p == s or p.startswith(s + '/') or f'/{s}/' in f'/{p}' for s in SKIPPED))))
    problems += [f'not in the manifest: {p}' for p in extra]
    edited = {e['path']: e for e in edits['files']}
    for path, entry in sorted(edited.items()):
        if 'code_digest' in entry and (root / path).is_file():
            if codehash.code_digest((root / path).read_text(encoding='utf-8')) != entry['code_digest']:
                problems.append(f'code digest differs from the code of record: {path}')
    if sys.version.split()[0].rsplit('.', 1)[0] != edits['python']:
        print(f"note: code digests were recorded under Python {edits['python']}; they may differ under another version")
    print('Code files recorded by the result manifests:')
    for manifest in sorted((root / 'papers' / 'llm-lure-raters' / 'results').glob('*.manifest.json')):
        recorded = json.loads(manifest.read_text(encoding='utf-8')).get('code_sha256') or {}
        for path, digest in sorted(recorded.items()):
            target = root / path
            if target.is_file() and sha256(target) == digest:
                state = 'as recorded'
            elif path in edited and edited[path]['sha256_of_record'] == digest:
                state = 'comments, docstrings or notes edited, code as recorded'
            else:
                state = 'differs from the code that produced the result'
            print(f'  {manifest.name}: {path}: {state}')
    for problem in problems:
        print('PROBLEM', problem)
    print('release check:', 'passed' if not problems else f'{len(problems)} problems')
    return 0 if not problems else 1
if __name__ == '__main__':
    raise SystemExit(main())
