"""Run a union-intersection bound in the replicates of P14 (post hoc P16, docs/DEVIATIONS.md)."""
from __future__ import annotations
import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
sys.path.insert(0, str(PAPER / 'scripts'))
from llr import frame, release, screen_design
from llr import union_intersection as ui
import simulate_design as p5
OUTPUT = PAPER / 'results' / 'posthoc_union.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'posthoc_union.manifest.json'
REL = 'papers/llm-lure-raters/'
CODE = tuple((REL + p for p in ('llr/union_intersection.py', 'scripts/posthoc_union.py', 'llr/screen_design.py', 'llr/simulation.py', 'scripts/simulate_design.py', 'llr/estimators.py', 'llr/posthoc_exact.py', 'llr/comparators.py', 'llr/exact_bound.py', 'llr/second_analysis.py', 'llr/frame.py')))
CHUNK = 50

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--branch', default=p5.BRANCH)
    parser.add_argument('--workers', type=int, default=6)
    parser.add_argument('--trial', action='store_true')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--replicates', type=int, default=ui.REPLICATES, help='for trials only')
    args = parser.parse_args(argv)
    sample = p5._analysis_script()
    if args.trial:
        if args.out is None or args.out.resolve().is_relative_to((PAPER / 'results').resolve()):
            print('a trial needs --out outside results/', file=sys.stderr)
            return 2
        output, manifest_path = (args.out, args.out.with_suffix('.manifest.json'))
    else:
        if args.out is not None or args.replicates != ui.REPLICATES:
            print('--out and --replicates are for trials only', file=sys.stderr)
            return 2
        output, manifest_path = (OUTPUT, OUTPUT_MANIFEST)
        differing = sample.committed_differences(CODE, args.branch, release.REPO_ROOT)
        if differing:
            print('the code differs from its committed version; nothing run:', *differing, sep='\n  ', file=sys.stderr)
            return 3
    if output.exists() or manifest_path.exists():
        print(f'{output} or its manifest exists; nothing written', file=sys.stderr)
        return 2
    band = p5.band_from_frame(frame.from_json_lines(p5.FRAME_FILE.read_text(encoding='utf-8')))
    code = {path: release.sha256(release.REPO_ROOT / path) for path in CODE}
    commit = None if args.trial else sample.branch_commit(args.branch, release.REPO_ROOT)
    started = time.time()
    cells = []
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = [(k, placement, [pool.submit(ui.part, band, k, placement, range(i, min(i + CHUNK, args.replicates))) for i in range(0, args.replicates, CHUNK)]) for placement in screen_design.PLACEMENTS for k in ui.K_VALUES]
        for k, placement, futures in jobs:
            records = [r for f in futures for r in f.result()]
            cells += ui.summarise(records, k, placement)
            print(f"  {time.strftime('%H:%M:%S')} {placement} K={k} done", file=sys.stderr, flush=True)
    result = {'cells': cells, 'settings': ui.settings(args.replicates), 'trial': bool(args.trial), 'band': {'strata': len(band.sizes), 'contracts': band.contracts, 'published_rows': sum(band.published)}, 'note': ui.NOTE}
    manifest = {'producer': REL + 'scripts/posthoc_union.py', 'trial': bool(args.trial), 'branch': args.branch, 'branch_commit': commit, 'code_sha256': code, 'inputs_sha256': {'data/frame.jsonl': release.sha256(p5.FRAME_FILE)}, 'seconds': round(time.time() - started, 1)}
    output.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {output} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
