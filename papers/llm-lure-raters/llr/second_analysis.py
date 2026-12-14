"""Registered analyses after the second human round (registration, section 7): B1 to B5."""
from __future__ import annotations
from fractions import Fraction
from math import comb
from typing import Callable, Iterable, Mapping, Sequence
from . import estimators
from .agreement import clopper_pearson, cohen_kappa, paired
from .release import FLAGGED_BAND, VOCABULARY, adjudicated, agreed, conjunction
UNFLAGGED_BAND, WEAK_BAND = ('none', 'weak')
B3_CONFIDENCE = 0.95
B5_CONFIDENCE = 0.975
INTERVAL_CONFIDENCE = 0.95
FISHER_LEVEL = 0.05
READINGS = ('tiebreaker', 'pair')
FOUND = 'the panel found lures that the rule missed'
NONE_FOUND = 'the panel found no lure that the rule missed'
Label = 'bool | None'
Cell = tuple[str, str]
NonlureBound = Callable[[Sequence[tuple[int, int, int]], float], int]

def sheet_labels(first: Mapping[str, Mapping[str, str]], second: Mapping[str, Mapping[str, str]], tiebreaker: Mapping[str, Mapping[str, str]]) -> dict[str, object]:
    rows = set(first)
    if set(second) != rows or set(tiebreaker) != rows:
        raise ValueError('the three sheets do not cover the same rows')
    pair: dict[str, Label] = {}
    reference: dict[str, Label] = {}
    decided = 0
    for row_id in sorted(rows):
        a, b = (conjunction(first[row_id]), conjunction(second[row_id]))
        c = conjunction(tiebreaker[row_id])
        pair[row_id] = agreed(a, b)
        reference[row_id] = adjudicated(a, b, c)
        if pair[row_id] is None and c is not None:
            decided += 1
    return {'tiebreaker': reference, 'pair': pair, 'rows': len(rows), 'rows_where_the_pair_do_not_agree': sum((1 for v in pair.values() if v is None)), 'rows_decided_by_the_tiebreaker': decided, 'rows_unresolved_in_the_tiebreaker_reading': sum((1 for v in reference.values() if v is None))}

def labels_by_contract(published: Mapping[str, Label], published_keys: Mapping[str, str], sheet: Mapping[str, Label], sheet_keys: Mapping[str, str]) -> dict[str, Label]:
    out: dict[str, Label] = {}
    for labels, keys in ((published, published_keys), (sheet, sheet_keys)):
        for row_id, value in labels.items():
            if row_id not in keys:
                raise ValueError(f'row {row_id} has no contract')
            key = keys[row_id]
            if key in out:
                raise ValueError(f'contract {key} has more than one human label')
            out[key] = value
    return out

def count(keys: Iterable[str], labels: Mapping[str, Label]) -> dict[str, int]:
    keys = list(keys)
    if len(set(keys)) != len(keys):
        raise ValueError('a contract is counted twice')
    missing = [k for k in keys if k not in labels]
    if missing:
        raise ValueError(f'{len(missing)} contracts have no human label')
    values = [labels[k] for k in keys]
    return {'rows': len(values), 'lures': sum((1 for v in values if v is True)), 'not_lures': sum((1 for v in values if v is False)), 'unresolved': sum((1 for v in values if v is None))}

def b1(h: Sequence[str], random_rows: Sequence[str], labels: Mapping[str, Label]) -> dict:
    in_h = count(h, labels)
    return {'h': in_h, 'random_rows_of_the_unflagged_band': count(random_rows, labels), 'reading': FOUND if in_h['lures'] >= 1 else NONE_FOUND}

def fisher_greater(lures_a: int, rows_a: int, lures_b: int, rows_b: int) -> float:
    for lures, rows in ((lures_a, rows_a), (lures_b, rows_b)):
        if rows < 0 or not 0 <= lures <= rows:
            raise ValueError('each group needs 0 <= lures <= rows')
    total, lures = (rows_a + rows_b, lures_a + lures_b)
    if total == 0:
        raise ValueError('no rows')
    denominator = comb(total, rows_a)
    tail = sum((Fraction(comb(lures, i) * comb(total - lures, rows_a - i), denominator) for i in range(lures_a, min(lures, rows_a) + 1)))
    return float(tail)

