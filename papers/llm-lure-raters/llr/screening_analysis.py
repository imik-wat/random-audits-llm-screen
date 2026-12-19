"""Analysis of the post hoc experiment P19 (``docs/DEVIATIONS.md``): audits with and without a"""
from __future__ import annotations
import collections
import hashlib
import math
import re
import statistics
from typing import Mapping, Sequence
import numpy as np
from . import estimators, posthoc_exact
from . import simulation as sim
STRATA = 5
RANDOM_ROWS = (300, 600, 1200)
DRAWS = 2000
BETTING_DRAWS = 500
SEED = 20271215
CONFIDENCE = 0.95
BM25_K1, BM25_B = (1.2, 0.75)
BET_CAP = 0.95
GRID_RATIO = 1.02
NOTE = 'Post hoc experiment P19 (docs/DEVIATIONS.md), not a registered analysis. The labels are those of the published reviews, taken as the truth.'
_WORD = re.compile('[a-z]{3,}')

def words(text: str) -> list[str]:
    return _WORD.findall(text.lower())

def bm25_rank(records: Mapping[str, Mapping[str, str]], query: str) -> list[str]:
    terms = set(words(query))
    counts = {k: collections.Counter(words(r['title'] + ' ' + r['abstract'])) for k, r in records.items()}
    total = len(counts)
    mean = sum((sum(c.values()) for c in counts.values())) / total
    if not terms or not mean:
        raise ValueError('no words to rank by')
    frequency = collections.Counter((t for c in counts.values() for t in c if t in terms))
    weight = {t: math.log(1 + (total - n + 0.5) / (n + 0.5)) for t, n in frequency.items()}
    score = {}
    for key, count in counts.items():
        length = BM25_K1 * (1 - BM25_B + BM25_B * sum(count.values()) / mean)
        score[key] = math.fsum((weight[t] * count[t] * (BM25_K1 + 1) / (count[t] + length) for t in sorted(terms) if count[t]))
    return sorted(score, key=lambda k: (-score[k], k))

