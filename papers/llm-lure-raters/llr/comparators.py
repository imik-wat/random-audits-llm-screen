"""Post hoc analysis P8 (``docs/DEVIATIONS.md``): a finite-sample stratified comparator."""
from __future__ import annotations
import math
import random
import statistics
from fractions import Fraction
from functools import lru_cache
from typing import Mapping, Sequence
from . import exact_bound
from . import simulation as sim
from .posthoc_rounds_exact import recording_b3

def _level(confidence: float, strata: int) -> Fraction:
    if strata < 1 or not 0 < confidence < 1:
        raise ValueError('need at least one stratum and a confidence strictly between 0 and 1')
    return Fraction(str(round(1 - confidence, 12))) / strata

def _cdf_above(units: int, lures: int, draws: int, seen: int, level: Fraction) -> bool:
    total = math.comb(units, draws)
    upper = min(seen, lures, draws)
    count = sum((math.comb(lures, j) * math.comb(units - lures, draws - j) for j in range(upper + 1)))
    return count * level.denominator > level.numerator * total

@lru_cache(maxsize=None)
def stratum_bound(units: int, draws: int, seen: int, level: Fraction) -> int:
    if not 1 <= draws <= units or not 0 <= seen <= draws or (not 0 < level < 1):
        raise ValueError(f'impossible stratum or level: {units}, {draws}, {seen}, {level}')
    low, high = (seen, units - draws + seen)
    while low < high:
        middle = (low + high + 1) // 2
        if _cdf_above(units, middle, draws, seen, level):
            low = middle
        else:
            high = middle - 1
    return low

def bonferroni_bound(table: Mapping, confidence: float=sim.CONFIDENCE) -> int:
    triples, h_part, unbounded = exact_bound.b3_parts(table)
    if not triples:
        return h_part + unbounded
    level = _level(confidence, len(triples))
    return h_part + unbounded + sum((stratum_bound(m, n, x, level) for m, n, x in triples))

def run_cell(band: sim.Band, cell: sim.Cell, index: int, replicates: int=sim.REPLICATES, seed: int=sim.SEED, budget: int=sim.BUDGET, confidence: float=sim.CONFIDENCE) -> dict:
    generator = random.Random(seed * 1000 + index)
    false_rate = sim.false_flag_rate(band)
    numbered = sim.layout(band)
    record, comparator = ([], [])
    for _ in range(replicates):
        with recording_b3() as calls:
            result = sim.replicate(band, cell, generator, false_rate, budget, confidence, numbered)
        if len(calls) != 1 or calls[0]['upper_bound'] != result['bound']:
            raise ValueError('the recorded table does not belong to the replicate')
        record.append(result['bound'])
        comparator.append(bonferroni_bound(calls[0], confidence))

    def summary(values: Sequence[int]) -> dict:
        share = sum((1 for v in values if v >= cell.lures)) / replicates
        return {'coverage': share, 'monte_carlo_se': math.sqrt(share * (1 - share) / replicates), 'mean': statistics.fmean(values)}
    return {'strategy': cell.strategy, 'sensitivity': cell.sensitivity, 'lures': cell.lures, 'placement': cell.placement, 'replicates': replicates, 'bound': summary(record), 'bonferroni': summary(comparator), 'bonferroni_below_bound': sum((1 for a, b in zip(comparator, record) if a < b)), 'bonferroni_minus_bound_mean': statistics.fmean((a - b for a, b in zip(comparator, record)))}

def check_against_p5(cells: Sequence[Mapping], p5_cells: Sequence[Mapping]) -> None:
    if len(cells) != len(p5_cells):
        raise ValueError('a different number of cells than P5')
    for ours, theirs in zip(cells, p5_cells):
        keys = ('strategy', 'sensitivity', 'lures', 'placement', 'replicates')
        if any((ours[k] != theirs[k] for k in keys)):
            raise ValueError(f'cells in another order than P5: {[ours[k] for k in keys]}')
        if (ours['bound']['coverage'], ours['bound']['mean']) != (theirs['bound']['coverage'], theirs['bound']['mean']):
            raise ValueError(f'the bound of record differs from P5 in cell {[ours[k] for k in keys]}')
