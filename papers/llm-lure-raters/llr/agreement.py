"""Registered analyses on the published sample: agreement (A1), error rates (A2), stability (A3)."""
from __future__ import annotations
import math
import random
from collections import Counter
from itertools import combinations
from typing import Callable, Hashable, Mapping, Sequence
UNRESOLVED = 'unresolved'

def cohen_kappa(pairs: Sequence[tuple[Hashable, Hashable]]) -> 'float | None':
    n = len(pairs)
    if n == 0:
        return None
    observed = sum((a == b for a, b in pairs)) / n
    first, second = (Counter((a for a, _ in pairs)), Counter((b for _, b in pairs)))
    expected = sum((first[c] * second[c] for c in first)) / (n * n)
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)

def paired(first: Mapping[str, object], second: Mapping[str, object], rows: 'Sequence[str] | None'=None) -> list[tuple]:
    keys = sorted(set(first) & set(second)) if rows is None else rows
    return [(first[k], second[k]) for k in keys if first.get(k) is not None and second.get(k) is not None]

def fleiss_kappa(ratings: Sequence[Sequence[Hashable]]) -> 'float | None':
    if not ratings:
        return None
    m = len(ratings[0])
    if m < 2 or any((len(item) != m for item in ratings)):
        raise ValueError('every item needs the same number of ratings, at least two')
    n = len(ratings)
    totals: Counter = Counter()
    agreement = 0.0
    for item in ratings:
        counts = Counter(item)
        totals.update(counts)
        agreement += (sum((c * c for c in counts.values())) - m) / (m * (m - 1))
    observed = agreement / n
    expected = sum(((t / (n * m)) ** 2 for t in totals.values()))
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)

def _binomial_cdf(k: int, n: int, p: float) -> float:
    if p <= 0:
        return 1.0
    if p >= 1:
        return 1.0 if k >= n else 0.0
    log_p, log_q = (math.log(p), math.log1p(-p))
    return min(1.0, sum((math.exp(math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * log_p + (n - i) * log_q) for i in range(k + 1))))

def clopper_pearson(k: int, n: int, confidence: float=0.95) -> 'tuple[float, float] | None':
    if not 0 < confidence < 1:
        raise ValueError('confidence must lie in (0, 1)')
    if n == 0:
        return None
    if not 0 <= k <= n:
        raise ValueError('k must lie in [0, n]')
    alpha = (1 - confidence) / 2

    def solve(target: Callable[[float], float]) -> float:
        low, high = (0.0, 1.0)
        for _ in range(100):
            mid = (low + high) / 2
            if target(mid) > 0:
                low = mid
            else:
                high = mid
        return (low + high) / 2
    lower = 0.0 if k == 0 else solve(lambda p: alpha - (1 - _binomial_cdf(k - 1, n, p)))
    upper = 1.0 if k == n else solve(lambda p: _binomial_cdf(k, n, p) - alpha)
    return (lower, upper)

def stratified_bootstrap(rows_by_stratum: Mapping[Hashable, Sequence[str]], statistic: Callable[[list[str]], 'float | None'], replicates: int, seed: int, confidence: float=0.95) -> 'tuple[float, float] | None':
    if replicates < 1:
        raise ValueError('replicates must be positive')
    generator = random.Random(seed)
    strata = [list(rows) for _, rows in sorted(rows_by_stratum.items(), key=lambda kv: str(kv[0]))]
    values = []
    for _ in range(replicates):
        sample = [row for rows in strata for row in generator.choices(rows, k=len(rows))]
        value = statistic(sample)
        if value is not None:
            values.append(value)
    if len(values) * 2 < replicates:
        return None
    values.sort()
    alpha = (1 - confidence) / 2
    low = values[max(0, math.floor(alpha * len(values)))]
    high = values[min(len(values) - 1, math.ceil((1 - alpha) * len(values)) - 1)]
    return (low, high)

def human_range(raters: Mapping[str, Mapping[str, object]]) -> dict:
    if len(raters) < 2:
        raise ValueError('at least two human raters are needed')
    pairs = {f'{a}~{b}': cohen_kappa(paired(raters[a], raters[b])) for a, b in combinations(sorted(raters), 2)}
    defined = [k for k in pairs.values() if k is not None]
    return {'pairs': pairs, 'lowest': min(defined) if defined else None, 'highest': max(defined) if defined else None}

def model_vs_humans(model: Mapping[str, object], raters: Mapping[str, Mapping[str, object]], rows: 'Sequence[str] | None'=None) -> 'float | None':
    kappas = [cohen_kappa(paired(model, raters[r], rows)) for r in sorted(raters)]
    if any((k is None for k in kappas)):
        return None
    return sum(kappas) / len(kappas)

def a1_reading(model_mean: 'float | None', lowest_human: 'float | None') -> str:
    if model_mean is None or lowest_human is None:
        return 'not assessed'
    return 'inside the human range' if model_mean >= lowest_human else 'below the human range'

def error_rate(model: Mapping[str, 'bool | None'], reference: Mapping[str, 'bool | None'], rows: Sequence[str], reference_value: bool, weights: Mapping[str, float], confidence: float=0.95) -> dict:
    eligible = [r for r in rows if reference.get(r) is reference_value]
    resolved = [r for r in eligible if model.get(r) is not None]
    hits = [r for r in resolved if model[r] is True]
    weight_all = sum((weights[r] for r in resolved))
    return {'rows': len(eligible), 'model_unresolved': len(eligible) - len(resolved), 'denominator': len(resolved), 'lure_labels': len(hits), 'rate': len(hits) / len(resolved) if resolved else None, 'interval': clopper_pearson(len(hits), len(resolved), confidence), 'weighted_rate': sum((weights[r] for r in hits)) / weight_all if weight_all else None}

def design_weights(row_strata: Mapping[str, Hashable], population: Mapping[Hashable, int]) -> dict:
    sampled = Counter(row_strata.values())
    return {row: population[stratum] / sampled[stratum] for row, stratum in row_strata.items()}

def stability(labels: Mapping[str, Sequence['bool | None | str']], repeats: int) -> dict:
    complete = {row: [UNRESOLVED if v is None else v for v in values] for row, values in labels.items() if len(values) == repeats and 'missing' not in values}
    changed = sum((any((v != values[0] for v in values[1:])) for values in complete.values()))
    return {'rows': len(complete), 'rows_left_out': len(labels) - len(complete), 'changed': changed, 'changed_share': changed / len(complete) if complete else None, 'fleiss_kappa': fleiss_kappa(list(complete.values())) if complete else None}