def fifths(rank: Sequence[str]) -> dict[str, int]:
    return {key: position * STRATA // len(rank) for position, key in enumerate(rank)}

def generator(*names: object) -> np.random.Generator:
    digest = hashlib.sha256('|'.join((str(n) for n in (SEED, *names))).encode('utf-8')).digest()
    return np.random.default_rng(int.from_bytes(digest[:16], 'big'))

def outside(stratum: Mapping[str, int], labels: Mapping[str, bool], h: 'set[str]') -> list[tuple]:
    sizes, included = ([0] * STRATA, [0] * STRATA)
    for key, s in stratum.items():
        if key not in h:
            sizes[s] += 1
            included[s] += labels[key]
    return [(m, k) for m, k in zip(sizes, included) if m]

class Search:

    def __init__(self, confidence: float=CONFIDENCE) -> None:
        self.alpha = 1.0 - confidence + posthoc_exact.ALPHA_MARGIN
        self._tables: dict[tuple, dict] = {}

    def _pmf(self, size: int, sampled: int, positives: int, top: int) -> np.ndarray:
        table = self._tables.setdefault((size, sampled, top), {})
        if positives not in table:
            table[positives] = np.array(posthoc_exact.pmf_upto(size, positives, sampled, top))
        return table[positives]

    def __call__(self, strata: Sequence[tuple[int, int, int]]) -> int:
        top = sum((x for _, _, x in strata))
        split = [x for _, _, x in strata]
        count = len(strata)
        pmfs = [self._pmf(m, n, k, top) for (m, n, _), k in zip(strata, split)]

        def joined(parts: Sequence[np.ndarray]) -> np.ndarray:
            out = np.zeros(top + 1)
            out[0] = 1.0
            for part in parts:
                out = np.convolve(out, part)[:top + 1]
            return out

        def chance(others: np.ndarray, pmf: np.ndarray) -> float:
            return float(np.cumsum(others)[::-1] @ pmf)

        def changed(h: int, step: int) -> np.ndarray:
            return self._pmf(strata[h][0], strata[h][1], split[h] + step, top)

        def room(h: int) -> bool:
            return split[h] < strata[h][0] - strata[h][1] + strata[h][2]
        now = float(joined(pmfs).sum())
        if now <= self.alpha:
            return top
        while True:
            best_h, best = (-1, self.alpha)
            for h in range(count):
                if room(h):
                    value = chance(joined([*pmfs[:h], *pmfs[h + 1:]]), changed(h, 1))
                    if value > best:
                        best_h, best = (h, value)
            if best_h >= 0:
                pmfs[best_h] = changed(best_h, 1)
                split[best_h] += 1
                now = best
                continue
            move, best = (None, now + posthoc_exact.MOVE_TOLERANCE)
            for a in range(count):
                if split[a] <= strata[a][2]:
                    continue
                for b in range(count):
                    if a == b or not room(b):
                        continue
                    rest = [p for i, p in enumerate(pmfs) if i not in (a, b)]
                    value = chance(joined([*rest, changed(a, -1)]), changed(b, 1))
                    if value > best:
                        move, best = ((a, b), value)
            if move is None:
                return sum(split)
            for h, step in zip(move, (-1, 1)):
                pmfs[h] = changed(h, step)
                split[h] += step
            now = best

class Bounds:

    def __init__(self, confidence: float=CONFIDENCE) -> None:
        self.confidence = confidence
        self._known: dict[tuple, tuple] = {}
        self._search = Search(confidence)

    def __call__(self, strata: Sequence[tuple[int, int, int]]) -> tuple[int, int, float]:
        key = tuple(sorted(strata))
        if key not in self._known:
            conservative = estimators.upper_bound(key, self.confidence)
            search = self._search(key)
            if search > conservative:
                raise ValueError('an admissible split exceeds the conservative bound')
            rows = [[True] * x + [False] * (n - x) for _, n, x in key]
            normal = max(sim.normal_bound([m for m, _, _ in key], rows, 0), sum((x for _, _, x in key)))
            self._known[key] = (conservative, search, normal)
        return self._known[key]

def audit(cells: Sequence[tuple[int, int]], rows: int, draws: int, rng: np.random.Generator, bounds: Bounds, in_h: int) -> dict[str, list]:
    sizes = [m for m, _ in cells]
    allocation = posthoc_exact.proportional_allocation(sizes, min(rows, sum(sizes)))
    seen = np.stack([rng.hypergeometric(k, m - k, n, size=draws) for (m, k), n in zip(cells, allocation)], axis=1)
    out = {'conservative': [], 'search': [], 'normal': [], 'seen': []}
    for row in seen:
        values = bounds([(m, n, int(x)) for (m, _), n, x in zip(cells, allocation, row)])
        for name, value in zip(('conservative', 'search', 'normal'), values):
            out[name].append(in_h + value)
        out['seen'].append(in_h + int(row.sum()))
    return out

def _normal_limit(total: int, flagged: int, both: int, only_y: int, only_f: int, n: int, tuned: bool) -> float:
    mean_y, mean_f = ((both + only_y) / n, (both + only_f) / n)
    scale = n / (n - 1)
    var_y, var_f = (scale * p * (1 - p) for p in (mean_y, mean_f))
    covariance = scale * (both / n - mean_y * mean_f)
    c = 1.0 if not tuned else covariance / var_f if var_f > 0 else 0.0
    estimate = total * (c * flagged / total + mean_y - c * mean_f)
    variance = max(0.0, var_y + c * c * var_f - 2 * c * covariance)
    error = total * math.sqrt(variance / n * (1 - n / total))
    return max(estimate + sim.Z * error, both + only_y)

def grid(total: int, smallest: int) -> np.ndarray:
    values, k = ([], smallest)
    while k < total:
        values.append(k)
        k = max(k + 1, int(k * GRID_RATIO))
    return np.array([*values, total])

def betting_limits(total: int, flagged: int, samples: np.ndarray, confidence: float=CONFIDENCE) -> np.ndarray:
    draws, n = samples.shape
    log_level = math.log(1 / (1 - confidence))
    k = grid(total, 0).astype(float)
    z = (samples + 1) / 2.0
    target = total * ((k - flagged) / total + 1) / 2
    log_capital = np.zeros((draws, k.size))
    best = np.zeros((draws, k.size))
    total_seen = np.zeros(draws)
    mean_sum, variance_sum = (np.full(draws, 0.5), np.full(draws, 0.25))
    rejected = np.zeros((draws, k.size), dtype=bool)
    for t in range(n):
        left = total - t
        m = (target[None, :] - total_seen[:, None]) / left
        rejected |= m > 1 + 1e-12
        m = np.clip(m, 0.0, 1.0)
        plug_in = np.sqrt(2 * log_level / (n * variance_sum / (t + 1)))
        cap = BET_CAP / np.maximum(1.0 - m, 1e-12)
        bet = np.minimum(plug_in[:, None], cap)
        log_capital += np.log1p(-bet * (z[:, t, None] - m))
        np.maximum(best, log_capital, out=best)
        total_seen += z[:, t]
        mean_sum += z[:, t]
        mean = mean_sum / (t + 2)
        variance_sum += (z[:, t] - mean) ** 2
    rejected |= best >= log_level
    limits = np.empty(draws)
    for i in range(draws):
        kept = np.flatnonzero(~rejected[i])
        last = int(kept[-1]) if kept.size else -1
        limits[i] = total if last == k.size - 1 else k[last + 1] - 1
    return limits

def prediction_powered(total: int, included: int, flagged: int, both: int, n: int, draws: int, betting_draws: int, rng: np.random.Generator) -> dict[str, list]:
    cells = [both, included - both, flagged - both, total - included - flagged + both]
    counts = rng.multivariate_hypergeometric(cells, n, size=draws)
    out = {'ppi_normal': [], 'ppi_tuned': [], 'seen': []}
    for a, b, c, _ in counts.tolist():
        out['ppi_normal'].append(_normal_limit(total, flagged, a, b, c, n, False))
        out['ppi_tuned'].append(_normal_limit(total, flagged, a, b, c, n, True))
        out['seen'].append(a + b)
    samples = np.zeros((betting_draws, n), dtype=np.int8)
    for i in range(betting_draws):
        _, b, c, _ = counts[i]
        samples[i, :b], samples[i, b:b + c] = (1, -1)
        rng.shuffle(samples[i])
    limits = betting_limits(total, flagged, samples)
    out['ppi_betting'] = [max(float(v), s) for v, s in zip(limits, out['seen'])]
    return out

def summary(values: Sequence[float], truth: int) -> dict:
    count = len(values)
    share = sum((1 for v in values if v >= truth)) / count
    return {'mean': statistics.fmean(values), 'median': statistics.median(values), 'se': statistics.stdev(values) / math.sqrt(count), 'coverage': share, 'coverage_se': math.sqrt(share * (1 - share) / count), 'draws': count}

def compare(name: str, labels: Mapping[str, bool], stratum: Mapping[str, int], h: 'set[str]', rows: int, bounds: Bounds, draws: int=DRAWS, betting_draws: int=BETTING_DRAWS) -> dict:
    if set(labels) != set(stratum) or not h <= set(labels):
        raise ValueError('labels, strata and screen cover different records')
    total, included = (len(labels), sum(labels.values()))
    both = sum((1 for k in h if labels[k]))
    budget = min(total, len(h) + rows)
    with_screen = audit(outside(stratum, labels, h), rows, draws, generator(name, rows, 'with'), bounds, both)
    without = audit(outside(stratum, labels, set()), budget, draws, generator(name, rows, 'without'), bounds, 0)
    powered = prediction_powered(total, included, len(h), both, budget, draws, betting_draws, generator(name, rows, 'ppi'))
    limits = ('conservative', 'search', 'normal')

    def part(run: Mapping[str, list], names: Sequence[str]) -> dict:
        return {**{limit: summary(run[limit], included) for limit in names}, 'seen_mean': statistics.fmean(run['seen'])}
    difference = {}
    for limit in limits:
        gaps = [a - b for a, b in zip(with_screen[limit], without[limit])]
        difference[limit] = {'mean': statistics.fmean(gaps), 'se': statistics.stdev(gaps) / math.sqrt(len(gaps))}
    return {'random_rows': rows, 'labels': budget, 'with_screen': part(with_screen, limits), 'without_screen': part(without, limits), 'with_minus_without': difference, 'prediction_powered': part(powered, ('ppi_normal', 'ppi_tuned', 'ppi_betting'))}

def screens(decisions: Mapping[str, Mapping[str, 'str | None']], rank: Sequence[str]) -> dict:
    flagged = {model: {k for k, v in found.items() if v != 'exclude'} for model, found in decisions.items()}
    flagged['either model'] = set().union(*flagged.values())
    return {**flagged, **{f'words, size of {name}': set(rank[:len(h)]) for name, h in flagged.items()}}

def review(name: str, labels: Mapping[str, bool], records: Mapping[str, Mapping[str, str]], query: str, decisions: Mapping[str, Mapping[str, 'str | None']], draws: int=DRAWS, betting_draws: int=BETTING_DRAWS, rows: Sequence[int]=RANDOM_ROWS) -> dict:
    if any((set(found) != set(labels) for found in decisions.values())) or set(records) != set(labels):
        raise ValueError(f'{name}: decisions, records and labels cover different records')
    rank = bm25_rank(records, query)
    stratum = fifths(rank)
    bounds = Bounds()
    out = {'records': len(labels), 'included': sum(labels.values()), 'included_by_fifth': [k for _, k in outside(stratum, labels, set())], 'invalid_answers': {m: sum((1 for v in d.values() if v is None)) for m, d in decisions.items()}, 'screens': {}}
    for screen, h in screens(decisions, rank).items():
        out['screens'][screen] = {'size': len(h), 'included_in_h': sum((1 for k in h if labels[k])), 'audits': [compare(f'{name}|{screen}', labels, stratum, h, n, bounds, draws, betting_draws) for n in rows]}
    return out
