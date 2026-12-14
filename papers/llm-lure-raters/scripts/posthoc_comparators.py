"""Post hoc analysis P8: the Bonferroni stratified bound beside the bound of record in P5's simulation."""
from __future__ import annotations
import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import comparators, release
from llr import simulation as sim
BRANCH = 'iccs-llm-lure-raters'
FRAME_FILE = PAPER / 'data' / 'frame.jsonl'
P5 = PAPER / 'results' / 'design_simulation.json'
OUTPUT = PAPER / 'results' / 'posthoc_comparators.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'posthoc_comparators.manifest.json'
NOTE = 'Post hoc analysis P8 (docs/DEVIATIONS.md), not a registered analysis. A Bonferroni combination of exact per-stratum bounds beside the bound of record, in the simulation of P5 (same band, cells, seed and replicates).'
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'comparators.py', _PAPER_REL / 'scripts' / 'posthoc_comparators.py', _PAPER_REL / 'llr' / 'simulation.py', _PAPER_REL / 'llr' / 'exact_bound.py', _PAPER_REL / 'llr' / 'posthoc_rounds_exact.py', _PAPER_REL / 'llr' / 'posthoc_exact.py', _PAPER_REL / 'llr' / 'estimators.py', _PAPER_REL / 'llr' / 'second_analysis.py', _PAPER_REL / 'llr' / 'frame.py', _PAPER_REL / 'scripts' / 'simulate_design.py', _PAPER_REL / 'scripts' / 'analyse_second_round.py')))

def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, PAPER / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--branch', default=BRANCH)
    parser.add_argument('--replicates', type=int, default=sim.REPLICATES, help='a smaller number makes a trial: printed, not written, not checked')
    args = parser.parse_args(argv)
    second = _script('analyse_second_round')
    trial = args.replicates != sim.REPLICATES
    if not trial:
        differing = second.committed_differences(CODE, args.branch, release.REPO_ROOT)
        if differing:
            print('the code differs from its committed version; nothing read:', *differing, sep='\n  ', file=sys.stderr)
            return 3
        if OUTPUT.exists() or OUTPUT_MANIFEST.exists():
            print(f'{OUTPUT} or its manifest exists; nothing written', file=sys.stderr)
            return 2
    simulate_design = _script('simulate_design')
    from llr import frame
    band = simulate_design.band_from_frame(frame.from_json_lines(FRAME_FILE.read_text('utf-8')))
    p5 = json.loads(P5.read_text(encoding='utf-8'))
    if (band.contracts, len(band.sizes), sum(band.published)) != (p5['band']['contracts'], p5['band']['strata'], p5['band']['published_rows']):
        raise ValueError('the band rebuilt here differs from the band of P5')
    if (p5['settings']['seed'], p5['settings']['budget'], p5['settings']['replicates']) != (sim.SEED, sim.BUDGET, sim.REPLICATES):
        raise ValueError('the settings of P5 differ from those of the simulation code')
    started = time.time()
    cells = []
    for index, cell in enumerate(sim.cells()):
        cells.append(comparators.run_cell(band, cell, index, replicates=args.replicates))
        print(time.strftime('%H:%M:%S'), f'cell {index + 1}/{len(sim.cells())} {cell}', file=sys.stderr, flush=True)
    if not trial:
        comparators.check_against_p5(cells, p5['cells'])
    result = {'note': NOTE, 'trial': trial, 'cells': cells, 'settings': {'replicates': args.replicates, 'seed': sim.SEED, 'budget': sim.BUDGET, 'confidence': sim.CONFIDENCE}}
    if trial:
        print(json.dumps(result)[:2000])
        return 0
    manifest = {'producer': 'papers/llm-lure-raters/scripts/posthoc_comparators.py', 'note': NOTE, 'trial': False, 'branch': args.branch, 'branch_commit': second.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {'data/frame.jsonl': release.sha256(FRAME_FILE), 'results/design_simulation.json': release.sha256(P5)}, 'seconds': round(time.time() - started, 1)}
    OUTPUT.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {OUTPUT} and its manifest', file=sys.stderr)
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
