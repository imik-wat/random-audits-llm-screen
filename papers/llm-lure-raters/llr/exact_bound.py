"""Post hoc analysis P7 (``docs/DEVIATIONS.md``): the exact stratified bound when random rows show"""
from __future__ import annotations
import math
import time
from typing import Mapping, Sequence
import numpy as np
from . import estimators, posthoc_exact
Stratum = tuple[int, int, int]
ROUNDING_WARNING = 1e-09
ALPHA_MARGIN = 1e-12

def _check(strata: Sequence[Stratum], confidence: float) -> None:
    if not strata:
        raise ValueError('no strata')
    if not 0.0 < confidence < 1.0:
        raise ValueError('confidence must lie strictly between 0 and 1')
    for size, sampled, positives in strata:
        if size <= 0 or not 1 <= sampled <= size or (not 0 <= positives <= sampled):
            raise ValueError('each stratum needs 1 <= n_h <= M_h and 0 <= x_h <= n_h')

def hypergeometric_pmf(size: int, positives: int, sampled: int, top: int) -> np.ndarray:
    total = math.comb(size, sampled)
    out = np.zeros(top + 1)
    for i in range(min(top, positives, sampled) + 1):
        if sampled - i <= size - positives:
            out[i] = math.comb(positives, i) * math.comb(size - positives, sampled - i) / total
    return out
CHUNK = 256

def _dominated_by(rows: np.ndarray, others: np.ndarray) -> np.ndarray:
    out = np.zeros(rows.shape[0], dtype=bool)
    if not others.shape[0]:
        return out
    for start in range(0, rows.shape[0], CHUNK):
        block = rows[start:start + CHUNK]
        out[start:start + CHUNK] = np.any(np.all(others[None, :, :] >= block[:, None, :], axis=2), axis=1)
    return out

def _pareto(rows: np.ndarray) -> np.ndarray:
    order = np.lexsort(rows.T[::-1])[::-1]
    ordered = rows[order]
    keep = np.ones(len(order), dtype=bool)
    for start in range(0, len(order), CHUNK):
        block = ordered[start:start + CHUNK]
        earlier = ordered[:start + len(block)]
        dominates = np.all(earlier[None, :, :] >= block[:, None, :], axis=2)
        dominates &= np.arange(earlier.shape[0])[None, :] < (start + np.arange(len(block)))[:, None]
        keep[start:start + len(block)] = ~np.any(dominates, axis=1)
    return order[keep]

def _front(totals: np.ndarray, cdfs: np.ndarray) -> np.ndarray:
    kept: list[np.ndarray] = []
    kept_rows = np.empty((0, cdfs.shape[1]))
    for total in np.unique(totals)[::-1]:
        group = np.flatnonzero(totals == total)
        group = group[~_dominated_by(cdfs[group], kept_rows)]
        if not group.size:
            continue
        group = group[_pareto(cdfs[group])]
        kept.append(group)
        kept_rows = np.vstack([kept_rows, cdfs[group]])
    return np.concatenate(kept) if kept else np.zeros(0, dtype=int)

def _suffix_bounds(strata: Sequence[Stratum], t: int, cap: int) -> list[tuple[int, np.ndarray]]:
    grid = np.asarray(estimators._EXPONENT_GRID)
    out = []
    for j in range(len(strata)):
        after = strata[j + 1:]
        minimum = sum((x for _, _, x in after))
        if not after:
            w = np.zeros((t + 1, cap + 1))
            w[:, 0] = 1.0
            out.append((0, w))
            continue
        sizes = np.array([m for m, _, _ in after], dtype=float)
        rows = np.array([n for _, n, _ in after], dtype=float)
        seen = np.array([x for _, _, x in after], dtype=float)
        room = np.array([m - n for m, n, _ in after], dtype=int)
        fraction = (rows / sizes)[None, :]
        cost = -np.log(1.0 - fraction + fraction * np.exp(-grid)[:, None])
        width = cap + 1
        log_g = np.empty((grid.size, width))
        for g in range(grid.size):
            order = np.argsort(cost[g])
            marginal = np.repeat(cost[g, order], room[order])[:width - 1]
            filled = np.full(width, np.inf)
            filled[0] = 0.0
            filled[1:marginal.size + 1] = np.cumsum(marginal)
            log_g[g] = float(cost[g] @ seen) + filled
        if not np.all(np.isfinite(cost)) or np.isnan(log_g).any():
            raise ValueError('a cost of the suffix bound is not finite')
        w = np.empty((t + 1, width))
        for u in range(t + 1):
            w[u] = np.exp(np.minimum(0.0, np.min(grid[:, None] * u - log_g, axis=0)))
        if np.isnan(w).any():
            raise ValueError('the suffix bound is not a number')
        out.append((minimum, w))
    return out

def exact_upper_bound(strata: Sequence[Stratum], confidence: float=0.95, cap: 'int | None'=None, prune: bool=True, lower_limit: 'dict | None'=None) -> dict:
    _check(strata, confidence)
    order = sorted(range(len(strata)), key=lambda h: (-strata[h][1] / strata[h][0], h))
    ordered = [strata[h] for h in order]
    found = None
    if prune:
        found = lower_limit or posthoc_exact.search_lower_limit(strata, confidence)
        found = {**found, 'split': [found['split'][h] for h in order]}
    result = _exact_in_order(ordered, confidence, cap, prune, found)
    split = [0] * len(strata)
    for position, h in enumerate(order):
        split[h] = result['split'][position]
    return {**result, 'split': split}

