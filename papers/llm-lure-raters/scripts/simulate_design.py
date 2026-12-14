"""Simulate a model screen with a random human audit on the frame's unflagged band (post hoc P5)."""
from __future__ import annotations
import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import frame, release
from llr import simulation as sim
BRANCH = 'iccs-llm-lure-raters'
FRAME_FILE = PAPER / 'data' / 'frame.jsonl'
UNFLAGGED = 'none'
OUTPUT = PAPER / 'results' / 'design_simulation.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'design_simulation.manifest.json'
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'simulation.py', _PAPER_REL / 'scripts' / 'simulate_design.py', _PAPER_REL / 'llr' / 'estimators.py', _PAPER_REL / 'llr' / 'second_analysis.py', _PAPER_REL / 'llr' / 'frame.py')))

def band_from_frame(records) -> sim.Band:
    sizes: dict = {}
    published: dict = {}
    for record in records:
        if record['band'] != UNFLAGGED:
            continue
        cell = (record['chain'], record['stratum'])
        sizes[cell] = sizes.get(cell, 0) + 1
        published[cell] = published.get(cell, 0) + (1 if record['sampled_row_id'] else 0)
    order = sorted(sizes)
    return sim.Band(tuple((sizes[c] for c in order)), tuple((published[c] for c in order)))

def _analysis_script():
    spec = importlib.util.spec_from_file_location('analyse_sample', PAPER / 'scripts' / 'analyse_sample.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--branch', default=BRANCH)
    parser.add_argument('--trial', action='store_true')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--replicates', type=int, default=sim.REPLICATES, help='for trials only')
    args = parser.parse_args(argv)
    sample = _analysis_script()
    results_dir = (PAPER / 'results').resolve()
    if args.trial:
        if args.out is None or args.out.resolve().is_relative_to(results_dir):
            print('a trial needs --out outside results/', file=sys.stderr)
            return 2
        output, manifest_path = (args.out, args.out.with_suffix('.manifest.json'))
    else:
        if args.out is not None or args.replicates != sim.REPLICATES:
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
    band = band_from_frame(frame.from_json_lines(FRAME_FILE.read_text(encoding='utf-8')))
    started = time.time()
    result = sim.simulate(band, args.replicates, progress=lambda what: print(f'  {what}', file=sys.stderr, flush=True))
    result['trial'] = bool(args.trial)
    result['note'] = "Post hoc simulation P5 (docs/DEVIATIONS.md) on the strata of the frame's unflagged band. Uses no label and no model answer. Not a registered analysis."
    manifest = {'producer': 'papers/llm-lure-raters/scripts/simulate_design.py', 'trial': bool(args.trial), 'branch': args.branch, 'branch_commit': None if args.trial else sample.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {'data/frame.jsonl': release.sha256(FRAME_FILE)}, 'seconds': round(time.time() - started, 1)}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {output} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
