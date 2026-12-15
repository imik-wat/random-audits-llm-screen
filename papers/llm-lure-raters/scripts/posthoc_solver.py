"""The exact bound by a general solver beside the programme (post hoc P13, not registered)."""
from __future__ import annotations
import argparse
import importlib.util
import json
import multiprocessing
import os
import queue
import sys
import time
from pathlib import Path
import scipy
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import release
from llr import scaling as sc
from llr import solver_baseline as sb
BRANCH = 'iccs-llm-lure-raters'
FRAME_FILE = PAPER / 'data' / 'frame.jsonl'
OUTPUT = PAPER / 'results' / 'posthoc_solver.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'posthoc_solver.manifest.json'
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'solver_baseline.py', _PAPER_REL / 'scripts' / 'posthoc_solver.py', _PAPER_REL / 'llr' / 'scaling.py', _PAPER_REL / 'scripts' / 'posthoc_scaling.py', _PAPER_REL / 'llr' / 'exact_bound.py', _PAPER_REL / 'llr' / 'posthoc_exact.py', _PAPER_REL / 'llr' / 'estimators.py', _PAPER_REL / 'llr' / 'frame.py', _PAPER_REL / 'scripts' / 'simulate_design.py')))

def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, PAPER / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def execute(case: sc.Case, configuration: str, limit: float, memory_cap: int=sb.MEMORY_CAP_BYTES) -> dict:
    resident_bytes = _script('posthoc_scaling').resident_bytes
    context = multiprocessing.get_context('spawn')
    channel = context.Queue()
    process = context.Process(target=sb.child, args=(channel, case.strata, configuration, limit))
    started = time.perf_counter()
    process.start()
    deadline = started + limit + 60.0
    found, ended_early, over_cap = (None, False, 0)
    while found is None and time.perf_counter() < deadline:
        try:
            found = channel.get(timeout=1.0)
        except queue.Empty:
            if not process.is_alive() and channel.empty():
                ended_early = True
                break
            resident = resident_bytes(process.pid)
            if resident > memory_cap:
                over_cap = resident
                break
    if process.is_alive():
        process.terminate()
    process.join(10.0)
    if over_cap:
        return {'run': False, 'reason': f'stopped at the memory cap of {memory_cap} bytes', 'resident_bytes': over_cap}
    if found is None and ended_early:
        return {'run': False, 'reason': f'the child process ended without a result (exit code {process.exitcode})'}
    if found is None:
        return {'run': False, 'reason': f'did not finish within {limit:g} s'}
    if found.get('run') and found['seconds'] > limit:
        return {**found, 'run': False, 'reason': f'did not finish within {limit:g} s'}
    return found

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--branch', default=BRANCH)
    parser.add_argument('--trial', action='store_true')
    parser.add_argument('--out', type=Path)
    parser.add_argument('--grid', choices=sc.GRIDS, help='for trials only')
    parser.add_argument('--max-t', type=int, help='for trials only')
    parser.add_argument('--max-strata', type=int, help='for trials only')
    args = parser.parse_args(argv)
    results_dir = (PAPER / 'results').resolve()
    if args.trial:
        if args.out is None or args.out.resolve().is_relative_to(results_dir):
            print('a trial needs --out outside results/', file=sys.stderr)
            return 2
        output, manifest_path = (args.out, args.out.with_suffix('.manifest.json'))
    else:
        if any((v is not None for v in (args.out, args.grid, args.max_t, args.max_strata))):
            print('--out, --grid, --max-t and --max-strata are for trials only', file=sys.stderr)
            return 2
        output, manifest_path = (OUTPUT, OUTPUT_MANIFEST)
        second = _script('analyse_second_round')
        differing = second.committed_differences(CODE, args.branch, release.REPO_ROOT)
        if differing:
            print('the code differs from its committed version; nothing run:', *differing, sep='\n  ', file=sys.stderr)
            return 3
    if output.exists() or manifest_path.exists():
        print(f'{output} or its manifest exists; nothing written', file=sys.stderr)
        return 2
    code_hashes = {path: release.sha256(release.REPO_ROOT / path) for path in CODE}
    commit = None if args.trial else _script('analyse_second_round').branch_commit(args.branch, release.REPO_ROOT)
    scaling = _script('posthoc_scaling')
    all_cases = sc.cases(scaling.band_shapes(FRAME_FILE))
    if args.trial:
        all_cases = [c for c in all_cases if (args.grid is None or c.grid == args.grid) and (args.max_t is None or c.t <= args.max_t) and (args.max_strata is None or len(c.strata) <= args.max_strata)]
    load_before = os.getloadavg()
    result = sb.study(all_cases, execute, time.perf_counter, progress=lambda what: print(f"{time.strftime('%H:%M:%S')} {what}", file=sys.stderr, flush=True))
    result['trial'] = bool(args.trial)
    manifest = {'producer': 'papers/llm-lure-raters/scripts/posthoc_solver.py', 'note': sb.NOTE, 'trial': bool(args.trial), 'branch': args.branch, 'branch_commit': commit, 'code_sha256': code_hashes, 'inputs_sha256': {'data/frame.jsonl': release.sha256(FRAME_FILE)}, 'machine': {**scaling._machine(), 'scipy': scipy.__version__}, 'load_average_before': list(load_before), 'load_average_after': list(os.getloadavg())}
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {output} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
