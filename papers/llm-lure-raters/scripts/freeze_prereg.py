"""Write the freeze record of the registration, ``docs/prereg_freeze.json`` (``llr/freeze.py``)."""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import freeze, prompt

def uncommitted(paper: Path) -> list[str]:
    repo = paper.parents[1]
    branch = 'iccs-llm-lure-raters'
    found = []
    for relative in freeze.FROZEN_FILES:
        path = f'papers/{paper.name}/{relative}'
        shown = subprocess.run(['git', '-C', str(repo), 'show', f'{branch}:{path}'], capture_output=True)
        if shown.returncode != 0 or shown.stdout != (paper / relative).read_bytes():
            found.append(relative)
    return found

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    record = freeze.build_record(PAPER, prompt.protocol_text())
    target = PAPER / freeze.FREEZE_FILE
    problems = []
    if freeze.is_draft((PAPER / 'docs' / 'PREREG.md').read_text(encoding='utf-8')):
        problems.append('the registration still calls itself a draft')
    if target.exists():
        problems.append(f'{freeze.FREEZE_FILE} exists; a change after the freeze is a deviation')
    changed = uncommitted(PAPER)
    if changed:
        problems.append(f'not committed on the study branch: {changed}')
    print(json.dumps(record, indent=1, sort_keys=True))
    for problem in problems:
        print('would refuse: ' + problem, file=sys.stderr)
    if not args.write:
        return 0
    if problems:
        return 2
    target.write_text(json.dumps(record, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'written {target}; commit it now', file=sys.stderr)
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
