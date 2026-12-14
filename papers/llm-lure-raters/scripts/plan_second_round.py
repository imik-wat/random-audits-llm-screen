"""Planning aid for the second human rating round: what further random rows would buy."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import adequacy, estimators as est, release
OUTPUT = PAPER / 'results' / 'second_round_planning.json'
MANIFEST = PAPER / 'results' / 'second_round_planning.manifest.json'
BUDGETS = (0, 50, 100, 150, 200, 250, 300)
REFERENCE = 'adjudicated'
UNFLAGGED, WEAK = ('none', 'weak')

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--force', action='store_true')
    args = parser.parse_args()
    if OUTPUT.exists() and (not args.force):
        print(f'{OUTPUT} exists; pass --force to overwrite', file=sys.stderr)
        return 2
    design = release.load_design()
    roles = release.tier_roles()
    raters = [*roles['pair'], roles['adjudicator']]
    sheets = {r: release.load_sheet(release.sheet_path(r), set(design.rows)) for r in raters}
    labels = adequacy.reference_labels(design, sheets, roles)[REFERENCE]
    grouped = adequacy._by_stratum(design, labels)
    cells = sorted((cell for cell in design.population if cell[1].startswith(UNFLAGGED)))
    if any((sum(grouped.get(cell, [])) for cell in cells)):
        raise ValueError('a positive was labelled in the unflagged band: the zero-event bound does not apply and this planning aid must be rewritten')
    strata = [(design.population[cell], len(grouped.get(cell, []))) for cell in cells]
    if any((labelled == 0 for _, labelled in strata)):
        raise ValueError('an unflagged stratum has no labelled row')
    weighted = adequacy.confusion(design, labels)['weighted']
    rows = []
    for budget in BUDGETS:
        added = est.equalising_allocation(strata, budget)
        bound = est.zero_event_upper_bound([(n, s + a) for (n, s), a in zip(strata, added)], adequacy.UPPER_BOUND_CONFIDENCE)
        after = [(n, s + a) for (n, s), a in zip(strata, added)]
        with_one = [est.upper_bound([(n, s, 1 if i == j else 0) for j, (n, s) in enumerate(after)], adequacy.UPPER_BOUND_CONFIDENCE) for i, a in enumerate(added) if a]
        rows.append({'conservative_upper_bound_if_one_added_row_is_a_lure': max(with_one) if with_one else None, 'added_random_rows': budget, 'strata_receiving_rows': sum((1 for a in added if a)), 'lowest_sampling_fraction_after': min(((s + a) / n for (n, s), a in zip(strata, added))), 'exact_upper_bound_if_none_is_a_lure': bound, 'recall_if_band_at_that_bound': weighted['TP'] / (weighted['TP'] + weighted['FN'] + bound)})
    weak_cells = [cell for cell in design.population if cell[1].startswith(WEAK)]
    weak_sampled = sum((1 for row in design.rows.values() if row.band == WEAK))
    report = {'assumption': 'no lure among the added random rows, except in the column that says one is; rows spread by raising the lowest sampling fraction first; reference label with the tie-breaker', 'confidence': adequacy.UPPER_BOUND_CONFIDENCE, 'unflagged_band': {'contracts': sum((n for n, _ in strata)), 'labelled_rows_now': sum((s for _, s in strata)), 'by_budget': rows}, 'weak_band': {'contracts': sum((design.population[cell] for cell in weak_cells)), 'sampled_rows_now': weak_sampled, 'contracts_not_yet_sampled': sum((design.population[cell] for cell in weak_cells)) - weak_sampled}}
    OUTPUT.write_text(json.dumps(report, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    MANIFEST.write_text(json.dumps({'producer': 'papers/llm-lure-raters/scripts/plan_second_round.py', 'inputs': {str(p.relative_to(release.RELEASE_ROOT)): release.sha256(p) for p in (release.RELEASE_ROOT / release.ANSWER_KEY, release.RELEASE_ROOT / release.TIER, *(release.sheet_path(r) for r in raters))}}, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    for row in rows:
        print(f"  +{row['added_random_rows']:3d} random rows -> bound {row['exact_upper_bound_if_none_is_a_lure']:3d}, recall what-if {row['recall_if_band_at_that_bound']:.3f}; if one is a lure, conservative bound {row['conservative_upper_bound_if_one_added_row_is_a_lure']}")
    print('  weak band:', report['weak_band'])
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