def _yield(counts: Mapping[str, int]) -> dict:
    resolved = counts['lures'] + counts['not_lures']
    interval = clopper_pearson(counts['lures'], resolved, INTERVAL_CONFIDENCE)
    return {'rated_rows': resolved, 'lures': counts['lures'], 'unresolved_rows_left_out': counts['unresolved'], 'yield': counts['lures'] / resolved if resolved else None, 'exact_interval_95': list(interval) if interval else None}

def b2(h: Sequence[str], g_random: Sequence[str], labels: Mapping[str, Label]) -> dict:
    in_h, in_random = (_yield(count(h, labels)), _yield(count(g_random, labels)))
    p_value = None
    if in_h['rated_rows'] and in_random['rated_rows']:
        p_value = fisher_greater(in_h['lures'], in_h['rated_rows'], in_random['lures'], in_random['rated_rows'])
    return {'h': in_h, 'g_random': in_random, 'fisher_one_sided_p': p_value, 'level': FISHER_LEVEL, 'higher_yield_in_h': None if p_value is None else p_value < FISHER_LEVEL, 'secondary': True}

def b3(cells_of: Mapping[str, Cell], h: Sequence[str], random_rows: Sequence[str], labels: Mapping[str, Label], confidence: float=B3_CONFIDENCE, unresolved_as_lures: bool=False) -> dict:
    outside_band = [k for k in list(h) + list(random_rows) if k not in cells_of]
    if outside_band:
        raise ValueError(f'{len(outside_band)} contracts of H or of the random rows lie outside the band')
    in_h = count(h, labels)
    h_set = set(h)
    random_outside_h = [k for k in random_rows if k not in h_set]
    count(random_outside_h, labels)
    size: dict[Cell, int] = {}
    for cell in cells_of.values():
        size[cell] = size.get(cell, 0) + 1
    in_h_by_cell: dict[Cell, int] = {}
    for key in h_set:
        in_h_by_cell[cells_of[key]] = in_h_by_cell.get(cells_of[key], 0) + 1
    sampled = {cell: [0, 0, 0] for cell in size}
    for key in random_outside_h:
        value = labels[key]
        part = sampled[cells_of[key]]
        if value is None:
            part[2] += 1
        else:
            part[0] += 1
            part[1] += int(value)
    triples: list[tuple[int, int, int]] = []
    table = []
    unbounded_strata = unbounded_contracts = 0
    for cell in sorted(size):
        outside = size[cell] - in_h_by_cell.get(cell, 0)
        resolved, lures, unresolved = sampled[cell]
        drawn, events = (resolved, lures)
        if unresolved_as_lures:
            drawn, events = (resolved + unresolved, lures + unresolved)
        table.append({'chain': cell[0], 'stratum': cell[1], 'contracts_outside_h': outside, 'random_rows_used': drawn, 'lures': events, 'unresolved_random_rows': unresolved})
        if outside == 0:
            continue
        if drawn == 0:
            unbounded_strata += 1
            unbounded_contracts += outside
            continue
        triples.append((outside, drawn, events))
    bound_outside = estimators.upper_bound(triples, confidence) if triples else 0
    seen = sum((t[2] for t in triples))
    h_part = in_h['lures'] + in_h['unresolved']
    return {'confidence': confidence, 'unresolved_random_rows_counted_as': 'lures' if unresolved_as_lures else 'not sampled', 'h': in_h, 'h_part': h_part, 'outside_h': {'contracts': sum(size.values()) - len(h_set), 'random_rows_used': sum((t[1] for t in triples)), 'lures_seen': seen, 'branch': 'exact (no lure seen)' if seen == 0 else 'conservative (lures seen)', 'bound_over_sampled_strata': bound_outside, 'strata_without_random_rows': unbounded_strata, 'contracts_in_strata_without_random_rows': unbounded_contracts, 'bound': bound_outside + unbounded_contracts}, 'upper_bound': h_part + bound_outside + unbounded_contracts, 'strata': table}

def b4(weak: Sequence[str], labels: Mapping[str, Label]) -> dict:
    counts = count(weak, labels)
    return {**counts, 'lures_at_most': counts['lures'] + counts['unresolved']}

def _recall(found: int, missed: int) -> 'float | None':
    return found / (found + missed) if found + missed else None

