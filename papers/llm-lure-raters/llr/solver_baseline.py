"""Post hoc analysis P13 (``docs/DEVIATIONS.md``): the exact bound by a general solver."""
from __future__ import annotations
import math
import time
from typing import Callable, Mapping, Sequence
import numpy as np
from scipy import sparse
from scipy.optimize import Bounds, LinearConstraint, milp
from . import estimators, posthoc_exact
from . import exact_bound as eb
from . import scaling as sc
Stratum = tuple[int, int, int]
PROGRAMME = 'programme'
SOLVER = 'solver'
SOLVER_WITH_ROWS = 'solver with rows'
CONFIGURATIONS = (PROGRAMME, SOLVER, SOLVER_WITH_ROWS)
LIMIT_SECONDS = 600.0
TOTAL_BUDGET = 10 * 3600.0
MEMORY_CAP_BYTES = sc.MEMORY_CAP_BYTES
OPTIMAL = 0
NOTE = 'Post hoc analysis P13 (docs/DEVIATIONS.md), not a registered analysis: the exact bound by the programme and by a general mixed-integer solver. Inputs are design shapes and made-up positives; no label or model answer is read. Times are wall-clock seconds on the machine of the run and are not reproducible to the digit.'

def build(strata: Sequence[Stratum], confidence: float, cap: int, at_least: 'int | None'=None, aided: bool=False) -> dict:
    eb._check(strata, confidence)
    alpha = 1.0 - confidence
    t = sum((x for _, _, x in strata))
    if cap < t:
        raise ValueError('the cap lies below the observed positives')
    choices: list[tuple[np.ndarray, int]] = []
    laws: list[np.ndarray] = []
    flows: list[int] = []
    width = 0
    for h, (size, sampled, seen) in enumerate(strata):
        ks = np.arange(seen, min(size - sampled + seen, cap - (t - seen)) + 1)
        law = np.vstack([eb.hypergeometric_pmf(size, int(k), sampled, t) for k in ks])
        fits = law.sum(axis=1) > alpha
        fits[0] = True
        ks, law = (ks[fits], law[fits])
        choices.append((ks, width))
        laws.append(law)
        width += ks.size
        flows.append(-1 if h == 0 else width)
        if h:
            width += ks.size * (t + 1)
    rows: list[int] = []
    columns: list[int] = []
    values: list[float] = []
    low: list[float] = []
    high: list[float] = []

    def row(entries, lower: float, upper: float) -> None:
        number = len(low)
        for column, value in entries:
            if value != 0.0:
                rows.append(number)
                columns.append(int(column))
                values.append(float(value))
        low.append(lower)
        high.append(upper)

    def reached(h: int, m: int) -> list[tuple[int, float]]:
        ks, first = choices[h]
        law = laws[h]
        if h == 0:
            return [(first + a, float(law[a, :m + 1].sum())) for a in range(ks.size)]
        return [(flows[h] + a * (t + 1) + m - i, float(law[a, i])) for a in range(ks.size) for i in range(m + 1)]
    for h, (ks, first) in enumerate(choices):
        row([(first + a, 1.0) for a in range(ks.size)], 1.0, 1.0)
        if h == 0:
            continue
        for a in range(ks.size):
            start = flows[h] + a * (t + 1)
            for m in range(t):
                row([(start + m, 1.0), (start + m + 1, -1.0)], -np.inf, 0.0)
            row([(start + t, 1.0), (first + a, -1.0)], -np.inf, 0.0)
        for m in range(t + 1):
            row([(flows[h] + a * (t + 1) + m, 1.0) for a in range(ks.size)] + [(column, -value) for column, value in reached(h - 1, m)], 0.0, 0.0)
    row(reached(len(strata) - 1, t), alpha + eb.ALPHA_MARGIN, np.inf)
    total = [(first + a, float(k)) for ks, first in choices for a, k in enumerate(ks)]
    row(total, -np.inf if at_least is None else float(at_least), float(cap))
    if aided:
        for exponent in estimators._EXPONENT_GRID:
            fraction = [n / m for m, n, _ in strata]
            cost = [-math.log(1.0 - f + f * math.exp(-exponent)) for f in fraction]
            row([(first + a, float(k) * cost[h]) for h, (ks, first) in enumerate(choices) for a, k in enumerate(ks)], -np.inf, exponent * t - math.log(alpha))
        for h in range(len(strata) - 1):
            if strata[h] == strata[h + 1]:
                row([(choices[h][1] + a, -float(k)) for a, k in enumerate(choices[h][0])] + [(choices[h + 1][1] + a, float(k)) for a, k in enumerate(choices[h + 1][0])], -np.inf, 0.0)
    objective = np.zeros(width)
    integrality = np.zeros(width)
    for ks, first in choices:
        objective[first:first + ks.size] = -ks
        integrality[first:first + ks.size] = 1
    matrix = sparse.csr_matrix((values, (rows, columns)), shape=(len(low), width))
    return {'c': objective, 'integrality': integrality, 'bounds': Bounds(0.0, 1.0), 'constraints': LinearConstraint(matrix, np.array(low), np.array(high)), 'choices': choices}

