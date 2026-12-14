"""The exact bound when random rows show lures, and a comparison of the two rounds (post hoc P7)."""
from __future__ import annotations
import argparse
import importlib.util
import itertools
import json
import sys
import time
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import adequacy, estimators, frame, release
from llr import exact_bound as eb
from llr import posthoc_exact as pe
from llr import posthoc_rounds_exact as pr
from llr import second_analysis as sa
from llr import simulation as sim
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
BRANCH = 'iccs-llm-lure-raters'
FRAME_FILE = PAPER / 'data' / 'frame.jsonl'
SHEET_MANIFEST = PAPER / 'results' / 'second_round.manifest.json'
TIERS = PAPER / 'results' / 'second_round_tiers.json'
ANALYSIS = PAPER / 'results' / 'second_round_analysis.json'
OUTPUT = PAPER / 'results' / 'posthoc_rounds_exact.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'posthoc_rounds_exact.manifest.json'
REFERENCES = {'tiebreaker': 'adjudicated', 'pair': 'agreed'}
NOTE = 'Post hoc analysis P7 (docs/DEVIATIONS.md), not a registered analysis. Timings are wall-clock seconds on the machine of the run and are not reproducible to the digit.'
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'exact_bound.py', _PAPER_REL / 'llr' / 'posthoc_rounds_exact.py', _PAPER_REL / 'scripts' / 'posthoc_rounds_exact.py', _PAPER_REL / 'llr' / 'posthoc_exact.py', _PAPER_REL / 'llr' / 'simulation.py', _PAPER_REL / 'scripts' / 'simulate_design.py', _PAPER_REL / 'llr' / 'estimators.py', _PAPER_REL / 'llr' / 'second_analysis.py', _PAPER_REL / 'llr' / 'release.py', _PAPER_REL / 'llr' / 'adequacy.py', _PAPER_REL / 'llr' / 'frame.py', _PAPER_REL / 'scripts' / 'analyse_second_round.py')))

def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, PAPER / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def load(runs_root: Path, second) -> dict:
    round_dir = runs_root / 'second_round'
    sheet_path, key_path = (round_dir / 'sample_blinded.csv', round_dir / 'key.json')
    recorded = json.loads(SHEET_MANIFEST.read_text(encoding='utf-8'))['outputs_sha256']
    for path in (sheet_path, key_path):
        if release.sha256(path) != recorded[path.name]:
            raise ValueError(f'{path.name} differs from the manifest of the sheet')
    digests = second.tier_sheets(json.loads(TIERS.read_text(encoding='utf-8')))
    blinded = second.sheet_strings(sheet_path)
    sheets = {name: second.load_returned(second.returned_sheet(round_dir / 'returned', digest), blinded) for name, digest in digests.items()}
    key = json.loads(key_path.read_text(encoding='utf-8'))
    key_rows = [{'row_id': r['row_id'], 'contract': r['contract'], 'group': r['group']} for r in key['rows']]
    if [r['row_id'] for r in key_rows] != [row_id for row_id, _, _ in blinded]:
        raise ValueError('the rows of the key and of the sheet differ')
    h = [member['contract'] for member in key['h']['members']]
    records = frame.from_json_lines(FRAME_FILE.read_text(encoding='utf-8'))
    design = release.load_design(release.RELEASE_ROOT)
    for cell, size in design.population.items():
        if sum((1 for r in records if (r['chain'], r['stratum']) == cell)) != size:
            raise ValueError(f'stratum {cell}: the frame and the published design disagree')
    roles = release.tier_roles(release.RELEASE_ROOT)
    raters = [*roles['pair'], roles['adjudicator']]
    published_sheets = {r: release.load_sheet(release.sheet_path(r, release.RELEASE_ROOT), set(design.rows)) for r in raters}
    references = adequacy.reference_labels(design, published_sheets, roles)
    published = {reading: references[name] for reading, name in REFERENCES.items()}
    inputs = {'data/frame.jsonl': release.sha256(FRAME_FILE), 'results/second_round.manifest.json': release.sha256(SHEET_MANIFEST), 'results/second_round_tiers.json': release.sha256(TIERS), 'results/second_round_analysis.json': release.sha256(ANALYSIS), 'results/design_simulation.json': release.sha256(PAPER / 'results' / 'design_simulation.json'), 'results/posthoc_exact.json': release.sha256(PAPER / 'results' / 'posthoc_exact.json'), 'runs:second_round/sample_blinded.csv': release.sha256(sheet_path), 'runs:second_round/key.json': release.sha256(key_path), **{f'returned:{name}': digest for name, digest in digests.items()}, 'release:answer_key': release.sha256(release.RELEASE_ROOT / release.ANSWER_KEY), 'release:tier': release.sha256(release.RELEASE_ROOT / release.TIER), **{f'release:ratings_{r}': release.sha256(release.sheet_path(r, release.RELEASE_ROOT)) for r in raters}}
    return {'records': records, 'published': published, 'key_rows': key_rows, 'h': h, 'sheets': sheets, 'inputs': inputs}

