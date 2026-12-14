"""Shared statistical estimators: promoted out of one-off scripts, plus the formal model's bounds."""
from __future__ import annotations
import math
from collections.abc import Sequence
from typing import Any, Callable
import numpy as np
Z_95 = 1.96
WEIGHT_SUM_TOL = 1e-06

def wilson(k: int, n: int, z: float=Z_95) -> tuple[float, float]:
    if n <= 0:
        raise ValueError(f'wilson: n must be > 0, got {n} (no trials => no interval, not (0, 0))')
    if not 0 <= k <= n:
        raise ValueError(f'wilson: need 0 <= k <= n, got k={k}, n={n}')
    if z <= 0:
        raise ValueError(f'wilson: z must be > 0, got {z}')
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * (p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5 / d
    return (max(0.0, c - h), min(1.0, c + h))

def gini(values: Sequence[float] | np.ndarray) -> float:
    x = np.asarray(values, dtype=float)
    if x.ndim != 1:
        raise ValueError(f'gini: expected a 1-D sequence, got shape {x.shape}')
    if x.size == 0:
        raise ValueError("gini: undefined for an empty distribution (0.0 would read as 'equal')")
    if not np.all(np.isfinite(x)):
        raise ValueError('gini: input contains NaN or inf')
    if np.any(x < 0):
        raise ValueError(f'gini: negative values are not admissible (min={x.min()})')
    x = np.sort(x)
    n = x.size
    total = x.sum()
    if total == 0:
        return 0.0
    return float((2 * np.arange(1, n + 1) - n - 1).dot(x) / (n * total))

def oof_predictions(make_model: Callable[[], Any], X: np.ndarray, y: np.ndarray, groups: np.ndarray, scale: bool=False, k: int=5, seed: int=42) -> tuple[np.ndarray, np.ndarray]:
    from sklearn.model_selection import GroupKFold
    from sklearn.preprocessing import StandardScaler
    X = np.asarray(X)
    y = np.asarray(y)
    groups = np.asarray(groups)
    if X.ndim != 2:
        raise ValueError(f'oof_predictions: X must be 2-D, got shape {X.shape}')
    if not len(X) == len(y) == len(groups):
        raise ValueError(f'oof_predictions: length mismatch X={len(X)}, y={len(y)}, groups={len(groups)}')
    if len(y) == 0:
        raise ValueError('oof_predictions: no rows to predict')
    if k < 2:
        raise ValueError(f'oof_predictions: k must be >= 2, got {k}')
    pred = np.zeros(len(y), dtype=y.dtype)
    proba = np.zeros(len(y), dtype=float)
    filled = np.zeros(len(y), dtype=bool)
    for tr, te in GroupKFold(n_splits=k).split(X, y, groups):
        Xtr, Xte = (X[tr], X[te])
        if scale:
            sc = StandardScaler().fit(Xtr)
            Xtr, Xte = (sc.transform(Xtr), sc.transform(Xte))
        m = make_model()
        if not hasattr(m, 'predict_proba'):
            raise ValueError(f'oof_predictions: {type(m).__name__} has no predict_proba; a hard-label-only estimator cannot supply the probabilities the callers score PR-AUC from')
        m.fit(Xtr, y[tr])
        pred[te] = m.predict(Xte)
        proba[te] = m.predict_proba(Xte)[:, 1]
        filled[te] = True
    if not filled.all():
        raise ValueError(f'oof_predictions: {int((~filled).sum())} of {len(y)} rows were never held out; the fold cover is incomplete and the returned array is not out-of-fold')
    return (pred, proba)

def bootstrap_f1(y_true: Sequence[int] | np.ndarray, y_pred: Sequence[int] | np.ndarray, n: int=1000, seed: int=42) -> tuple[float, float]:
    yt = np.asarray(y_true)
    yp = np.asarray(y_pred)
    if yt.shape != yp.shape or yt.ndim != 1:
        raise ValueError(f'bootstrap_f1: need equal-length 1-D arrays, got {yt.shape} and {yp.shape}')
    if yt.size == 0:
        raise ValueError('bootstrap_f1: no rows')
    if n < 2:
        raise ValueError(f'bootstrap_f1: need at least 2 replicates, got {n}')
    for name, arr in (('y_true', yt), ('y_pred', yp)):
        bad = np.setdiff1d(np.unique(arr), np.array([0, 1]))
        if bad.size:
            raise ValueError(f'bootstrap_f1: {name} must be 0/1, found {bad.tolist()}')
    rng = np.random.RandomState(seed)
    idx = np.arange(yt.size)
    f1s = np.empty(n, dtype=float)
    for i in range(n):
        s = rng.choice(idx, idx.size, replace=True)
        f1s[i] = f1_binary(yt[s], yp[s])
    lo, hi = np.percentile(f1s, [2.5, 97.5])
    return (float(lo), float(hi))

def mcnemar(y_true: Sequence[Any] | np.ndarray, pred_a: Sequence[Any] | np.ndarray, pred_b: Sequence[Any] | np.ndarray) -> tuple[float, float]:
    from scipy.stats import binomtest
    yt = np.asarray(y_true)
    pa = np.asarray(pred_a)
    pb = np.asarray(pred_b)
    if not yt.shape == pa.shape == pb.shape or yt.ndim != 1:
        raise ValueError(f'mcnemar: need three equal-length 1-D arrays, got {yt.shape}, {pa.shape}, {pb.shape}')
    if yt.size == 0:
        raise ValueError('mcnemar: no rows')
    n01 = int(np.sum((pa != yt) & (pb == yt)))
    n10 = int(np.sum((pa == yt) & (pb != yt)))
    stat = float(min(n01, n10))
    p = binomtest(min(n01, n10), n01 + n10, 0.5).pvalue if n01 + n10 else 1.0
    return (stat, float(p))

def rule_of_three(n: int, conf: float=0.95) -> float:
    if n <= 0:
        raise ValueError(f'rule_of_three: n must be > 0, got {n} (zero trials bound nothing)')
    if not 0.0 < conf < 1.0:
        raise ValueError(f'rule_of_three: conf must be in (0, 1), got {conf}')
    return 1.0 - (1.0 - conf) ** (1.0 / n)

def stratified_exact_upper_bound(strata: Sequence[tuple[int, int, int]], conf: float=0.95) -> tuple[int, float, tuple[int, ...]]:
    from scipy.stats import hypergeom
    if not strata:
        raise ValueError('stratified_exact_upper_bound: no strata given; an empty design bounds nothing and returning 0 would assert certainty')
    if not 0.0 < conf < 1.0:
        raise ValueError(f'stratified_exact_upper_bound: conf must be in (0, 1), got {conf}')
    for i, (big_m, m, x) in enumerate(strata):
        if big_m <= 0:
            raise ValueError(f'stratified_exact_upper_bound: stratum {i} has M_h={big_m}; a stratum must contain at least one unit')
        if not 0 <= m <= big_m:
            raise ValueError(f'stratified_exact_upper_bound: stratum {i} has m_h={m} outside [0, {big_m}]; a sample cannot exceed its stratum')
        if not 0 <= x <= m:
            raise ValueError(f'stratified_exact_upper_bound: stratum {i} observed x_h={x} outside [0, {m}]; more events than units drawn is impossible')
    alpha = 1.0 - conf
    t_obs = sum((x for _, _, x in strata))
    pmfs: list[list[tuple[int, np.ndarray]]] = []
    for big_m, m, x in strata:
        k_max = big_m - m + x
        pmfs.append([(k, np.asarray(hypergeom.pmf(np.arange(t_obs + 1), big_m, k, m), dtype=float)) for k in range(x, k_max + 1)])

    def _cdf(pmf: np.ndarray) -> float:
        return float(pmf.sum())
    front: dict[int, list[np.ndarray]] = {0: [np.eye(1, t_obs + 1, 0, dtype=float)[0]]}
    for table in pmfs:
        nxt: dict[int, list[np.ndarray]] = {}
        for k_cum, states in front.items():
            for pmf in states:
                for k, add in table:
                    conv = np.convolve(pmf, add)[:t_obs + 1]
                    if float(conv.sum()) <= alpha:
                        continue
                    bucket = nxt.setdefault(k_cum + k, [])
                    cum = np.cumsum(conv)
                    keep = True
                    for j in range(len(bucket) - 1, -1, -1):
                        other = np.cumsum(bucket[j])
                        if np.all(other >= cum - 1e-18):
                            keep = False
                            break
                        if np.all(cum >= other - 1e-18):
                            bucket.pop(j)
                    if keep:
                        bucket.append(conv)
        front = nxt
    feasible = [k for k, states in front.items() if any((_cdf(s) > alpha for s in states))]
    if not feasible:
        raise ValueError('stratified_exact_upper_bound: no admissible allocation; the observed outcome is impossible under every hypothesis, which cannot happen')
    best_total = max(feasible)
    alloc = _recover_allocation(pmfs, best_total, t_obs, alpha)
    return (best_total, best_total / sum((big_m for big_m, _, _ in strata)), alloc)

def _recover_allocation(pmfs, target: int, t_obs: int, alpha: float) -> tuple[int, ...]:
    n = len(pmfs)
    suffix_min = [0] * (n + 1)
    suffix_max = [0] * (n + 1)
    for i in range(n - 1, -1, -1):
        suffix_min[i] = suffix_min[i + 1] + pmfs[i][0][0]
        suffix_max[i] = suffix_max[i + 1] + pmfs[i][-1][0]
    out: list[int] | None = None

    def walk(i: int, remaining: int, pmf: np.ndarray, acc: list[int]) -> bool:
        nonlocal out
        if remaining < suffix_min[i] or remaining > suffix_max[i]:
            return False
        if i == n:
            if remaining == 0 and float(pmf.sum()) > alpha:
                out = list(acc)
                return True
            return False
        for k, add in reversed(pmfs[i]):
            if k > remaining:
                continue
            conv = np.convolve(pmf, add)[:t_obs + 1]
            if float(conv.sum()) <= alpha:
                continue
            if walk(i + 1, remaining - k, conv, acc + [k]):
                return True
        return False
    walk(0, target, np.eye(1, t_obs + 1, 0, dtype=float)[0], [])
    if out is None:
        raise ValueError('stratified_exact_upper_bound: the bound was attained but no allocation reproduces it; the dominance pruning and the search disagree')
    return tuple(out)

def stratified_proportion(strata: Sequence[tuple[float, int, int, int]]) -> tuple[float, float]:
    if len(strata) == 0:
        raise ValueError('stratified_proportion: no strata')
    w_sum = 0.0
    p_hat = 0.0
    var = 0.0
    for h, row in enumerate(strata):
        if len(row) != 4:
            raise ValueError(f'stratified_proportion: stratum {h} has {len(row)} fields, expected 4 (W_h, k_h, n_h, N_h)')
        w, k, n, big_n = (float(row[0]), int(row[1]), int(row[2]), int(row[3]))
        if w < 0:
            raise ValueError(f'stratified_proportion: stratum {h} has negative weight {w}')
        if n <= 0:
            raise ValueError(f'stratified_proportion: stratum {h} has n_h={n}; nothing was sampled')
        if big_n < n:
            raise ValueError(f'stratified_proportion: stratum {h} sampled n_h={n} from N_h={big_n} rows')
        if not 0 <= k <= n:
            raise ValueError(f'stratified_proportion: stratum {h} has k_h={k} outside [0, {n}]')
        p = k / n
        w_sum += w
        p_hat += w * p
        var += w * w * p * (1.0 - p) / n * (1.0 - n / big_n)
    if abs(w_sum - 1.0) > WEIGHT_SUM_TOL:
        raise ValueError(f'stratified_proportion: weights sum to {w_sum!r}, not 1 (tolerance {WEIGHT_SUM_TOL}); a missing stratum biases p_hat')
    return (float(p_hat), float(math.sqrt(var)))

def expected_jaccard(k1: int, k2: int, n_pool: int) -> float:
    if k1 < 0 or k2 < 0:
        raise ValueError(f'expected_jaccard: sample sizes must be >= 0, got {k1}, {k2}')
    if n_pool <= 0:
        raise ValueError(f'expected_jaccard: n_pool must be > 0, got {n_pool}')
    if n_pool < max(k1, k2):
        raise ValueError(f'expected_jaccard: n_pool={n_pool} is smaller than the largest sample ({max(k1, k2)}); the samples and the pool come from inconsistent frames')
    if k1 + k2 == 0:
        raise ValueError('expected_jaccard: both samples are empty; Jaccard is undefined (0/0)')
    return float(k1 * k2) / (float(n_pool) * float(k1 + k2))

def f1_binary(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    tp = int(np.sum((y_true == 1) & (y_pred == 1)))
    fp = int(np.sum((y_true == 0) & (y_pred == 1)))
    fn = int(np.sum((y_true == 1) & (y_pred == 0)))
    denom = 2 * tp + fp + fn
    return 2.0 * tp / denom if denom else 0.0

def cohen_kappa(a: Sequence[object], b: Sequence[object], n_boot: int=2000, seed: int=42) -> tuple[float, float, float, float]:
    import random as _random
    if len(a) != len(b):
        raise ValueError(f'raters disagree in length: {len(a)} vs {len(b)}')
    n = len(a)
    if n < 2:
        raise ValueError('need at least 2 items for kappa')

    def _k(idx: Sequence[int]) -> float | None:
        m = len(idx)
        agree = sum((1 for i in idx if a[i] == b[i]))
        po = agree / m
        ca: dict[object, int] = {}
        cb: dict[object, int] = {}
        for i in idx:
            ca[a[i]] = ca.get(a[i], 0) + 1
            cb[b[i]] = cb.get(b[i], 0) + 1
        pe = sum((ca.get(k, 0) / m * (cb.get(k, 0) / m) for k in set(ca) | set(cb)))
        if pe >= 1.0:
            return None
        return (po - pe) / (1.0 - pe)
    full = list(range(n))
    k = _k(full)
    if k is None:
        raise ValueError('expected agreement is 1.0, so kappa is undefined: both raters used a single class. Reporting 1.0 here would claim reliability the sample cannot demonstrate.')
    rng = _random.Random(seed)
    boots = []
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in range(n)]
        v = _k(idx)
        if v is not None:
            boots.append(v)
    boots.sort()
    lo = boots[int(0.025 * (len(boots) - 1))] if boots else float('nan')
    hi = boots[int(0.975 * (len(boots) - 1))] if boots else float('nan')
    agree = sum((1 for i in full if a[i] == b[i])) / n
    return (k, lo, hi, agree)

def fleiss_kappa(ratings: list[list[str]]) -> tuple[float, float, float]:
    if not ratings:
        raise ValueError('no subjects')
    n = len(ratings[0])
    if n < 2 or any((len(r) != n for r in ratings)):
        raise ValueError('every subject needs the same number of ratings, at least two')
    cats = sorted({c for r in ratings for c in r}, key=str)
    counts = [[r.count(c) for c in cats] for r in ratings]
    big_n = len(ratings)
    p_bar = sum(((sum((x * x for x in row)) - n) / (n * (n - 1)) for row in counts)) / big_n
    p_e = sum(((sum((row[j] for row in counts)) / (big_n * n)) ** 2 for j in range(len(cats))))
    kappa = float('nan') if p_e == 1 else (p_bar - p_e) / (1 - p_e)
    return (kappa, p_bar, p_e)

def stratified_bootstrap_ci(strata: Sequence[tuple[int, Sequence]], statistic, n_boot: int=5000, seed: int=42, conf: float=0.95) -> tuple[float, float, float]:
    if not strata:
        raise ValueError('no strata supplied')
    for Nh, obs in strata:
        if len(obs) == 0:
            raise ValueError('a stratum has no observations; it has no sampling distribution')
        if len(obs) > Nh:
            raise ValueError(f'n_h={len(obs)} exceeds N_h={Nh}; sample and population table disagree')
    point = statistic([(Nh, list(obs)) for Nh, obs in strata])
    rng = np.random.default_rng(seed)
    base = []
    for Nh, obs in strata:
        obs = list(obs)
        nh = len(obs)
        base.append((Nh, nh, obs, Nh // nh, Nh % nh))
    reps: list[float] = []
    for _ in range(n_boot):
        drawn = []
        for Nh, nh, obs, reps_each, remainder in base:
            pop = obs * reps_each
            if remainder:
                extra = rng.choice(nh, size=remainder, replace=False)
                pop = pop + [obs[j] for j in extra]
            idx = rng.choice(Nh, size=nh, replace=False)
            drawn.append((Nh, [pop[j] for j in idx]))
        v = statistic(drawn)
        if v is not None and (not (isinstance(v, float) and math.isnan(v))):
            reps.append(float(v))
    if len(reps) < 0.02 * n_boot:
        return (point if point is not None else float('nan'), float('nan'), float('nan'))
    a = (1.0 - conf) / 2.0
    return (point if point is not None else float('nan'), float(np.quantile(reps, a)), float(np.quantile(reps, 1.0 - a)))