def b5(flagged: Sequence[tuple[int, Sequence[Label]]], nonlure_bound: NonlureBound, missed_upper: int, missed_upper_worst: int, missed_seen: int, confidence: float=B5_CONFIDENCE) -> dict:
    if not flagged:
        raise ValueError('no flagged strata')
    population = sum((size for size, _ in flagged))
    primary, worst = ([], [])
    seen_nonlures = 0
    for size, values in flagged:
        resolved = sum((1 for v in values if v is not None))
        nonlures = sum((1 for v in values if v is False))
        unresolved = len(values) - resolved
        if len(values) > size:
            raise ValueError('more sampled rows than contracts in a flagged stratum')
        primary.append((size, resolved, nonlures))
        worst.append((size, len(values), nonlures + unresolved))
        seen_nonlures += nonlures
    bounds = {}
    for name, strata in (('primary', primary), ('worst_case', worst)):
        value = int(nonlure_bound(strata, confidence))
        if not sum((s[2] for s in strata)) <= value <= population:
            raise ValueError(f'the non-lure bound ({name}) is outside [events seen, contracts]')
        bounds[name] = value
    return {'confidence_of_each_bound': confidence, 'joint_confidence': round(1.0 - 2.0 * (1.0 - confidence), 10), 'flagged_contracts': population, 'flagged_rows': sum((len(v) for _, v in flagged)), 'flagged_rows_unresolved': sum((1 for _, v in flagged for x in v if x is None)), 'nonlures_seen_among_flagged_rows': seen_nonlures, 'nonlures_among_flagged_upper_bound': bounds['primary'], 'nonlures_among_flagged_upper_bound_worst_case': bounds['worst_case'], 'missed_lures_upper_bound': missed_upper, 'missed_lures_upper_bound_worst_case': missed_upper_worst, 'missed_lures_seen': missed_seen, 'recall_lower_end': _recall(population - bounds['primary'], missed_upper), 'recall_lower_end_worst_case': _recall(population - bounds['worst_case'], missed_upper_worst), 'recall_upper_end': _recall(population - seen_nonlures, missed_seen)}

def sheet_agreement(sheets: Mapping[str, Mapping[str, Mapping[str, str]]]) -> dict:
    names = sorted(sheets)
    out = {}
    for i, first in enumerate(names):
        for second in names[i + 1:]:
            a, b = (sheets[first], sheets[second])
            block = {}
            for field in VOCABULARY:
                pairs = paired({k: v[field] for k, v in a.items()}, {k: v[field] for k, v in b.items()})
                block[field] = {'rows': len(pairs), 'kappa': cohen_kappa(pairs)}
            pairs = paired({k: conjunction(v) for k, v in a.items()}, {k: conjunction(v) for k, v in b.items()})
            block['derived_label'] = {'rows': len(pairs), 'kappa': cohen_kappa(pairs)}
            out[f'{first}-{second}'] = block
    return out

