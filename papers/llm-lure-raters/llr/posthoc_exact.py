"""Post hoc analysis P6 (``docs/DEVIATIONS.md``): the bound when random rows show lures, the"""
from __future__ import annotations
import itertools
import math
from typing import Mapping, Sequence
from . import estimators
from . import second_analysis as sa
Stratum = tuple[int, int, int]
MOVE_TOLERANCE = 1e-12
ALPHA_MARGIN = 1e-12

def _check(strata: Sequence[Stratum], confidence: float) -> None:
    if not strata:
        raise ValueError('no strata')
    if not 0.0 < confidence < 1.0:
        raise ValueError('confidence must lie strictly between 0 and 1')
    for size, sampled, lures in strata:
        if size <= 0 or not 1 <= sampled <= size or (not 0 <= lures <= sampled):
            raise ValueError('each stratum needs 1 <= n_h <= M_h and 0 <= x_h <= n_h')

def pmf_upto(size: int, positives: int, sampled: int, top: int) -> list[float]:
    total = math.comb(size, sampled)
    return [math.comb(positives, j) * math.comb(size - positives, sampled - j) / total if j <= min(positives, sampled) and sampled - j <= size - positives else 0.0 for j in range(top + 1)]

def chance_at_most(strata: Sequence[Stratum], split: Sequence[int], top: int) -> float:
    dist = [1.0] + [0.0] * top
    for (size, sampled, _), positives in zip(strata, split):
        pmf = pmf_upto(size, positives, sampled, top)
        dist = [sum((dist[i] * pmf[j - i] for i in range(j + 1))) for j in range(top + 1)]
    return sum(dist)

def _room(strata: Sequence[Stratum], split: Sequence[int], h: int) -> bool:
    size, sampled, lures = strata[h]
    return split[h] < size - sampled + lures

def search_lower_limit(strata: Sequence[Stratum], confidence: float=0.95) -> dict:
    _check(strata, confidence)
    alpha = 1.0 - confidence + ALPHA_MARGIN
    top = sum((lures for _, _, lures in strata))
    split = [lures for _, _, lures in strata]
    chance = chance_at_most(strata, split, top)
    if chance <= alpha:
        return {'total': top, 'split': split, 'chance': chance}
    while True:
        best_h, best_chance = (-1, alpha)
        for h in range(len(strata)):
            if not _room(strata, split, h):
                continue
            split[h] += 1
            value = chance_at_most(strata, split, top)
            split[h] -= 1
            if value > best_chance:
                best_h, best_chance = (h, value)
        if best_h >= 0:
            split[best_h] += 1
            chance = best_chance
            continue
        best_move, best_move_chance = (None, chance + MOVE_TOLERANCE)
        for a, b in itertools.permutations(range(len(strata)), 2):
            if split[a] <= strata[a][2] or not _room(strata, split, b):
                continue
            split[a] -= 1
            split[b] += 1
            value = chance_at_most(strata, split, top)
            split[a] += 1
            split[b] -= 1
            if value > best_move_chance:
                best_move, best_move_chance = ((a, b), value)
        if best_move is None:
            break
        a, b = best_move
        split[a] -= 1
        split[b] += 1
        chance = best_move_chance
    return {'total': sum(split), 'split': split, 'chance': chance}

def bracket(strata: Sequence[Stratum], confidence: float=0.95) -> dict:
    found = search_lower_limit(strata, confidence)
    conservative = estimators.upper_bound(strata, confidence)
    if found['total'] > conservative:
        raise ValueError('an admissible split exceeds the conservative bound')
    return {'lures_seen': sum((x for _, _, x in strata)), 'lower_limit': found['total'], 'conservative': conservative, 'gap': conservative - found['total']}

def proportional_allocation(sizes: Sequence[int], total: int) -> list[int]:
    if total < len(sizes) or total > sum(sizes) or any((s <= 0 for s in sizes)):
        raise ValueError('need one row per stratum and no more rows than units')
    whole = sum(sizes)
    shares = [total * s / whole for s in sizes]
    rows = [min(s, max(1, math.floor(x))) for s, x in zip(sizes, shares)]
    while sum(rows) != total:
        if sum(rows) < total:
            order = sorted((i for i in range(len(sizes)) if rows[i] < sizes[i]), key=lambda i: (rows[i] - shares[i], i))
            rows[order[0]] += 1
        else:
            order = sorted((i for i in range(len(sizes)) if rows[i] > 1), key=lambda i: (shares[i] - rows[i], i))
            rows[order[0]] -= 1
    return rows