def part_a(tables: dict, confidence: float=0.95) -> dict:
    out = {}
    for name in ('final', 'published'):
        table = tables[name]
        triples, h_part, unbounded = eb.b3_parts(table)
        if any((x for _, _, x in triples)):
            raise ValueError(f'{name}: a resolved random row is a lure; part A assumes none')
        zero = eb.exact_upper_bound(triples, confidence)
        rows = [s for s in table['strata'] if s['contracts_outside_h'] and s['random_rows_used']]
        if any((s['unresolved_random_rows'] and (not s['random_rows_used']) for s in table['strata'] if s['contracts_outside_h'])):
            raise ValueError(f'{name}: unresolved rows in a stratum without resolved random rows')
        unresolved_at = [i for i, s in enumerate(rows) for _ in range(s['unresolved_random_rows'])]
        cases, seen_counts = ([], set())
        for size in range(1, len(unresolved_at) + 1):
            for chosen in itertools.combinations(unresolved_at, size):
                counts = tuple((chosen.count(i) for i in range(len(rows))))
                if counts in seen_counts:
                    continue
                seen_counts.add(counts)
                strata = [(m, n + c, c) for (m, n, _), c in zip(triples, counts)]
                search = pe.search_lower_limit(strata, confidence)
                exact = eb.exact_upper_bound(strata, confidence, lower_limit=search)
                conservative = estimators.upper_bound(strata, confidence)
                cases.append({'unresolved_counted_as_lures': size, 'strata_with_counted_rows': sum((1 for c in counts if c)), 'exact': exact['bound'], 'search': search['total'], 'conservative': conservative, 'upper_bound_exact': h_part + exact['bound'] + unbounded, 'upper_bound_conservative': h_part + conservative + unbounded, 'seconds': exact['seconds'], 'largest_front': exact['largest_front'], 'rounding_could_matter': exact['rounding_could_matter']})
        out[name] = {'h_part': h_part, 'unbounded': unbounded, 'zero_event_exact_programme': zero['bound'], 'zero_event_of_record': table['outside_h']['bound_over_sampled_strata'], 'unresolved_as_lures': cases}
    return out

def part_c(data: dict, second_round_labels: dict) -> dict:
    records = data['records']
    band_of = {f"{r['chain']}|{r['address']}": str(r['band']) for r in records}
    cell_of = {f"{r['chain']}|{r['address']}": (str(r['chain']), str(r['stratum'])) for r in records}
    published_keys = {str(r['sampled_row_id']): f"{r['chain']}|{r['address']}" for r in records if r['sampled_row_id']}
    sheet_keys = {str(row['row_id']): str(row['contract']) for row in data['key_rows']}
    group = {str(row['contract']): str(row['group']) for row in data['key_rows']}
    out = {}
    for reading in sa.READINGS:
        labels = sa.labels_by_contract(data['published'][reading], published_keys, second_round_labels[reading], sheet_keys)
        for band, second_group in ((sa.WEAK_BAND, 'weak'), (sa.UNFLAGGED_BAND, 'random')):
            first = sorted((k for k in published_keys.values() if band_of[k] == band))
            second = sorted((k for k, g in group.items() if g == second_group))
            if any((band_of[k] != band for k in second)):
                raise ValueError(f'a row of G-{second_group} lies outside its band')
            entry = {'published_rows': len(first), 'second_round_rows': len(second)}
            for kind in ('lure', 'unresolved'):
                strata = pr.round_strata(cell_of, first, second, labels, kind)
                tail = pr.stratified_upper_tail(strata)
                if kind == 'lure':
                    counted = lambda keys: sum((1 for k in keys if labels[k] is True))
                    resolved = lambda keys: sum((1 for k in keys if labels[k] is not None))
                    entry[kind] = {'published': counted(first), 'published_resolved': resolved(first), 'second_round': counted(second), 'second_round_resolved': resolved(second), **tail}
                else:
                    counted = lambda keys: sum((1 for k in keys if labels[k] is None))
                    entry[kind] = {'published': counted(first), 'second_round': counted(second), **tail}
            out[f'{reading}|{band}'] = entry
    return out

