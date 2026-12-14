"""Simulation of a model screen with a random human audit on the frame's unflagged band (P5)."""
from __future__ import annotations
import math
import random
import statistics
from dataclasses import dataclass
from typing import Sequence
from . import estimators
from .second_analysis import b3
K_VALUES = (0, 1, 2, 5, 10, 20, 50)
PLACEMENTS = ('uniform', 'low fraction')
SENSITIVITIES = (0.0, 0.5, 0.9)
STRATEGIES = ('random', 'screen')
BUDGET = 114
EXPECTED_FALSE_FLAGS = 12
REPLICATES = 2000
SEED = 20270122
CONFIDENCE = 0.95
Z = statistics.NormalDist().inv_cdf(CONFIDENCE)

@dataclass(frozen=True)
class Band:
    sizes: tuple[int, ...]
    published: tuple[int, ...]

    def __post_init__(self) -> None:
        if not self.sizes or len(self.sizes) != len(self.published):
            raise ValueError('one published count per stratum is needed')
        for size, rows in zip(self.sizes, self.published):
            if size <= 0 or not 1 <= rows <= size:
                raise ValueError('each stratum needs 1 <= published rows <= contracts')

    @property
    def contracts(self) -> int:
        return sum(self.sizes)

    def low_fraction_strata(self) -> list[int]:
        fractions = [rows / size for size, rows in zip(self.sizes, self.published)]
        median = statistics.median(fractions)
        return [h for h, value in enumerate(fractions) if value <= median]

@dataclass(frozen=True)
class Cell:
    strategy: str
    sensitivity: 'float | None'
    lures: int
    placement: str

def cells() -> list[Cell]:
    out = [Cell('random', None, k, p) for p in PLACEMENTS for k in K_VALUES]
    out += [Cell('screen', s, k, p) for p in PLACEMENTS for s in SENSITIVITIES for k in K_VALUES]
    return out

def false_flag_rate(band: Band, expected: int=EXPECTED_FALSE_FLAGS) -> float:
    outside = band.contracts - sum(band.published)
    if not 0 <= expected <= outside:
        raise ValueError('expected false flags must lie between 0 and the contracts outside')
    return expected / outside

def normal_bound(outside_sizes: Sequence[int], sampled: Sequence[Sequence[bool]], in_h: int, z: float=Z) -> float:
    estimate, variance, unbounded = (0.0, 0.0, 0)
    for size, labels in zip(outside_sizes, sampled):
        if size == 0:
            continue
        drawn = len(labels)
        if drawn == 0:
            unbounded += size
            continue
        if drawn > size:
            raise ValueError('more random rows than contracts in a stratum')
        share = sum(labels) / drawn
        estimate += size * share
        if drawn > 1:
            spread = drawn / (drawn - 1) * share * (1.0 - share)
            variance += size * size * (1.0 - drawn / size) * spread / drawn
    return in_h + unbounded + estimate + z * math.sqrt(variance)

@dataclass(frozen=True)
class Layout:
    members: tuple[tuple[int, ...], ...]
    stratum_of: tuple[int, ...]
    cells_of: dict

def layout(band: Band) -> Layout:
    members, start = ([], 0)
    for size in band.sizes:
        members.append(tuple(range(start, start + size)))
        start += size
    stratum_of = tuple((h for h, size in enumerate(band.sizes) for _ in range(size)))
    cells_of = {str(u): ('band', str(stratum_of[u])) for u in range(band.contracts)}
    return Layout(tuple(members), stratum_of, cells_of)

