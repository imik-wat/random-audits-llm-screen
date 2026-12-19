"""Post hoc analysis P18 (``docs/DEVIATIONS.md``): what smaller screens would have flagged."""
from __future__ import annotations
import itertools
import statistics
from typing import Mapping, Sequence
from .screen_votes import rebuilt_votes
NGRAMS = (1, 4)
MAX_ITERATIONS = 5000
NOTE = 'Post hoc analysis P18 (docs/DEVIATIONS.md), not a registered analysis. Contracts that only the classifier flags have no human label.'

def _spread(values: Sequence[int]) -> dict:
    return {'min': min(values), 'median': statistics.median(values), 'max': max(values)}

def subsets(band: Mapping[str, Mapping], weak: Mapping[str, Mapping], labels: Mapping) -> list[dict]:
    (rebuilt_votes(band), rebuilt_votes(weak))
    models = sorted(band)
    if models != sorted(weak):
        raise ValueError('the two bands have different models')
    flagged = {m: {k for k, v in band[m].items() if v is True} for m in models}
    weak_flagged = {m: {k for k, v in weak[m].items() if v is True} for m in models}
    missing = (set().union(*flagged.values()) | set(next(iter(weak.values())))) - set(labels)
    if missing:
        raise ValueError(f'{len(missing)} contracts have no human label')
    lures = {k for k, v in labels.items() if v is True}
    found_all = len(set().union(*flagged.values()) & lures)
    out = []
    for size in range(1, len(models) + 1):
        rows = []
        for chosen in itertools.combinations(models, size):
            h = set().union(*(flagged[m] for m in chosen))
            w = set().union(*(weak_flagged[m] for m in chosen))
            rows.append((chosen, len(h), len(h & lures), len(w & lures)))
        best = min((r for r in rows if r[2] == found_all), key=lambda r: (r[1], r[0]), default=None)
        out.append({'models': size, 'subsets': len(rows), 'contracts_flagged': _spread([r[1] for r in rows]), 'lures_found': _spread([r[2] for r in rows]), 'subsets_with_every_lure_found': sum((1 for r in rows if r[2] == found_all)), 'weak_lures_with_a_vote': _spread([r[3] for r in rows]), 'fewest_contracts_with_every_lure': None if best is None else {'models': list(best[0]), 'contracts_flagged': best[1]}})
    return out

def per_model(band: Mapping[str, Mapping], weak: Mapping[str, Mapping], labels: Mapping) -> dict:
    out = {}
    for model in sorted(band):
        h = [k for k, v in band[model].items() if v is True]
        w = [k for k, v in weak[model].items() if v is True]
        out[model] = {'contracts_flagged': len(h), 'lures_found': sum((1 for k in h if labels[k] is True)), 'weak_lures_with_a_vote': sum((1 for k in w if labels[k] is True))}
    return out

def document(name: str, symbol: str) -> str:
    return f'{name}\n{symbol}'

def train(texts: Sequence[str], labels: Sequence[bool]):
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    if len(set(labels)) != 2 or len(labels) != len(texts):
        raise ValueError('training needs both classes and one label per text')
    vectoriser = TfidfVectorizer(analyzer='char_wb', ngram_range=NGRAMS)
    model = LogisticRegression(class_weight='balanced', max_iter=MAX_ITERATIONS)
    model.fit(vectoriser.fit_transform(texts), [int(v) for v in labels])
    return lambda items: [float(v) for v in model.decision_function(vectoriser.transform(items))]

def classifier(texts: Mapping[str, str], published: Mapping, band: Sequence[str], weak: Sequence[str], labels: Mapping, flagged_by_panel: 'set[str]') -> dict:
    if set(published) & (set(band) | set(weak)):
        raise ValueError('a contract of the bands is a training row')
    rows = sorted((k for k, v in published.items() if v is not None))
    score = train([texts[k] for k in rows], [bool(published[k]) for k in rows])
    scores = dict(zip(sorted(band), score([texts[k] for k in sorted(band)])))
    order = sorted(scores, key=lambda k: (-scores[k], k))
    size = len(flagged_by_panel)
    screen = order[:size]
    cut = scores[screen[-1]]
    lures = sorted((k for k in flagged_by_panel if labels.get(k) is True))
    weak_scores = dict(zip(sorted(weak), score([texts[k] for k in sorted(weak)])))
    by_label = {name: [k for k in weak_scores if labels[k] is value] for name, value in (('lures', True), ('not_lures', False), ('unresolved', None))}
    return {'training_rows': len(rows), 'training_lures': sum((1 for k in rows if published[k])), 'band_contracts_ranked': len(order), 'screen_size': size, 'ranks_of_the_lures_found_by_the_panel': sorted((1 + sum((1 for v in scores.values() if v > scores[k])) for k in lures)), 'lures_of_the_panel_in_the_screen': sum((1 for k in lures if k in screen)), 'panel_contracts_in_the_screen': sum((1 for k in screen if k in flagged_by_panel)), 'screen_contracts_without_a_label': sum((1 for k in screen if k not in labels)), 'screen_contracts_labelled_no_lure': sum((1 for k in screen if labels.get(k) is False)), 'weak': {name: {'rows': len(keys), 'pass': sum((1 for k in keys if weak_scores[k] >= cut))} for name, keys in by_label.items()}}
