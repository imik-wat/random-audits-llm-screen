"""Post hoc analysis P10 (``docs/DEVIATIONS.md``): the alternative annotator test."""
from __future__ import annotations
import math
from fractions import Fraction
from typing import Hashable, Mapping, Sequence
from scipy import stats
EPSILON_OF_RECORD = 0.15
EPSILONS = (0.1, 0.15, 0.2)
FDR_LEVEL = 0.05
THRESHOLD = 0.5
MIN_RATERS = 3
NOTE = 'Post hoc analysis P10 (docs/DEVIATIONS.md), not a registered analysis: the alternative annotator test (Calderon, Reichart and Dror, ACL 2025) on the published sample, epsilon 0.15 of record, 0.10 and 0.20 beside it.'

def alignment(value: Hashable, others: Sequence[Hashable]) -> Fraction:
    if not others:
        raise ValueError('no other rater to align with')
    return Fraction(sum((1 for other in others if other == value)), len(others))

def indicators(judge: Hashable, left_out: Hashable, others: Sequence[Hashable]) -> tuple[int, int]:
    judge_score, rater_score = (alignment(judge, others), alignment(left_out, others))
    return (int(judge_score >= rater_score), int(rater_score >= judge_score))

def p_value(differences: Sequence[int], epsilon: float) -> dict:
    n = len(differences)
    if n < 2:
        raise ValueError('the test needs at least two rows')
    mean = sum(differences) / n
    spread = math.sqrt(sum(((d - mean) ** 2 for d in differences)) / (n - 1))
    if spread == 0.0:
        return {'t': None, 'p': 0.0 if mean < epsilon else 1.0, 'sd_zero': True}
    t = (mean - epsilon) / (spread / math.sqrt(n))
    return {'t': t, 'p': float(stats.t.cdf(t, df=n - 1)), 'sd_zero': False}

def benjamini_yekutieli(p_values: Sequence[float], q: float=FDR_LEVEL) -> list[bool]:
    if not 0 < q < 1:
        raise ValueError('q must lie strictly between 0 and 1')
    m = len(p_values)
    if m == 0:
        return []
    harmonic = sum((1.0 / j for j in range(1, m + 1)))
    order = sorted(range(m), key=lambda i: p_values[i])
    largest = 0
    for rank, index in enumerate(order, start=1):
        if p_values[index] <= rank / m * q / harmonic:
            largest = rank
    rejected = set(order[:largest])
    return [i in rejected for i in range(m)]

def left_out_test(judge: Mapping[str, Hashable], raters: Mapping[str, Mapping[str, Hashable]], left_out: str, epsilons: Sequence[float]=EPSILONS) -> dict:
    others = [r for r in sorted(raters) if r != left_out]
    rows = sorted(judge)
    w_f, w_h = ([], [])
    for row in rows:
        if any((row not in raters[r] for r in raters)):
            raise ValueError('the raters do not cover every row the judge labelled')
        f, h = indicators(judge[row], raters[left_out][row], [raters[r][row] for r in others])
        w_f.append(f)
        w_h.append(h)
    differences = [h - f for f, h in zip(w_f, w_h)]
    return {'n': len(rows), 'rho_f': sum(w_f) / len(rows), 'rho_h': sum(w_h) / len(rows), 'mean_d': sum(differences) / len(rows), 'tests': {f'{e:.2f}': p_value(differences, e) for e in epsilons}}

def alt_test(judge: Mapping[str, Hashable], raters: Mapping[str, Mapping[str, Hashable]], epsilons: Sequence[float]=EPSILONS, q: float=FDR_LEVEL, threshold: float=THRESHOLD) -> dict:
    if len(raters) < MIN_RATERS:
        raise ValueError(f'the test needs at least {MIN_RATERS} raters')
    names = sorted(raters)
    per_rater = {name: left_out_test(judge, raters, name, epsilons) for name in names}
    readings = {}
    for epsilon in epsilons:
        key = f'{epsilon:.2f}'
        rejected = benjamini_yekutieli([per_rater[n]['tests'][key]['p'] for n in names], q)
        omega = sum(rejected) / len(names)
        readings[key] = {'rejected': dict(zip(names, rejected)), 'omega': omega, 'passes': omega >= threshold}
    return {'raters': per_rater, 'readings': readings, 'average_advantage_probability': sum((per_rater[n]['rho_f'] for n in names)) / len(names)}

def analyse(judges: Mapping[str, Mapping[str, Mapping[str, Hashable]]], raters: Mapping[str, Mapping[str, Mapping[str, Hashable]]], epsilons: Sequence[float]=EPSILONS) -> dict:
    if EPSILON_OF_RECORD not in epsilons:
        raise ValueError('the epsilon of record must be among those computed')
    out: dict = {'note': NOTE, 'epsilon_of_record': f'{EPSILON_OF_RECORD:.2f}', 'epsilons': [f'{e:.2f}' for e in epsilons], 'fdr_level': FDR_LEVEL, 'threshold': THRESHOLD, 'judges': {}}
    for judge, measures in sorted(judges.items()):
        out['judges'][judge] = {measure: alt_test(values, raters[measure], epsilons) for measure, values in sorted(measures.items())}
    record = f'{EPSILON_OF_RECORD:.2f}'
    out['passes_at_epsilon_of_record'] = {measure: sorted((j for j, ms in out['judges'].items() if measure in ms and ms[measure]['readings'][record]['passes'])) for measure in sorted({m for ms in judges.values() for m in ms})}
    return out
