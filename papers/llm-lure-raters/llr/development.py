"""Summary of the development pass: validity gate, timing, repeat agreement, development kappa."""
from __future__ import annotations
import csv
import statistics
from collections import Counter
from pathlib import Path
from typing import Iterable, Mapping, Sequence
from .release import RELEASE_ROOT, conjunction
GATE = 0.95
HOURS_PER_MODEL = 24.0
_SHEETS = Path('papers') / 'lure-broadcast' / 'results' / 'annotation'
DEVELOPMENT_SHEETS = (_SHEETS / 'base_sample_blinded.csv', _SHEETS / 'base_sample_blinded_aw.csv')
LURE = 'lure'
NOT_LURE = (('legitimate', 'legit'), ('legit', 'legitimate'))
NANOSECONDS = 1000000000.0

def development_reference(release_root: Path=RELEASE_ROOT) -> dict[str, bool]:
    sheets = []
    for relative in DEVELOPMENT_SHEETS:
        with (release_root / relative).open(encoding='utf-8-sig', newline='') as handle:
            sheets.append({row['row_id']: row['label'].strip() for row in csv.DictReader(handle)})
    first, second = sheets
    if set(first) != set(second):
        raise ValueError('the two development sheets hold different rows')
    return reference_from_labels(first, second)

def reference_from_labels(first: Mapping[str, str], second: Mapping[str, str]) -> dict[str, bool]:
    reference = {}
    for row, label in first.items():
        pair = (label, second.get(row, ''))
        if pair == (LURE, LURE):
            reference[row] = True
        elif pair in NOT_LURE:
            reference[row] = False
    return reference

def cohen_kappa(pairs: Sequence[tuple[bool, bool]]) -> 'float | None':
    n = len(pairs)
    if n == 0:
        return None
    observed = sum((a == b for a, b in pairs)) / n
    p_first = sum((a for a, _ in pairs)) / n
    p_second = sum((b for _, b in pairs)) / n
    expected = p_first * p_second + (1 - p_first) * (1 - p_second)
    if expected == 1:
        return None
    return (observed - expected) / (1 - expected)

def _latest_answers(records: Iterable[dict]) -> dict[tuple[str, int], dict]:
    latest = {}
    for record in records:
        if record['status'] in ('ok', 'invalid'):
            latest[record['item_key'], record['repeat']] = record
    return latest

def summarise(records: Sequence[dict], reference: Mapping[str, bool], items: int, repeats: int) -> dict:
    models = {(r['model'], r['pass']) for r in records}
    if len(models) > 1:
        raise ValueError(f'records of more than one model or pass: {sorted(models)}')
    answers = _latest_answers(records)
    errors = sum((r['status'] == 'error' for r in records))
    first = [r for (key, repeat), r in answers.items() if repeat == 0]
    valid_first = sum((r['status'] == 'ok' for r in first))
    reasons = Counter((r['invalid_reason'] for r in answers.values() if r['status'] == 'invalid'))
    seconds = [max(0.0, r['seconds'] - (r['meta'].get('load_duration') or 0) / NANOSECONDS) for r in answers.values()]
    labels: dict[str, dict[int, 'bool | None']] = {}
    for (key, repeat), record in answers.items():
        label = conjunction(record['answers']) if record['status'] == 'ok' else None
        labels.setdefault(key, {})[repeat] = label
    complete = {key: by_repeat for key, by_repeat in labels.items() if len(by_repeat) == repeats and None not in by_repeat.values()}
    changed = sum((len(set(by_repeat.values())) > 1 for by_repeat in complete.values()))
    pairs = [(reference[key], labels[key][0]) for key in labels if key in reference and labels[key].get(0) is not None]
    resolved = [by_repeat[0] for by_repeat in labels.values() if by_repeat.get(0) is not None]
    mean_seconds = statistics.fmean(seconds) if seconds else None
    return {'episodes_designed': items * repeats, 'episodes_answered': len(answers), 'error_attempts': errors, 'repeat0_answered': len(first), 'repeat0_valid': valid_first, 'repeat0_valid_share': valid_first / len(first) if first else None, 'passes_gate': valid_first / len(first) >= GATE if len(first) == items else None, 'invalid_reasons': dict(sorted(reasons.items())), 'length_limit_stops': sum((1 for r in answers.values() if (r['meta'] or {}).get('done_reason') == 'length')), 'seconds_mean': mean_seconds, 'seconds_median': statistics.median(seconds) if seconds else None, 'seconds_p90': _quantile(seconds, 0.9), 'seconds_max': max(seconds) if seconds else None, 'lure_share_repeat0': sum(resolved) / len(resolved) if resolved else None, 'repeat_items_complete': len(complete), 'repeat_items_changed': changed, 'dev_kappa_pairs': len(pairs), 'dev_kappa': cohen_kappa(pairs)}

def _quantile(values: Sequence[float], q: float) -> 'float | None':
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]

def projected_hours(seconds_mean: 'float | None', requests: int) -> 'float | None':
    if seconds_mean is None:
        return None
    return seconds_mean * requests / 3600

def frame_readers(models: Mapping[str, Mapping], hours_per_model: float=HOURS_PER_MODEL) -> dict:
    gated = {m: s for m, s in models.items() if s['passes_gate']}
    if any((s['frame_hours'] is None for s in gated.values())):
        return {'decided': False, 'reason': 'a gated model has no timing'}
    readers = sorted((m for m, s in gated.items() if s['frame_hours'] <= hours_per_model))
    return {'decided': True, 'hours_per_model': hours_per_model, 'frame_readers': readers, 'sample_only': sorted((m for m in gated if m not in readers)), 'failed_gate': sorted((m for m in models if m not in gated)), 'total_hours': sum((gated[m]['frame_hours'] for m in readers))}
