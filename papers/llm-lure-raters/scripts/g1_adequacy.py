"""Gate G1: write ``results/g1_adequacy.json`` from the public release of the human-rated sample."""
from __future__ import annotations
import argparse
import json
import subprocess
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import adequacy, release
OUTPUT = PAPER / 'results' / 'g1_adequacy.json'
MANIFEST = PAPER / 'results' / 'g1_adequacy.manifest.json'

def git_commit(root: Path) -> str:
    try:
        return subprocess.run(['git', '-C', str(root), 'rev-parse', '--short', 'HEAD'], check=True, capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return 'unknown'

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--release-root', type=Path, default=release.RELEASE_ROOT)
    parser.add_argument('--force', action='store_true', help='overwrite an existing output')
    args = parser.parse_args()
    if OUTPUT.exists() and (not args.force):
        print(f'{OUTPUT} exists; pass --force to overwrite', file=sys.stderr)
        return 2
    root = args.release_root
    design = release.load_design(root)
    roles = release.tier_roles(root)
    raters = [*roles['pair'], roles['adjudicator'], *roles['author_raters']]
    row_ids = set(design.rows)
    sheets = {rater: release.load_sheet(release.sheet_path(rater, root), row_ids) for rater in raters}
    published_path = root / release.EVALUATION
    published = json.loads(published_path.read_text(encoding='utf-8'))
    report = adequacy.build_report(design, sheets, roles, published)
    inputs = [root / release.ANSWER_KEY, root / release.TIER, published_path, *(release.sheet_path(rater, root) for rater in raters)]
    manifest = {'producer': 'papers/llm-lure-raters/scripts/g1_adequacy.py', 'git_commit': git_commit(release.REPO_ROOT), 'note': "this paper's tree was not under version control when the file was written", 'inputs': {str(path.relative_to(root)): release.sha256(path) for path in inputs}, 'rater_roles': {'pair': list(roles['pair']), 'adjudicator': roles['adjudicator'], 'author_raters': list(roles['author_raters'])}}
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {OUTPUT.relative_to(PAPER)}; published analysis reproduced')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
