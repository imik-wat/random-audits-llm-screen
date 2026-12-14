"""Post hoc analysis P12 (``docs/DEVIATIONS.md``): the running time of the exact bound."""
from __future__ import annotations
import math
import resource
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Callable, Mapping, Sequence
import numpy as np
from . import exact_bound as eb
CONFIDENCE = 0.95
FRAME_T = (1, 2, 3, 5, 10, 20)
SYNTHETIC_SIZE = 60
SYNTHETIC_SAMPLED = 3
STRATA_COUNTS = (1, 2, 3, 4, 6, 10, 20, 40)
SYNTHETIC_T = (1, 2, 3, 5, 10)
FRACTION_STRATA = 10
FRACTION_SAMPLED = (1, 3, 6, 12)
GRIDS = ('frame', 'strata', 'fraction')
PLACEMENTS = ('least sampled', 'most sampled', 'spread')
CONFIGURATIONS = {'all rules': ('dominance', 'suffix'), 'without dominance': ('suffix',), 'without suffix bound': ('dominance',), 'level rule only': (), 'enumeration': None}
RECORD = 'all rules'
SECOND_AND_THIRD_RULES = ('dominance', 'suffix')
NEVER_BINDING = 2.0
ENUMERATION_LIMIT = 1000000
LIMIT_OF_RECORD = 600.0
LIMIT_OTHER = 120.0
TOTAL_BUDGET = 4 * 3600.0
MEMORY_CAP_BYTES = 4 * 1024 ** 3
NOTE = 'Post hoc analysis P12 (docs/DEVIATIONS.md), not a registered analysis: the running time of the exact bound. Inputs are design shapes and made-up positives; no label or model answer is read. Times are wall-clock seconds on the machine of the run and are not reproducible to the digit.'
Stratum = tuple[int, int, int]

@dataclass(frozen=True)
class Case:
    grid: str
    shape: str
    placement: str
    t: int
    strata: tuple[Stratum, ...]

    @property
    def key(self) -> str:
        return f'{self.grid}|{self.shape}|{self.placement}|t={self.t}'

def _check_shapes(shapes: Sequence[tuple[int, int]]) -> None:
    if not shapes:
        raise ValueError('no strata')
    for size, sampled in shapes:
        if size <= 0 or not 1 <= sampled <= size:
            raise ValueError('each stratum needs 1 <= n_h <= M_h')

def place(shapes: Sequence[tuple[int, int]], t: int, placement: str) -> 'tuple[Stratum, ...] | None':
    _check_shapes(shapes)
    if t < 0:
        raise ValueError('t must not be negative')
    if placement not in PLACEMENTS:
        raise ValueError(f'unknown placement {placement!r}')
    open_strata = [h for h, (m, n) in enumerate(shapes) if n < m]
    if sum((shapes[h][1] for h in open_strata)) < t:
        return None
    seen = [0] * len(shapes)
    if placement == 'spread':
        left = t
        while left:
            for h in open_strata:
                if left and seen[h] < shapes[h][1]:
                    seen[h] += 1
                    left -= 1
    else:
        sign = 1 if placement == 'least sampled' else -1
        order = sorted(open_strata, key=lambda h: (sign * shapes[h][1] / shapes[h][0], h))
        left = t
        for h in order:
            take = min(left, shapes[h][1])
            seen[h] = take
            left -= take
            if not left:
                break
    return tuple(((m, n, x) for (m, n), x in zip(shapes, seen)))

def cases(frame_shapes: Sequence[tuple[int, int]]) -> list[Case]:
    _check_shapes(frame_shapes)
    out: list[Case] = []

    def add(grid: str, shape: str, shapes, placement: str, ts) -> None:
        for t in ts:
            strata = place(shapes, t, placement)
            if strata is not None:
                out.append(Case(grid, shape, placement, t, strata))
    for placement in ('least sampled', 'most sampled'):
        add('frame', 'unflagged band, published rows', frame_shapes, placement, FRAME_T)
    for count in STRATA_COUNTS:
        add('strata', f'L={count}', [(SYNTHETIC_SIZE, SYNTHETIC_SAMPLED)] * count, 'spread', SYNTHETIC_T)
    for sampled in FRACTION_SAMPLED:
        add('fraction', f'n={sampled}', [(SYNTHETIC_SIZE, sampled)] * FRACTION_STRATA, 'spread', SYNTHETIC_T)
    return out

def splits(strata: Sequence[Stratum]) -> int:
    return math.prod((m - n + 1 for m, n, _ in strata))

def enumerate_bound(strata: Sequence[Stratum], confidence: float=CONFIDENCE, limit: int=ENUMERATION_LIMIT) -> dict:
    count = splits(strata)
    if count > limit:
        return {'run': False, 'splits': count}
    alpha = 1.0 - confidence
    t = sum((x for _, _, x in strata))
    totals = np.zeros(1, dtype=int)
    cdfs = np.ones((1, t + 1))
    for size, sampled, seen in strata:
        ks = np.arange(seen, size - sampled + seen + 1)
        pmf = np.vstack([eb.hypergeometric_pmf(size, int(k), sampled, t) for k in ks])
        new = np.zeros((len(ks), cdfs.shape[0], t + 1))
        for i in range(t + 1):
            new[:, :, i:] += pmf[:, i, None, None] * cdfs[None, :, :t + 1 - i]
        totals = (totals[None, :] + ks[:, None]).reshape(-1)
        cdfs = new.reshape(-1, t + 1)
    admissible = cdfs[:, t] > alpha + eb.ALPHA_MARGIN
    bound = int(totals[admissible].max()) if admissible.any() else t
    return {'run': True, 'splits': count, 'bound': max(bound, t)}

def peak_rss_bytes() -> int:
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return int(peak) if sys.platform == 'darwin' else int(peak) * 1024

