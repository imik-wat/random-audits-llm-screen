"""Simulation of the design itself on the frame's unflagged band (post hoc analysis P14)."""
from __future__ import annotations
import math
import random
import statistics
from typing import Mapping, Sequence
from . import comparators, estimators, posthoc_exact
from . import simulation as sim
K_VALUES = (0, 1, 2, 5, 10, 20, 50, 100)
PLACEMENTS = sim.PLACEMENTS
SENSITIVITIES = sim.SENSITIVITIES
RANDOM = 'random'
STRATEGIES = (RANDOM,) + tuple((f'screen {s:g}' for s in SENSITIVITIES))
BUDGET = sim.BUDGET
REPLICATES = 2000
SEED = 20271214
CONFIDENCE = sim.CONFIDENCE
BOUNDS = ('conservative', 'search', 'normal', 'bonferroni')
NOTE = "Post hoc simulation P14 (docs/DEVIATIONS.md) of the design on the strata of the frame's unflagged band, with a screen that reads every unit. Uses no label and no model answer. Not a registered analysis."

def sensitivity_of(strategy: str) -> 'float | None':
    if strategy not in STRATEGIES:
        raise ValueError(f'unknown strategy {strategy!r}')
    return None if strategy == RANDOM else float(strategy.split()[1])

def bounds(strata: Sequence[tuple[int, int, int]], in_h: int, unsampled: int, confidence: float=CONFIDENCE) -> dict[str, int]:
    extra = in_h + unsampled
    if not strata:
        return {'conservative': extra, 'search': extra, 'bonferroni': extra}
    conservative = estimators.upper_bound(strata, confidence)
    search = posthoc_exact.search_lower_limit(strata, confidence)['total']
    if search > conservative:
        raise ValueError('an admissible split exceeds the conservative bound')
    level = comparators._level(confidence, len(strata))
    bonferroni = sum((comparators.stratum_bound(m, n, x, level) for m, n, x in strata))
    return {'conservative': extra + conservative, 'search': extra + search, 'bonferroni': extra + bonferroni}

def replicate(band: sim.Band, numbered: sim.Layout, lures: int, placement: str, index: int, false_rate: float, budget: int=BUDGET, seed: int=SEED, strategies: Sequence[str]=STRATEGIES) -> dict[str, dict]:
    if placement not in PLACEMENTS:
        raise ValueError(f'unknown placement {placement!r}')
    members, stratum_of = (numbered.members, numbered.stratum_of)
    eligible = range(band.contracts) if placement == 'uniform' else [u for h in band.low_fraction_strata() for u in members[h]]
    if lures > len(eligible):
        raise ValueError('more positives than units where they may be placed')
    if budget > band.contracts - sum(band.published):
        raise ValueError('budget larger than the units outside the published rows')
    name = f'{seed}|{placement}|{lures}|{index}'
    generator = random.Random(name)
    positive = set(generator.sample(eligible, lures))
    published = [generator.sample(members[h], rows) for h, rows in enumerate(band.published)]
    published_set = {u for rows in published for u in rows}
    uniform = [generator.random() for _ in range(band.contracts)]
    out = {}
    for strategy in strategies:
        s = sensitivity_of(strategy)
        flagged = set() if s is None else {u for u, value in enumerate(uniform) if value < (s if u in positive else false_rate)}
        cost = len(flagged - published_set)
        outside = [sum((1 for u in units if u not in flagged)) for units in members]
        kept = [[u for u in rows if u not in flagged] for rows in published]
        left = [h for h, units in enumerate(outside) if units]
        rest = min(max(0, budget - cost), sum((outside[h] - len(kept[h]) for h in left)))
        added = [0] * len(outside)
        if rest:
            allocation = estimators.equalising_allocation([(outside[h], len(kept[h])) for h in left], rest)
            for h, rows in zip(left, allocation):
                added[h] = rows
        draw = random.Random(f'{name}|{strategy}')
        strata, labels, unsampled, sizes = ([], [], 0, [])
        for h, units in enumerate(members):
            if not outside[h]:
                continue
            rows = list(kept[h])
            if added[h]:
                rows += draw.sample([u for u in units if u not in published_set and u not in flagged], added[h])
            if not rows:
                unsampled += outside[h]
                continue
            seen = [u in positive for u in rows]
            strata.append((outside[h], len(rows), sum(seen)))
            sizes.append(outside[h])
            labels.append(seen)
        in_h = len(flagged & positive)
        t = sum((x for _, _, x in strata))
        record = bounds(strata, in_h, unsampled)
        record['normal'] = sim.normal_bound(sizes, labels, in_h) + unsampled
        record.update(t=t, found=in_h + t, h=len(flagged), cost=cost, open=record['conservative'] - in_h - t, over=cost > budget)
        out[strategy] = record
    return out

def _mean(values: Sequence[float]) -> dict[str, float]:
    spread = statistics.stdev(values) / math.sqrt(len(values)) if len(values) > 1 else 0.0
    return {'mean': statistics.fmean(values), 'se': spread}

def summarise(records: Sequence[Mapping[str, Mapping]], lures: int, placement: str) -> list[dict]:
    count = len(records)
    if not count:
        raise ValueError('no replicates')
    out = []
    for strategy in records[0]:
        runs = [r[strategy] for r in records]
        base = [r[RANDOM] for r in records]
        cell = {'strategy': strategy, 'sensitivity': sensitivity_of(strategy), 'lures': lures, 'placement': placement, 'replicates': count, 'open': _mean([r['open'] for r in runs]), 't': _mean([r['t'] for r in runs]), 'found': _mean([r['found'] for r in runs]), 'h_size_mean': statistics.fmean((r['h'] for r in runs)), 'no_positive_in_random_rows': sum((1 for r in runs if r['t'] == 0)), 'h_over_budget': sum((1 for r in runs if r['over'])), 'distance': {'max': max((r['conservative'] - r['search'] for r in runs)), 'mean': statistics.fmean((r['conservative'] - r['search'] for r in runs))}}
        for name in BOUNDS:
            share = sum((1 for r in runs if r[name] >= lures)) / count
            cell[name] = {'coverage': share, 'coverage_se': math.sqrt(share * (1 - share) / count), **_mean([r[name] for r in runs]), 'change_from_random': _mean([r[name] - b[name] for r, b in zip(runs, base)])}
        cell['open']['change_from_random'] = _mean([r['open'] - b['open'] for r, b in zip(runs, base)])
        out.append(cell)
    return out

def part(band: sim.Band, lures: int, placement: str, indices: Sequence[int]) -> list[dict]:
    numbered = sim.layout(band)
    false_rate = sim.false_flag_rate(band)
    return [replicate(band, numbered, lures, placement, i, false_rate) for i in indices]

def settings(replicates: int) -> dict:
    return {'replicates': replicates, 'seed': SEED, 'budget': BUDGET, 'confidence': CONFIDENCE, 'expected_false_flags': sim.EXPECTED_FALSE_FLAGS, 'k_values': list(K_VALUES), 'placements': list(PLACEMENTS), 'sensitivities': list(SENSITIVITIES), 'strategies': list(STRATEGIES)}