def analyse(records: Sequence[Mapping[str, object]], published: Mapping[str, Mapping[str, Label]], key_rows: Sequence[Mapping[str, object]], h: Sequence[str], sheets: Mapping[str, Mapping[str, Mapping[str, str]]], nonlure_bound: NonlureBound) -> dict:
    if set(sheets) != {'P1', 'P2', 'T'}:
        raise ValueError('sheets must be P1 and P2 (the pair) and T (the tie-breaker)')
    if set(published) != set(READINGS):
        raise ValueError('published labels must give both readings')
    band_of = {f"{r['chain']}|{r['address']}": str(r['band']) for r in records}
    cell_of = {f"{r['chain']}|{r['address']}": (str(r['chain']), str(r['stratum'])) for r in records}
    if len(band_of) != len(records):
        raise ValueError('the frame lists a contract twice')
    published_keys = {str(r['sampled_row_id']): f"{r['chain']}|{r['address']}" for r in records if r['sampled_row_id']}
    for reading in READINGS:
        if set(published[reading]) != set(published_keys):
            raise ValueError(f'published {reading} labels do not cover the sampled rows')
    sheet_keys = {str(row['row_id']): str(row['contract']) for row in key_rows}
    if set(sheet_keys) != set(sheets['T']):
        raise ValueError('the key and the sheets list different rows')
    group = {str(row['contract']): str(row['group']) for row in key_rows}
    if any((key not in band_of for key in group)):
        raise ValueError('a sheet row names a contract outside the frame')
    if set(group) & set(published_keys.values()):
        raise ValueError('a sheet row repeats a contract of the published sample')
    unknown = {g for g in group.values()} - {'weak', 'random', 'model'}
    if unknown:
        raise ValueError(f'unknown sheet groups {sorted(unknown)}')
    if not {k for k, g in group.items() if g == 'model'} <= set(h):
        raise ValueError('a row of the model group is not a contract of H')
    g_random = sorted((k for k, g in group.items() if g == 'random'))
    g_weak = sorted((k for k, g in group.items() if g == 'weak'))
    h = list(h)
    published_random = sorted((k for k in published_keys.values() if band_of[k] == UNFLAGGED_BAND))
    for name, keys, band in (('H', h, UNFLAGGED_BAND), ('G-random', g_random, UNFLAGGED_BAND), ('G-weak', g_weak, WEAK_BAND)):
        if any((band_of.get(k) != band for k in keys)):
            raise ValueError(f'{name} holds a contract outside the {band} band')
    weak = sorted((k for k, b in band_of.items() if b == WEAK_BAND))
    rated_weak = set(g_weak) | {k for k in published_keys.values() if band_of[k] == WEAK_BAND}
    if rated_weak != set(weak):
        raise ValueError('the weak band is not rated in full')
    random_rows = published_random + g_random
    unflagged_cells = {k: cell_of[k] for k, b in band_of.items() if b == UNFLAGGED_BAND}
    round_labels = sheet_labels(sheets['P1'], sheets['P2'], sheets['T'])
    labels = {reading: labels_by_contract(published[reading], published_keys, round_labels[reading], sheet_keys) for reading in READINGS}
    on_sheet = set(group)
    off_sheet_h = [k for k in h if k not in on_sheet and k not in published_keys.values()]
    if off_sheet_h:
        raise ValueError(f'{len(off_sheet_h)} contracts of H have no human label')
    result: dict[str, object] = {'readings': {}}
    for reading in READINGS:
        lab = labels[reading]
        block: dict[str, object] = {'B1': b1(h, random_rows, lab), 'B3': b3(unflagged_cells, h, random_rows, lab), 'B3_unresolved_random_rows_as_lures': b3(unflagged_cells, h, random_rows, lab, unresolved_as_lures=True), 'B4': b4(weak, lab)}
        if reading == 'tiebreaker':
            block['B2'] = b2(h, g_random, lab)
            block['B3_without_h_description'] = b3(unflagged_cells, [], random_rows, lab)
            at_b5 = b3(unflagged_cells, h, random_rows, lab, B5_CONFIDENCE)
            at_b5_worst = b3(unflagged_cells, h, random_rows, lab, B5_CONFIDENCE, unresolved_as_lures=True)
            flagged_cells = sorted({cell_of[k] for k, b in band_of.items() if b == FLAGGED_BAND})
            flagged = []
            for cell in flagged_cells:
                size = sum((1 for k, b in band_of.items() if b == FLAGGED_BAND and cell_of[k] == cell))
                values = [lab[k] for k in published_keys.values() if band_of[k] == FLAGGED_BAND and cell_of[k] == cell]
                flagged.append((size, values))
            weak_block = block['B4']
            missed_seen = sum((1 for k, b in band_of.items() if b in (UNFLAGGED_BAND, WEAK_BAND) and lab.get(k) is True))
            block['B5'] = b5(flagged, nonlure_bound, weak_block['lures_at_most'] + at_b5['upper_bound'], weak_block['lures_at_most'] + at_b5_worst['upper_bound'], missed_seen)
            block['B5']['b3_bound_at_this_level'] = at_b5['upper_bound']
            block['B5']['b3_bound_at_this_level_worst_case'] = at_b5_worst['upper_bound']
        result['readings'][reading] = block
    result['round'] = {key: value for key, value in round_labels.items() if key not in READINGS}
    result['groups'] = {'h': len(h), 'h_on_the_sheet': sum((1 for k in h if k in on_sheet)), 'g_random': len(g_random), 'g_weak': len(g_weak), 'published_random_rows_of_the_unflagged_band': len(published_random), 'weak_band': len(weak), 'unflagged_band': len(unflagged_cells)}
    result['agreement_description'] = sheet_agreement(sheets)
    return result