def replicate(band: Band, cell: Cell, generator: random.Random, false_rate: float, budget: int=BUDGET, confidence: float=CONFIDENCE, numbered: 'Layout | None'=None) -> dict:
    numbered = numbered or layout(band)
    members, stratum_of = (numbered.members, numbered.stratum_of)
    eligible = list(range(band.contracts)) if cell.placement == 'uniform' else [u for h in band.low_fraction_strata() for u in members[h]]
    if cell.lures > len(eligible):
        raise ValueError('more lures than contracts where they may be placed')
    lures = set(generator.sample(eligible, cell.lures))
    published = [generator.sample(members[h], band.published[h]) for h in range(len(band.sizes))]
    published_set = {u for rows in published for u in rows}
    if budget > band.contracts - len(published_set):
        raise ValueError('budget larger than the contracts outside the published rows')
    h_set: set[int] = set()
    if cell.strategy == 'screen':
        for unit in range(band.contracts):
            if unit in published_set:
                continue
            chance = cell.sensitivity if unit in lures else false_rate
            if generator.random() < chance:
                h_set.add(unit)
    elif cell.strategy != 'random':
        raise ValueError(f'unknown strategy {cell.strategy}')
    remaining = max(0, budget - len(h_set))
    h_by_stratum = [0] * len(band.sizes)
    for unit in h_set:
        h_by_stratum[stratum_of[unit]] += 1
    outside_sizes = [size - h_by_stratum[h] for h, size in enumerate(band.sizes)]
    added = estimators.equalising_allocation(list(zip(outside_sizes, band.published)), remaining) if remaining else [0] * len(band.sizes)
    new_rows: list[int] = []
    for h, count in enumerate(added):
        if count:
            pool = [u for u in members[h] if u not in published_set and u not in h_set]
            if count > len(pool):
                raise ValueError('more new random rows than contracts left in a stratum')
            new_rows.extend(generator.sample(pool, count))
    cells_of = numbered.cells_of
    random_rows = [u for rows in published for u in rows] + new_rows
    labels = {str(u): u in lures for u in set(random_rows) | h_set}
    found = b3(cells_of, [str(u) for u in sorted(h_set)], [str(u) for u in random_rows], labels, confidence)
    sampled = [[] for _ in band.sizes]
    for unit in random_rows:
        sampled[stratum_of[unit]].append(unit in lures)
    lures_in_h = sum((1 for u in h_set if u in lures))
    return {'bound': found['upper_bound'], 'normal_bound': normal_bound(outside_sizes, sampled, lures_in_h), 'found': lures_in_h + sum((1 for u in new_rows if u in lures)), 'h_size': len(h_set), 'h_over_budget': len(h_set) > budget}

def run_cell(band: Band, cell: Cell, index: int, replicates: int=REPLICATES, seed: int=SEED, budget: int=BUDGET, confidence: float=CONFIDENCE) -> dict:
    generator = random.Random(seed * 1000 + index)
    false_rate = false_flag_rate(band)
    numbered = layout(band)
    runs = [replicate(band, cell, generator, false_rate, budget, confidence, numbered) for _ in range(replicates)]

    def coverage(name: str) -> dict:
        share = sum((1 for r in runs if r[name] >= cell.lures)) / replicates
        return {'coverage': share, 'monte_carlo_se': math.sqrt(share * (1.0 - share) / replicates)}
    return {'strategy': cell.strategy, 'sensitivity': cell.sensitivity, 'lures': cell.lures, 'placement': cell.placement, 'replicates': replicates, 'bound': {**coverage('bound'), 'mean': statistics.fmean((r['bound'] for r in runs)), 'mean_excess': statistics.fmean((r['bound'] - cell.lures for r in runs))}, 'normal_bound': {**coverage('normal_bound'), 'mean': statistics.fmean((r['normal_bound'] for r in runs))}, 'found_mean': statistics.fmean((r['found'] for r in runs)), 'h_size_mean': statistics.fmean((r['h_size'] for r in runs)), 'h_over_budget': sum((1 for r in runs if r['h_over_budget']))}

def simulate(band: Band, replicates: int=REPLICATES, seed: int=SEED, progress=lambda what: None) -> dict:
    results = []
    for index, cell in enumerate(cells()):
        progress(f'{index + 1}/{len(cells())} {cell}')
        results.append(run_cell(band, cell, index, replicates, seed))
    return {'settings': {'replicates': replicates, 'seed': seed, 'budget': BUDGET, 'expected_false_flags': EXPECTED_FALSE_FLAGS, 'false_flag_rate': false_flag_rate(band), 'confidence': CONFIDENCE, 'z': Z, 'k_values': list(K_VALUES), 'placements': list(PLACEMENTS), 'sensitivities': list(SENSITIVITIES)}, 'band': {'strata': len(band.sizes), 'contracts': band.contracts, 'published_rows': sum(band.published), 'low_fraction_strata': len(band.low_fraction_strata()), 'low_fraction_contracts': sum((band.sizes[h] for h in band.low_fraction_strata()))}, 'cells': results}