def _keep_every_state(totals: np.ndarray, cdfs: np.ndarray) -> np.ndarray:
    return np.arange(totals.size)

def _never_binding_suffix(strata: Sequence[Stratum], t: int, cap: int) -> list[tuple[int, np.ndarray]]:
    w = np.full((t + 1, cap + 2), NEVER_BINDING)
    return [(0, w)] * len(strata)

@contextmanager
def rules_of(rules: Sequence[str]):
    chosen = frozenset(rules)
    unknown = sorted(chosen - set(SECOND_AND_THIRD_RULES))
    if unknown:
        raise ValueError(f'unknown pruning rules: {unknown}')
    substitutes: dict[str, Callable] = {}
    if 'dominance' not in chosen:
        substitutes['_front'] = _keep_every_state
    if 'suffix' not in chosen:
        substitutes['_suffix_bounds'] = _never_binding_suffix
    saved = {name: getattr(eb, name) for name in substitutes}
    try:
        for name, function in substitutes.items():
            setattr(eb, name, function)
        yield chosen
    finally:
        for name, function in saved.items():
            setattr(eb, name, function)

def bound_with_rules(strata: Sequence[Stratum], confidence: float, rules: Sequence[str], cap: 'int | None'=None) -> dict:
    if not frozenset(rules):
        return eb.exact_upper_bound(list(strata), confidence, cap=cap, prune=False)
    with rules_of(rules):
        return eb.exact_upper_bound(list(strata), confidence, cap=cap)

def run(strata: Sequence[Stratum], configuration: str, confidence: float=CONFIDENCE) -> dict:
    if configuration not in CONFIGURATIONS:
        raise ValueError(f'unknown configuration {configuration!r}')
    rules = CONFIGURATIONS[configuration]
    if rules is None:
        started = time.perf_counter()
        found = enumerate_bound(strata, confidence)
        found['seconds'] = time.perf_counter() - started
        found['peak_rss_bytes'] = peak_rss_bytes()
        return found
    result = bound_with_rules(strata, confidence, rules)
    keep = ('bound', 'seconds', 'largest_front', 'states', 'closest_to_alpha', 'rounding_could_matter', 'from_search')
    out = {k: result[k] for k in keep}
    out['closest_to_alpha'] = None if not math.isfinite(out['closest_to_alpha']) else out['closest_to_alpha']
    out['run'] = True
    out['peak_rss_bytes'] = peak_rss_bytes()
    return out

def child(channel, strata: Sequence[Stratum], configuration: str) -> None:
    try:
        channel.put(run(strata, configuration))
    except Exception as error:
        channel.put({'run': False, 'reason': f'error: {type(error).__name__}: {error}'})

def limit_of(configuration: str) -> float:
    return LIMIT_OF_RECORD if configuration == RECORD else LIMIT_OTHER

def study(all_cases: Sequence[Case], execute: Callable[[Case, str, float], dict], clock: Callable[[], float], budget: float=TOTAL_BUDGET, progress: Callable[[str], None]=lambda _: None) -> dict:
    started = clock()
    stopped: set = set()
    rows = []
    for case in all_cases:
        cell = {'grid': case.grid, 'shape': case.shape, 'placement': case.placement, 't': case.t, 'strata': len(case.strata), 'units': sum((m for m, _, _ in case.strata)), 'sampled': sum((n for _, n, _ in case.strata)), 'splits': splits(case.strata), 'configurations': {}}
        for configuration in CONFIGURATIONS:
            sequence = (case.grid, case.shape, case.placement, configuration)
            if sequence in stopped:
                cell['configurations'][configuration] = {'run': False, 'reason': 'a smaller t of this sequence did not finish'}
                continue
            if clock() - started > budget:
                cell['configurations'][configuration] = {'run': False, 'reason': 'total budget spent'}
                continue
            found = execute(case, configuration, limit_of(configuration))
            if not found.get('run') and configuration != 'enumeration':
                stopped.add(sequence)
            cell['configurations'][configuration] = found
            progress(f'{case.key} {configuration}: ' + (f"{found.get('seconds', 0):.2f} s" if found.get('run') else found.get('reason', 'not run')))
        bounds = {c: v['bound'] for c, v in cell['configurations'].items() if v.get('run') and 'bound' in v}
        cell['bounds_agree'] = len(set(bounds.values())) <= 1
        cell['configurations_finished'] = sorted(bounds)
        rows.append(cell)
    disagree = [r for r in rows if not r['bounds_agree']]
    return {'note': NOTE, 'confidence': CONFIDENCE, 'settings': {'frame_t': list(FRAME_T), 'synthetic_size': SYNTHETIC_SIZE, 'synthetic_sampled': SYNTHETIC_SAMPLED, 'strata_counts': list(STRATA_COUNTS), 'synthetic_t': list(SYNTHETIC_T), 'fraction_strata': FRACTION_STRATA, 'fraction_sampled': list(FRACTION_SAMPLED), 'enumeration_limit': ENUMERATION_LIMIT, 'limit_of_record_seconds': LIMIT_OF_RECORD, 'limit_other_seconds': LIMIT_OTHER, 'total_budget_seconds': budget, 'memory_cap_bytes': MEMORY_CAP_BYTES, 'configurations': {k: list(v) if v is not None else None for k, v in CONFIGURATIONS.items()}}, 'cases': rows, 'cases_where_bounds_disagree': len(disagree), 'elapsed_seconds': clock() - started}

def frame_shapes(sizes: Sequence[int], published: Sequence[int]) -> list[tuple[int, int]]:
    if len(sizes) != len(published):
        raise ValueError('one published count per stratum is needed')
    shapes = list(zip(sizes, published))
    _check_shapes(shapes)
    return shapes
