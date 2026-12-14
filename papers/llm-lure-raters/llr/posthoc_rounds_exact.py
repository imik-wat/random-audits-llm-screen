"""Post hoc analysis P7 (``docs/DEVIATIONS.md``): the exact bound in the simulation of P5, and a"""
from __future__ import annotations
import contextlib
import math
import random
import statistics
from fractions import Fraction
from typing import Iterator, Mapping, Sequence
from . import exact_bound, posthoc_exact
from . import simulation as sim

@contextlib.contextmanager
def recording_b3() -> Iterator[list]:
    calls: list = []
    original = sim.b3

    def wrapper(*args, **kwargs):
        table = original(*args, **kwargs)
        calls.append(table)
        return table
    sim.b3 = wrapper
    try:
        yield calls
    finally:
        sim.b3 = original

def _quantile(values: Sequence[float], q: float) -> float:
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]
P7_REPLICATES = 200
EXACT_UP_TO = 3

def run_cell_exact(band: sim.Band, cell: sim.Cell, index: int, replicates: int=P7_REPLICATES, seed: int=sim.SEED, budget: int=sim.BUDGET, confidence: float=sim.CONFIDENCE, exact_up_to: int=EXACT_UP_TO) -> dict:
    generator = random.Random(seed * 1000 + index)
    false_rate = sim.false_flag_rate(band)
    numbered = sim.layout(band)
    runs = []
    for _ in range(replicates):
        with recording_b3() as calls:
            result = sim.replicate(band, cell, generator, false_rate, budget, confidence, numbered)
        if len(calls) != 1 or calls[0]['upper_bound'] != result['bound']:
            raise ValueError('the recorded table does not belong to the replicate')
        table = calls[0]
        triples, h_part, unbounded = exact_bound.b3_parts(table)
        seen = sum((x for _, _, x in triples))
        run = {'bound': result['bound'], 'found': result['found'], 'seen': seen, 'search': None, 'exact': None, 'seconds': None, 'front': None, 'rounding': False}
        if seen:
            search = posthoc_exact.search_lower_limit(triples, confidence)
            run['search'] = h_part + search['total'] + unbounded
        if 1 <= seen <= exact_up_to:
            detail = exact_bound.exact_upper_bound(triples, confidence, cap=table['outside_h']['bound_over_sampled_strata'], lower_limit=search)
            run.update(exact=h_part + detail['bound'] + unbounded, seconds=detail['seconds'], front=detail['largest_front'], rounding=bool(detail['rounding_could_matter']))
        runs.append(run)
    exact_runs = [r for r in runs if r['exact'] is not None]
    beyond = [r for r in runs if r['seen'] > exact_up_to]
    times = [r['seconds'] for r in exact_runs]
    share = sum((1 for r in runs if r['bound'] >= cell.lures)) / replicates
    return {'strategy': cell.strategy, 'sensitivity': cell.sensitivity, 'lures': cell.lures, 'placement': cell.placement, 'replicates': replicates, 'bound': {'coverage': share, 'monte_carlo_se': math.sqrt(share * (1 - share) / replicates), 'mean': statistics.fmean((r['bound'] for r in runs))}, 'found_mean': statistics.fmean((r['found'] for r in runs)), 'replicates_without_lures_seen': sum((1 for r in runs if not r['seen'])), 'replicates_with_exact': len(exact_runs), 'replicates_beyond_exact': len(beyond), 'excess_over_exact': {'mean': statistics.fmean((r['bound'] - r['exact'] for r in exact_runs)), 'max': max((r['bound'] - r['exact'] for r in exact_runs))} if exact_runs else None, 'search_reached_exact': sum((1 for r in exact_runs if r['search'] == r['exact'])), 'excess_over_search_beyond': {'mean': statistics.fmean((r['bound'] - r['search'] for r in beyond)), 'max': max((r['bound'] - r['search'] for r in beyond))} if beyond else None, 'seconds': {'median': statistics.median(times), 'p99': _quantile(times, 0.99), 'max': max(times), 'total': sum(times)} if times else None, 'largest_front': max((r['front'] for r in exact_runs), default=0), 'rounding_could_matter': sum((1 for r in exact_runs if r['rounding']))}

def stratified_upper_tail(strata: Sequence[tuple[int, int, int, int]]) -> dict:
    dist = [Fraction(1)]
    observed = 0
    expected = Fraction(0)
    for rows, kind, first, seen in strata:
        if not (0 <= kind <= rows and 0 <= first <= rows and (0 <= seen <= min(kind, first)) and (first - seen <= rows - kind)):
            raise ValueError('each stratum needs consistent counts')
        total = math.comb(rows, first)
        pmf = [Fraction(math.comb(kind, i) * math.comb(rows - kind, first - i), total) for i in range(min(kind, first) + 1)]
        new = [Fraction(0)] * (len(dist) + len(pmf) - 1)
        for a, pa in enumerate(dist):
            for b, pb in enumerate(pmf):
                new[a + b] += pa * pb
        dist = new
        observed += seen
        expected += Fraction(kind * first, rows) if rows else Fraction(0)
    return {'observed': observed, 'expected': float(expected), 'p_upper': float(sum(dist[observed:]))}

def round_strata(cell_of: Mapping[str, tuple], first: Sequence[str], second: Sequence[str], labels: Mapping[str, 'bool | None'], kind: str) -> list[tuple[int, int, int, int]]:
    if kind not in ('lure', 'unresolved'):
        raise ValueError("kind must be 'lure' or 'unresolved'")
    if set(first) & set(second):
        raise ValueError('a contract is in both rounds')
    out = []
    for cell in sorted({cell_of[c] for c in (*first, *second)}):
        rows = [c for c in (*first, *second) if cell_of[c] == cell]
        if kind == 'lure':
            rows = [c for c in rows if labels[c] is not None]
            is_kind = {c: labels[c] is True for c in rows}
        else:
            is_kind = {c: labels[c] is None for c in rows}
        first_rows = [c for c in rows if c in set(first)]
        out.append((len(rows), sum(is_kind.values()), len(first_rows), sum((is_kind[c] for c in first_rows))))
    return out