def _exact_in_order(strata: Sequence[Stratum], confidence: float=0.95, cap: 'int | None'=None, prune: bool=True, lower_limit: 'dict | None'=None) -> dict:
    _check(strata, confidence)
    started = time.perf_counter()
    alpha = 1.0 - confidence
    t = sum((x for _, _, x in strata))
    if cap is None:
        cap = estimators.upper_bound(strata, confidence)
    if cap < t:
        raise ValueError('the cap lies below the observed positives')
    remaining_minimum = [sum((x for _, _, x in strata[j + 1:])) for j in range(len(strata))]
    closest = math.inf
    if prune:
        found = lower_limit
        if found['total'] > cap:
            raise ValueError('an admissible split exceeds the cap')
        if found['total'] == cap:
            return {'bound': cap, 'split': list(found['split']), 'chance': found['chance'], 'closest_to_alpha': closest, 'rounding_could_matter': False, 'largest_front': 0, 'states': 0, 'seconds': time.perf_counter() - started, 'from_search': True}
        suffix = _suffix_bounds(strata, t, cap)
    totals = np.zeros(1, dtype=int)
    cdfs = np.ones((1, t + 1))
    splits = np.zeros((1, 0), dtype=int)
    largest_front = states = 0
    for j, (size, sampled, seen) in enumerate(strata):
        most = size - sampled + seen
        room = cap - remaining_minimum[j]
        ks = np.arange(seen, min(most, room) + 1)
        pmf = np.vstack([hypergeometric_pmf(size, int(k), sampled, t) for k in ks])
        new = np.zeros((len(ks), cdfs.shape[0], t + 1))
        for i in range(t + 1):
            new[:, :, i:] += pmf[:, i, None, None] * cdfs[None, :, :t + 1 - i]
        new_totals = totals[None, :] + ks[:, None]
        chance = new[:, :, t]
        fits = new_totals <= room
        if fits.any():
            closest = min(closest, float(np.min(np.abs(chance[fits] - alpha))))
        alive = fits & (chance > alpha + ALPHA_MARGIN)
        a_index, s_index = np.nonzero(alive)
        if not a_index.size:
            totals, cdfs, splits = (totals[:0], cdfs[:0], np.zeros((0, j + 1), dtype=int))
            break
        totals = new_totals[a_index, s_index]
        cdfs = new[a_index, s_index]
        splits = np.hstack([splits[s_index], ks[a_index][:, None]])
        if prune:
            minimum, w = suffix[j]
            extra = np.maximum(found['total'] + 1 - totals - minimum, 0)
            feasible = extra < w.shape[1]
            pmfs = np.diff(cdfs, prepend=0.0, axis=1)
            reach = np.zeros(totals.size)
            if feasible.any():
                picked = w[(t - np.arange(t + 1))[None, :], extra[feasible][:, None]]
                reach[feasible] = np.sum(pmfs[feasible] * picked, axis=1)
            if np.isnan(reach).any():
                raise ValueError('a reach bound is not a number')
            useful = reach > alpha + ALPHA_MARGIN
            totals, cdfs, splits = (totals[useful], cdfs[useful], splits[useful])
            if totals.size:
                keep = _front(totals, cdfs)
                totals, cdfs, splits = (totals[keep], cdfs[keep], splits[keep])
            if not totals.size:
                break
        largest_front = max(largest_front, totals.size)
        states += totals.size
    from_search = False
    if totals.size and splits.shape[1] == len(strata):
        chance_final = cdfs[:, t]
        best = int(np.lexsort((chance_final, totals))[-1])
        bound, chance, split = (int(totals[best]), float(chance_final[best]), [int(v) for v in splits[best]])
    elif prune:
        bound, chance, split = (found['total'], found['chance'], list(found['split']))
        from_search = True
    else:
        bound, chance, split = (t, None, [x for _, _, x in strata])
    return {'bound': bound, 'split': split, 'chance': chance, 'closest_to_alpha': closest, 'rounding_could_matter': closest < ROUNDING_WARNING, 'largest_front': largest_front, 'states': states, 'seconds': time.perf_counter() - started, 'from_search': from_search}

def b3_parts(table: Mapping) -> tuple[list[Stratum], int, int]:
    triples = [(s['contracts_outside_h'], s['random_rows_used'], s['lures']) for s in table['strata'] if s['contracts_outside_h'] and s['random_rows_used']]
    return (triples, table['h_part'], table['outside_h']['contracts_in_strata_without_random_rows'])

def b3_exact(table: Mapping, confidence: float=0.95) -> dict:
    triples, h_part, unbounded = b3_parts(table)
    seen = sum((x for _, _, x in triples))
    if not triples:
        outside, detail = (0, None)
    elif seen == 0:
        outside, detail = (table['outside_h']['bound_over_sampled_strata'], None)
    else:
        detail = exact_upper_bound(triples, confidence, cap=table['outside_h']['bound_over_sampled_strata'])
        outside = detail['bound']
    return {'upper_bound': h_part + outside + unbounded, 'outside_h_bound': outside + unbounded, 'conservative_upper_bound': table['upper_bound'], 'lures_seen': seen, 'detail': detail}
