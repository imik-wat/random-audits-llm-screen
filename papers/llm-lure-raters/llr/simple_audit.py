"""The one-sided hypergeometric bound after a screen and a simple random sample (post hoc P20)."""
from __future__ import annotations
from typing import Mapping
from scipy.stats import hypergeom
CONFIDENCE = 0.95
NOTE = 'Post hoc analysis P20 (docs/DEVIATIONS.md), not a registered analysis. Means and coverages are computed from the hypergeometric law, not simulated.'
WORDS = 'words, size of '

def upper_bound(total: int, sample: int, x: int, confidence: float=CONFIDENCE) -> int:
    if not 0 <= x <= sample <= total:
        raise ValueError(f'impossible counts: {x} of {sample} of {total}')
    alpha = 1.0 - confidence
    low, high = (x, total - sample + x)
    while low < high:
        middle = (low + high + 1) // 2
        if hypergeom.cdf(x, total, middle, sample) > alpha:
            low = middle
        else:
            high = middle - 1
    return low

def expected(total: int, positives: int, sample: int, added: int=0) -> dict[str, float]:
    if not 0 <= positives <= total or not 0 < sample <= total:
        raise ValueError(f'impossible population: {positives} of {total}, sample {sample}')
    mean = coverage = mass = 0.0
    for x in range(max(0, sample - (total - positives)), min(sample, positives) + 1):
        chance = float(hypergeom.pmf(x, total, positives, sample))
        bound = upper_bound(total, sample, x)
        mass += chance
        mean += chance * (added + bound)
        coverage += chance * (bound >= positives)
    if abs(mass - 1.0) > 1e-09:
        raise ValueError(f'the law of the sample sums to {mass}')
    return {'mean': mean, 'coverage': coverage}

def describe(result: Mapping) -> dict:
    out: dict = {}
    for review, entry in result['reviews'].items():
        total, included = (entry['records'], entry['included'])
        out[review] = {}
        for name, screen in entry['screens'].items():
            size, found = (screen['size'], screen['included_in_h'])
            audits = []
            for audit in screen['audits']:
                rows = audit['random_rows']
                with_screen = expected(total - size, included - found, rows, found)
                without = expected(total, included, size + rows)
                cell = {'random_rows': rows, 'with_screen': with_screen, 'without_screen': without}
                for part in ('with_screen', 'without_screen'):
                    cell[part]['less_search_mean'] = cell[part]['mean'] - audit[part]['search']['mean']
                if not name.startswith(WORDS):
                    cell['prediction_powered_less_this'] = {form: audit['prediction_powered'][form]['mean'] - with_screen['mean'] for form in ('ppi_normal', 'ppi_tuned', 'ppi_betting')}
                audits.append(cell)
            out[review][name] = audits
    return out