def fraction_limit(pairs: Sequence[tuple[int, int]], confidence: float=0.95) -> float:
    return -math.log(1.0 - confidence) / min((sampled / size for size, sampled in pairs))

def band_tables(records: Sequence[Mapping], published: Mapping[str, Mapping], key_rows: Sequence[Mapping], h: Sequence[str], sheets: Mapping[str, Mapping], reading: str='tiebreaker') -> dict:
    band_of = {f"{r['chain']}|{r['address']}": str(r['band']) for r in records}
    cell_of = {f"{r['chain']}|{r['address']}": (str(r['chain']), str(r['stratum'])) for r in records}
    published_keys = {str(r['sampled_row_id']): f"{r['chain']}|{r['address']}" for r in records if r['sampled_row_id']}
    sheet_keys = {str(row['row_id']): str(row['contract']) for row in key_rows}
    group = {str(row['contract']): str(row['group']) for row in key_rows}
    g_random = sorted((k for k, g in group.items() if g == 'random'))
    published_random = sorted((k for k in published_keys.values() if band_of[k] == sa.UNFLAGGED_BAND))
    round_labels = sa.sheet_labels(sheets['P1'], sheets['P2'], sheets['T'])
    labels = sa.labels_by_contract(published[reading], published_keys, round_labels[reading], sheet_keys)
    cells = {k: cell_of[k] for k, b in band_of.items() if b == sa.UNFLAGGED_BAND}
    final = sa.b3(cells, list(h), published_random + g_random, labels)
    only_published = sa.b3(cells, [], published_random, labels)
    return {'final': final, 'published': only_published}

def _rows(table: Mapping) -> list[dict]:
    return [{'outside': s['contracts_outside_h'], 'resolved': s['random_rows_used'], 'unresolved': s['unresolved_random_rows']} for s in table['strata']]

def analyse(tables: Mapping[str, Mapping], confidence: float=0.95) -> dict:
    out: dict[str, object] = {'confidence': confidence}
    for name in ('final', 'published'):
        rows = _rows(tables[name])
        if any((r['resolved'] == 0 for r in rows)):
            raise ValueError(f'{name}: a stratum without resolved random rows')
        if any((s['lures'] for s in tables[name]['strata'])):
            raise ValueError(f'{name}: a resolved random row is a lure; the analysis assumes none')
        zero = estimators.zero_event_upper_bound([(r['outside'], r['resolved']) for r in rows], confidence)
        unresolved_at = [i for i, r in enumerate(rows) for _ in range(r['unresolved'])]
        cases = []
        seen = set()
        for size in range(1, len(unresolved_at) + 1):
            for chosen in itertools.combinations(unresolved_at, size):
                counts = tuple((chosen.count(i) for i in range(len(rows))))
                if counts in seen:
                    continue
                seen.add(counts)
                strata = [(r['outside'], r['resolved'] + c, c) for r, c in zip(rows, counts)]
                cases.append({'unresolved_counted_as_lures': size, 'strata_with_counted_rows': sum((1 for c in counts if c)), **bracket(strata, confidence)})
        pairs = [(r['outside'], r['resolved']) for r in rows]
        out[name] = {'strata': len(rows), 'contracts_outside_h': sum((r['outside'] for r in rows)), 'resolved_random_rows': sum((r['resolved'] for r in rows)), 'unresolved_random_rows': len(unresolved_at), 'zero_event_bound': zero, 'fraction_limit': fraction_limit(pairs, confidence), 'lowest_sampling_fraction': min((n / m for m, n in pairs)), 'unresolved_as_lures': cases}
    published = out['published']
    sizes = [r['outside'] for r in _rows(tables['published'])]
    rows = proportional_allocation(sizes, published['resolved_random_rows'])
    proportional = list(zip(sizes, rows))
    published['proportional_allocation'] = {'rows': sum(rows), 'zero_event_bound': estimators.zero_event_upper_bound(proportional, confidence), 'fraction_limit': fraction_limit(proportional, confidence)}
    return out
