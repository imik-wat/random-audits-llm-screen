"""Post hoc analysis P17 (``docs/DEVIATIONS.md``): the bound when the human rating misses positives."""
from __future__ import annotations
import math
from typing import Sequence
import numpy as np
from . import estimators
from . import exact_bound as eb
Stratum = tuple[int, int, int]
LEVELS = (1.0, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2)
NOTE = 'Post hoc analysis P17 (docs/DEVIATIONS.md), not a registered analysis. The probability of recognising a positive is assumed, not estimated.'

def _check(strata: Sequence[Stratum], q: float, confidence: float) -> None:
    eb._check(strata, confidence)
    if not 0.0 < q <= 1.0:
        raise ValueError('q must lie in (0, 1]')

def recorded_pmf(size: int, positives: int, sampled: int, q: float, top: int) -> np.ndarray:
    most = min(positives, sampled)
    in_sample = eb.hypergeometric_pmf(size, positives, sampled, most)
    if q == 1.0:
        out = np.zeros(top + 1)
        out[:min(top, most) + 1] = in_sample[:top + 1]
        return out
    out = np.zeros(top + 1)
    for i in range(min(top, most) + 1):
        out[i] = sum((in_sample[j] * math.comb(j, i) * q ** i * (1.0 - q) ** (j - i) for j in range(i, most + 1)))
    return out

def largest_count(stratum: Stratum, q: float) -> int:
    size, sampled, seen = stratum
    return size if q < 1.0 else size - sampled + seen

def zero_event_bound(strata: Sequence[Stratum], q: float, confidence: float=0.95) -> int:
    _check(strata, q, confidence)
    if any((x for _, _, x in strata)):
        raise ValueError('a positive was recorded; use bound()')
    budget = -math.log(1.0 - confidence + eb.ALPHA_MARGIN)
    best = np.zeros(1)
    for stratum in strata:
        size, sampled, _ = stratum
        costs = []
        for k in range(largest_count(stratum, q) + 1):
            chance = recorded_pmf(size, k, sampled, q, 0)[0]
            if chance <= 0.0 or -math.log(chance) >= budget:
                break
            costs.append(-math.log(chance))
        merged = np.full(best.size + len(costs) - 1, math.inf)
        for k, cost in enumerate(costs):
            merged[k:k + best.size] = np.minimum(merged[k:k + best.size], best + cost)
        best = merged
    return int(np.flatnonzero(best < budget)[-1])

def _cdf_at(pmfs: Sequence[np.ndarray], t: int) -> float:
    dist = np.zeros(t + 1)
    dist[0] = 1.0
    for pmf in pmfs:
        dist = np.convolve(dist, pmf)[:t + 1]
    return float(dist.sum())

def search(strata: Sequence[Stratum], q: float, confidence: float=0.95) -> dict:
    _check(strata, q, confidence)
    alpha = 1.0 - confidence + eb.ALPHA_MARGIN
    t = sum((x for _, _, x in strata))
    split = [x for _, _, x in strata]
    pmfs = [recorded_pmf(m, k, n, q, t) for (m, n, _), k in zip(strata, split)]
    if _cdf_at(pmfs, t) <= alpha:
        raise ValueError('the recorded positives alone are not admissible')
    while True:
        best = None
        for h, stratum in enumerate(strata):
            if split[h] >= largest_count(stratum, q):
                continue
            trial = recorded_pmf(stratum[0], split[h] + 1, stratum[1], q, t)
            chance = _cdf_at([*pmfs[:h], trial, *pmfs[h + 1:]], t)
            if chance > alpha and (best is None or chance > best[0]):
                best = (chance, h, trial)
        if best is None:
            return {'total': sum(split), 'split': split}
        _, h, trial = best
        split[h] += 1
        pmfs[h] = trial

def _suffix_chances(after: Sequence[Stratum], q: float, t: int, width: int) -> np.ndarray:
    w = np.zeros((t + 1, width))
    if not after:
        w[:, 0] = 1.0
        return w
    grid = np.asarray(estimators._EXPONENT_GRID)
    fraction = np.array([n / m for m, n, _ in after])
    seen = np.array([x for _, _, x in after], dtype=float)
    room = np.array([largest_count(s, q) - s[2] for s in after], dtype=int)
    best = np.full((t + 1, width), np.inf)
    for value in grid:
        cost = -np.log(1.0 - fraction * q + fraction * q * math.exp(-value))
        order = np.argsort(cost)
        filled = np.full(width, np.inf)
        steps = np.cumsum(np.repeat(cost[order], room[order])[:width - 1])
        filled[0] = 0.0
        filled[1:steps.size + 1] = steps
        for u in range(t + 1):
            best[u] = np.minimum(best[u], value * u - filled - float(cost @ seen))
    return np.exp(np.minimum(0.0, best))

