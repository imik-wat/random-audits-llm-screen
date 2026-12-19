"""A stratified union-intersection bound beside the bound of record (post hoc analysis P16)."""
from __future__ import annotations
import contextlib
import heapq
import math
import statistics
from functools import lru_cache
from typing import Sequence
import numpy as np
from scipy import stats
from . import screen_design as sd
from . import simulation as sim
K_VALUES = (0, 1, 2, 5, 10, 20, 50, 100, 200)
STRATEGIES = (sd.RANDOM, 'screen 0.9')
REPLICATES = 500
CONFIDENCE = sd.CONFIDENCE
STEP_TOLERANCE = 1e-09
NAMES = ('conservative', 'search', 'fisher', 'bonferroni')
NOTE = "Post hoc P16 (docs/DEVIATIONS.md): a union-intersection bound with Fisher's combination in the first replicates of P14, and the bounds at 200 positives. Uses no label and no model answer. Not a registered analysis."

@lru_cache(maxsize=None)
def steps(units: int, draws: int, seen: int) -> tuple[float, ...]:
    if not 1 <= draws <= units or not 0 <= seen <= draws:
        raise ValueError(f'impossible stratum: {units}, {draws}, {seen}')
    positives = np.arange(seen, units - draws + seen + 1)
    cost = -stats.hypergeom.logcdf(seen, units, positives, draws)
    rises = np.diff(cost)
    if rises.size and (rises.min() < -STEP_TOLERANCE or np.diff(rises).min(initial=0.0) < -STEP_TOLERANCE):
        raise ValueError(f'the cost of a positive falls in stratum {units}, {draws}, {seen}')
    return tuple((float(r) for r in rises))

def fisher_bound(strata: Sequence[tuple[int, int, int]], confidence: float=CONFIDENCE) -> int:
    if not strata:
        return 0
    if not 0 < confidence < 1:
        raise ValueError('confidence must lie strictly between 0 and 1')
    room = float(stats.chi2.ppf(confidence, 2 * len(strata))) / 2
    lists = [steps(m, n, x) for m, n, x in strata]
    total, spent = (sum((x for _, _, x in strata)), 0.0)
    heap = [(rises[0], h, 0) for h, rises in enumerate(lists) if rises]
    heapq.heapify(heap)
    while heap:
        rise, h, i = heapq.heappop(heap)
        spent += max(rise, 0.0)
        if spent >= room:
            break
        total += 1
        if i + 1 < len(lists[h]):
            heapq.heappush(heap, (lists[h][i + 1], h, i + 1))
    return total

@contextlib.contextmanager
def recording_strata():
    calls: list[tuple] = []
    original = sd.bounds

    def recorded(strata, in_h, unsampled, confidence=CONFIDENCE):
        calls.append((tuple(strata), in_h, unsampled))
        return original(strata, in_h, unsampled, confidence)
    sd.bounds = recorded
    try:
        yield calls
    finally:
        sd.bounds = original

def part(band: sim.Band, lures: int, placement: str, indices: Sequence[int]) -> list[dict]:
    numbered, false_rate = (sim.layout(band), sim.false_flag_rate(band))
    out = []
    for index in indices:
        with recording_strata() as calls:
            result = sd.replicate(band, numbered, lures, placement, index, false_rate, strategies=STRATEGIES)
        if len(calls) != len(STRATEGIES):
            raise ValueError('a replicate did not ask for the bounds once per strategy')
        record = {}
        for strategy, (strata, in_h, unsampled) in zip(STRATEGIES, calls):
            run = result[strategy]
            record[strategy] = {name: run[name] for name in ('conservative', 'search', 'bonferroni', 't')}
            record[strategy]['fisher'] = in_h + unsampled + fisher_bound(strata)
        out.append(record)
    return out

def summarise(records: Sequence[dict], lures: int, placement: str) -> list[dict]:
    if not records:
        raise ValueError('no replicates')
    out = []
    for strategy in STRATEGIES:
        runs = [r[strategy] for r in records]
        cell = {'strategy': strategy, 'lures': lures, 'placement': placement, 'replicates': len(runs), 't_mean': statistics.fmean((r['t'] for r in runs)), 'fisher_below_conservative': sum((r['fisher'] < r['conservative'] for r in runs)), 'fisher_below_search': sum((r['fisher'] < r['search'] for r in runs))}
        for name in NAMES:
            share = sum((r[name] >= lures for r in runs)) / len(runs)
            cell[name] = {'coverage': share, 'coverage_se': math.sqrt(share * (1 - share) / len(runs)), 'mean': statistics.fmean((r[name] for r in runs))}
        out.append(cell)
    return out

def settings(replicates: int) -> dict:
    return {'replicates': replicates, 'seed': sd.SEED, 'budget': sd.BUDGET, 'confidence': CONFIDENCE, 'k_values': list(K_VALUES), 'placements': list(sd.PLACEMENTS), 'strategies': list(STRATEGIES)}