def part_b(band: sim.Band, progress) -> dict:
    cells = []
    for index, cell in enumerate(sim.cells()):
        started = time.perf_counter()
        cells.append(pr.run_cell_exact(band, cell, index))
        progress(f'cell {index + 1}/{len(sim.cells())} {cell} {time.perf_counter() - started:.0f} s')
    return {'settings': {'replicates': pr.P7_REPLICATES, 'exact_up_to': pr.EXACT_UP_TO, 'seed': sim.SEED, 'budget': sim.BUDGET, 'confidence': sim.CONFIDENCE}, 'cells': cells}

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--runs-root', type=Path, default=RUNS_ROOT)
    parser.add_argument('--branch', default=BRANCH)
    args = parser.parse_args(argv)
    second = _script('analyse_second_round')
    differing = second.committed_differences(CODE, args.branch, release.REPO_ROOT)
    if differing:
        print('the code differs from its committed version; nothing read:', *differing, sep='\n  ', file=sys.stderr)
        return 3
    if OUTPUT.exists() or OUTPUT_MANIFEST.exists():
        print(f'{OUTPUT} or its manifest exists; nothing written', file=sys.stderr)
        return 2

    def progress(text: str) -> None:
        print(time.strftime('%H:%M:%S'), text, file=sys.stderr, flush=True)
    data = load(args.runs_root, second)
    tables = pe.band_tables(data['records'], data['published'], data['key_rows'], data['h'], data['sheets'], 'tiebreaker')
    registered = json.loads(ANALYSIS.read_text(encoding='utf-8'))['readings']['tiebreaker']
    if tables['final']['upper_bound'] != registered['B3']['upper_bound']:
        raise ValueError('the bound rebuilt here differs from the registered B3')
    application = part_a(tables)
    progress('part A done')
    round_labels = sa.sheet_labels(data['sheets']['P1'], data['sheets']['P2'], data['sheets']['T'])
    rounds = part_c(data, round_labels)
    progress('part C done')
    simulate_design = _script('simulate_design')
    band = simulate_design.band_from_frame(data['records'])
    p5 = json.loads((PAPER / 'results' / 'design_simulation.json').read_text(encoding='utf-8'))
    if (band.contracts, len(band.sizes), sum(band.published)) != (p5['band']['contracts'], p5['band']['strata'], p5['band']['published_rows']):
        raise ValueError('the band rebuilt here differs from the band of P5')
    if (p5['settings']['seed'], p5['settings']['budget']) != (sim.SEED, sim.BUDGET):
        raise ValueError('the settings of P5 differ from those of the simulation code')
    simulation = part_b(band, progress)
    not_yet_found = [{'strategy': c['strategy'], 'sensitivity': c['sensitivity'], 'lures': c['lures'], 'placement': c['placement'], 'bound_minus_found': c['bound']['mean'] - c['found_mean']} for c in p5['cells']]
    result = {'note': NOTE, 'trial': False, 'application': application, 'rounds': rounds, 'simulation': simulation, 'p5_bound_minus_found': not_yet_found}
    manifest = {'producer': 'papers/llm-lure-raters/scripts/posthoc_rounds_exact.py', 'note': NOTE, 'trial': False, 'branch': args.branch, 'branch_commit': second.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': data['inputs']}
    OUTPUT.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    progress(f'wrote {OUTPUT} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