def bound(strata: Sequence[Stratum], q: float, confidence: float=0.95, prune: bool=True) -> dict:
    _check(strata, q, confidence)
    alpha = 1.0 - confidence
    t = sum((x for _, _, x in strata))
    found = search(strata, q, confidence)
    order = sorted(range(len(strata)), key=lambda h: (-strata[h][1] / strata[h][0], h))
    totals = np.zeros(1, dtype=int)
    cdfs = np.ones((1, t + 1))
    splits = np.zeros((1, 0), dtype=int)
    largest_front, closest = (0, math.inf)
    for position, h in enumerate(order):
        size, sampled, seen = strata[h]
        rows, ks = ([], [])
        for k in range(seen, largest_count(strata[h], q) + 1):
            pmf = recorded_pmf(size, k, sampled, q, t)
            if pmf.sum() <= alpha + eb.ALPHA_MARGIN:
                break
            rows.append(pmf)
            ks.append(k)
        pmfs, counts = (np.vstack(rows), np.array(ks))
        new = np.zeros((len(ks), cdfs.shape[0], t + 1))
        for i in range(t + 1):
            new[:, :, i:] += pmfs[:, i, None, None] * cdfs[None, :, :t + 1 - i]
        chance = new[:, :, t]
        closest = min(closest, float(np.min(np.abs(chance - alpha))))
        a, s = np.nonzero(chance > alpha + eb.ALPHA_MARGIN)
        totals = totals[s] + counts[a]
        cdfs, splits = (new[a, s], np.hstack([splits[s], counts[a][:, None]]))
        if prune:
            after = [strata[g] for g in order[position + 1:]]
            needed = np.maximum(found['total'] + 1 - totals - sum((x for _, _, x in after)), 0)
            w = _suffix_chances(after, q, t, int(needed.max(initial=0)) + 1)
            reach = np.sum(np.diff(cdfs, prepend=0.0, axis=1) * w[(t - np.arange(t + 1))[None, :], needed[:, None]], axis=1)
            useful = reach > alpha + eb.ALPHA_MARGIN
            totals, cdfs, splits = (totals[useful], cdfs[useful], splits[useful])
        if not totals.size:
            break
        keep = eb._front(totals, cdfs)
        totals, cdfs, splits = (totals[keep], cdfs[keep], splits[keep])
        largest_front = max(largest_front, totals.size)
    if not totals.size:
        return {'bound': found['total'], 'split': list(found['split']), 'largest_front': largest_front, 'closest_to_alpha': closest}
    best = int(np.lexsort((cdfs[:, t], totals))[-1])
    split = [0] * len(strata)
    for position, h in enumerate(order):
        split[h] = int(splits[best][position])
    return {'bound': int(totals[best]), 'split': split, 'largest_front': largest_front, 'closest_to_alpha': closest}

def conservative(strata: Sequence[Stratum], q: float, confidence: float=0.95) -> int:
    _check(strata, q, confidence)
    t = sum((x for _, _, x in strata))
    capacity = sum((largest_count(s, q) for s in strata)) - t
    chances = _suffix_chances(strata, q, t, capacity + 1)[t]
    return t + int(np.flatnonzero(chances > 1.0 - confidence)[-1])

def describe(strata: Sequence[Stratum], rated_in_h: int, lures_in_h: int, confidence: float=0.95, levels: Sequence[float]=LEVELS) -> list[dict]:
    if any((x for _, _, x in strata)):
        raise ValueError('a positive was recorded outside H')
    out = []
    for q in levels:
        whole = [*strata, (rated_in_h, rated_in_h, lures_in_h)]
        low, high = (search(whole, q, confidence)['total'], conservative(whole, q, confidence))
        if low > high:
            raise ValueError('an admissible split exceeds the conservative total')
        out.append({'q': q, 'outside_h': zero_event_bound(strata, q, confidence), 'with_h_at_least': low, 'with_h_at_most': high})
    return out
