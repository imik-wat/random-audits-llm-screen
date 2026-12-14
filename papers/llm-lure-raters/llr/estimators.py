"""Design-based estimators for a stratified sample without replacement, and surrogate-label algebra."""
from __future__ import annotations
import math
from dataclasses import dataclass
from typing import Sequence
Stratum = tuple[int, Sequence[int]]

@dataclass(frozen=True)
class TotalEstimate:
    total: float
    variance: float
    population: int
    labelled: int
    unestimable: int
    degenerate: int

def _check_stratum(size: int, labels: Sequence[int]) -> None:
    if size <= 0:
        raise ValueError('stratum population must be positive')
    if not labels:
        raise ValueError('a stratum without labelled rows has no estimate; drop it explicitly')
    if len(labels) > size:
        raise ValueError('more labelled rows than population units in a stratum')
    if any((value not in (0, 1) for value in labels)):
        raise ValueError('labels must be 0 or 1')

def stratum_variance_of_total(size: int, labels: Sequence[int]) -> float | None:
    _check_stratum(size, labels)
    n = len(labels)
    if n == size:
        return 0.0
    if n == 1:
        return None
    mean = sum(labels) / n
    sample_variance = sum(((value - mean) ** 2 for value in labels)) / (n - 1)
    return size * size * (1.0 - n / size) * sample_variance / n

def stratified_total(strata: Sequence[Stratum]) -> TotalEstimate:
    if not strata:
        raise ValueError('no strata')
    total = variance = 0.0
    population = labelled = unestimable = degenerate = 0
    for size, labels in strata:
        part = stratum_variance_of_total(size, labels)
        n = len(labels)
        total += size * sum(labels) / n
        population += size
        labelled += n
        if part is None:
            unestimable += 1
        else:
            variance += part
            if part == 0.0 and n < size:
                degenerate += 1
    return TotalEstimate(total, variance, population, labelled, unestimable, degenerate)

def weighted_cells(strata: Sequence[tuple[int, Sequence[tuple[bool, bool]]]]) -> dict[str, float]:
    cells = {'TP': 0.0, 'FP': 0.0, 'FN': 0.0, 'TN': 0.0}
    for size, observations in strata:
        if not observations:
            raise ValueError('a stratum without labelled rows must be dropped by the caller')
        weight = size / len(observations)
        for flagged, positive in observations:
            name = ('TP' if positive else 'FP') if flagged else 'FN' if positive else 'TN'
            cells[name] += weight
    return cells

def recall(cells: dict[str, float]) -> float | None:
    positives = cells['TP'] + cells['FN']
    return cells['TP'] / positives if positives else None

def _check_rates(prevalence: float, sensitivity: float, false_positive_rate: float) -> None:
    if not 0.0 < prevalence < 1.0:
        raise ValueError('prevalence must lie strictly between 0 and 1')
    for name, value in (('sensitivity', sensitivity), ('false_positive_rate', false_positive_rate)):
        if not 0.0 <= value <= 1.0:
            raise ValueError(f'{name} must lie in [0, 1]')

def difference_variance(prevalence: float, sensitivity: float, false_positive_rate: float) -> float:
    _check_rates(prevalence, sensitivity, false_positive_rate)
    missed = prevalence * (1.0 - sensitivity)
    false_alarm = (1.0 - prevalence) * false_positive_rate
    return missed + false_alarm - (missed - false_alarm) ** 2

def untuned_variance_ratio(prevalence: float, sensitivity: float, false_positive_rate: float) -> float:
    return difference_variance(prevalence, sensitivity, false_positive_rate) / (prevalence * (1.0 - prevalence))

def tuned_variance_ratio(prevalence: float, sensitivity: float, false_positive_rate: float) -> float:
    _check_rates(prevalence, sensitivity, false_positive_rate)
    flag_rate = prevalence * sensitivity + (1.0 - prevalence) * false_positive_rate
    if flag_rate in (0.0, 1.0):
        return 1.0
    covariance = prevalence * sensitivity - prevalence * flag_rate
    correlation_squared = covariance ** 2 / (prevalence * (1.0 - prevalence) * flag_rate * (1.0 - flag_rate))
    return 1.0 - correlation_squared

def breakeven_false_positive_rate(prevalence: float, sensitivity: float) -> float:
    _check_rates(prevalence, sensitivity, 0.0)
    missed = prevalence * (1.0 - sensitivity)
    constant = missed - missed ** 2 - prevalence * (1.0 - prevalence)
    discriminant = (1.0 + 2.0 * missed) ** 2 + 4.0 * constant
    if discriminant < 0.0:
        return 0.0
    root = (1.0 + 2.0 * missed - math.sqrt(discriminant)) / 2.0
    return min(1.0, max(0.0, root / (1.0 - prevalence)))