def solve(strata: Sequence[Stratum], confidence: float, with_rows: bool, limit: float=LIMIT_SECONDS) -> dict:
    eb._check(strata, confidence)
    started = time.perf_counter()
    order = sorted(range(len(strata)), key=lambda h: (-strata[h][1] / strata[h][0], strata[h], h))
    ordered = [strata[h] for h in order]
    cap = estimators.upper_bound(list(strata), confidence)
    found = posthoc_exact.search_lower_limit(ordered, confidence) if with_rows else None
    model = build(ordered, confidence, cap, found['total'] if found else None, with_rows)
    choices = model.pop('choices')
    built = time.perf_counter()
    answer = milp(**model, options={'time_limit': max(1.0, limit - (built - started)), 'mip_rel_gap': 0.0})
    out = {'binaries': int(model['integrality'].sum()), 'variables': int(model['c'].size), 'rows': int(model['constraints'].A.shape[0]), 'cap': int(cap), 'seconds_before_solving': built - started, 'status': int(answer.status), 'nodes': None if answer.mip_node_count is None else int(answer.mip_node_count)}
    upper = answer.mip_dual_bound
    out['proved_upper'] = None if upper is None or not math.isfinite(upper) else float(-upper)
    if answer.x is not None:
        split = [int(ks[np.argmax(answer.x[first:first + ks.size])]) for ks, first in choices]
        chance = posthoc_exact.chance_at_most(ordered, split, sum((x for _, _, x in strata)))
        out['best_total'] = sum(split)
        out['best_chance'] = chance
        out['verified'] = bool(chance > 1.0 - confidence + eb.ALPHA_MARGIN and abs(sum(split) + answer.fun) < 0.001)
    out['seconds'] = time.perf_counter() - started
    if answer.status == OPTIMAL:
        return {'run': True, 'bound': out['best_total'], **out}
    return {'run': False, 'reason': f'the solver stopped: {answer.message}', **out}

def programme(strata: Sequence[Stratum], confidence: float) -> dict:
    started = time.perf_counter()
    found = eb.exact_upper_bound(list(strata), confidence)
    return {'run': True, 'bound': int(found['bound']), 'seconds_after_search': float(found['seconds']), 'largest_front': int(found['largest_front']), 'seconds': time.perf_counter() - started}

def run(strata: Sequence[Stratum], configuration: str, confidence: float=sc.CONFIDENCE, limit: float=LIMIT_SECONDS) -> dict:
    if configuration not in CONFIGURATIONS:
        raise ValueError(f'unknown configuration {configuration!r}')
    if configuration == PROGRAMME:
        out = programme(strata, confidence)
    else:
        out = solve(strata, confidence, configuration == SOLVER_WITH_ROWS, limit)
    out['peak_rss_bytes'] = sc.peak_rss_bytes()
    return out

def child(channel, strata: Sequence[Stratum], configuration: str, limit: float) -> None:
    try:
        channel.put(run(strata, configuration, limit=limit))
    except Exception as error:
        channel.put({'run': False, 'reason': f'error: {type(error).__name__}: {error}'})

def study(all_cases: Sequence[sc.Case], execute: Callable[[sc.Case, str, float], dict], clock: Callable[[], float], budget: float=TOTAL_BUDGET, progress: Callable[[str], None]=lambda _: None) -> dict:
    started = clock()
    stopped: set = set()
    rows = []
    for case in all_cases:
        cell = {'grid': case.grid, 'shape': case.shape, 'placement': case.placement, 't': case.t, 'strata': len(case.strata), 'configurations': {}}
        for configuration in CONFIGURATIONS:
            sequence = (case.grid, case.shape, case.placement, configuration)
            if sequence in stopped:
                found: Mapping = {'run': False, 'reason': 'a smaller t of this sequence did not finish'}
            elif clock() - started > budget:
                found = {'run': False, 'reason': 'total budget spent'}
            else:
                found = execute(case, configuration, LIMIT_SECONDS)
                if not found.get('run'):
                    stopped.add(sequence)
                progress(f'{case.key} {configuration}: ' + (f"{found['seconds']:.2f} s" if found.get('run') else found.get('reason', 'not run')))
            cell['configurations'][configuration] = dict(found)
        bounds = {v['bound'] for v in cell['configurations'].values() if v.get('run')}
        cell['bounds_agree'] = len(bounds) <= 1
        rows.append(cell)
    return {'note': NOTE, 'confidence': sc.CONFIDENCE, 'settings': {'limit_seconds': LIMIT_SECONDS, 'total_budget_seconds': budget, 'memory_cap_bytes': MEMORY_CAP_BYTES, 'configurations': list(CONFIGURATIONS)}, 'cases': rows, 'cases_where_bounds_disagree': sum((1 for r in rows if not r['bounds_agree'])), 'elapsed_seconds': clock() - started}