def zero_event_upper_bound(strata: Sequence[tuple[int, int]], confidence: float=0.95) -> int:
    if not strata:
        raise ValueError('no strata')
    if not 0.0 < confidence < 1.0:
        raise ValueError('confidence must lie strictly between 0 and 1')
    for size, sampled in strata:
        if size <= 0 or not 1 <= sampled <= size:
            raise ValueError('each stratum needs 1 <= n_h <= N_h')
    budget = math.log(1.0 - confidence)
    events = [0] * len(strata)
    spent = 0.0
    while True:
        best_index, best_cost = (-1, 0.0)
        for index, (size, sampled) in enumerate(strata):
            unsampled_left = size - sampled - events[index]
            if unsampled_left <= 0:
                continue
            cost = math.log(unsampled_left / (size - events[index]))
            if best_index < 0 or cost > best_cost:
                best_index, best_cost = (index, cost)
        if best_index < 0 or spent + best_cost <= budget:
            return sum(events)
        events[best_index] += 1
        spent += best_cost

def equalising_allocation(strata: Sequence[tuple[int, int]], extra: int) -> list[int]:
    if extra < 0:
        raise ValueError('extra must not be negative')
    for size, sampled in strata:
        if size <= 0 or not 0 <= sampled <= size:
            raise ValueError('each stratum needs 0 <= n_h <= N_h')
    if extra > sum((size - sampled for size, sampled in strata)):
        raise ValueError('more units requested than remain unsampled')
    added = [0] * len(strata)
    for _ in range(extra):
        best_index, best_fraction = (-1, 2.0)
        for index, (size, sampled) in enumerate(strata):
            current = sampled + added[index]
            if current < size and current / size < best_fraction:
                best_index, best_fraction = (index, current / size)
        added[best_index] += 1
    return added
_EXPONENT_GRID = tuple((math.exp(math.log(0.001) + i * (math.log(50.0) - math.log(0.001)) / 399) for i in range(400)))

def _check_event_strata(strata: Sequence[tuple[int, int, int]], confidence: float) -> None:
    if not strata:
        raise ValueError('no strata')
    if not 0.0 < confidence < 1.0:
        raise ValueError('confidence must lie strictly between 0 and 1')
    for size, sampled, events in strata:
        if size <= 0 or not 1 <= sampled <= size or (not 0 <= events <= sampled):
            raise ValueError('each stratum needs 1 <= n_h <= N_h and 0 <= x_h <= n_h')

def relaxed_upper_bound(strata: Sequence[tuple[int, int, int]], confidence: float=0.95) -> int:
    _check_event_strata(strata, confidence)
    observed = sum((events for _, _, events in strata))
    log_alpha = math.log(1.0 - confidence)
    best = sum((size - sampled + events for size, sampled, events in strata))
    exponents: list[float] = list(_EXPONENT_GRID)
    if observed == 0:
        exponents.append(math.inf)
    for exponent in exponents:
        unbounded = math.isinf(exponent)
        decay = 0.0 if unbounded else math.exp(-exponent)
        weight = -log_alpha if unbounded else exponent * observed - log_alpha
        costs = []
        for size, sampled, _ in strata:
            if sampled == size:
                costs.append(exponent)
            else:
                share = sampled / size
                costs.append(-math.log(1.0 - share + share * decay))
        mandatory = sum((events * cost for (_, _, events), cost in zip(strata, costs) if events))
        if mandatory >= weight:
            continue
        remaining = weight - mandatory
        total = observed
        for cost, (size, sampled, _) in sorted(zip(costs, strata), key=lambda pair: pair[0]):
            free = size - sampled
            if free == 0:
                continue
            take = min(free, int(remaining / cost))
            while take > 0 and take * cost >= remaining:
                take -= 1
            total += take
            remaining -= take * cost
            if take < free:
                break
        best = min(best, total)
    return max(best, observed)

def upper_bound(strata: Sequence[tuple[int, int, int]], confidence: float=0.95) -> int:
    _check_event_strata(strata, confidence)
    if sum((events for _, _, events in strata)) == 0:
        return zero_event_upper_bound([(size, sampled) for size, sampled, _ in strata], confidence)
    return relaxed_upper_bound(strata, confidence)
