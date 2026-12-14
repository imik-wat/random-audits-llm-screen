"""Registered analyses A1 to A3 on the published sample (registration, section 5): assembly."""
from __future__ import annotations
from collections import Counter
from dataclasses import dataclass, field
from typing import Callable, Mapping, Sequence
from . import agreement as ag
from .release import BANDS, VOCABULARY, Design, conjunction
FIELDS = ('destination', 'call_to_action', 'purpose')
DERIVED = 'derived'
MEASURES = (*FIELDS, DERIVED)
PASS = 'sample'
REPEATS = 5
BASE_SEED = 20270105
REPLICATES = 5000
BOOTSTRAP_SEED = 20270120
CONFIDENCE = 0.95
MISSING = 'missing'
NOT_REPRODUCIBLE = frozenset({'gemma4:31b', 'gpt-oss:20b', 'nemotron-3.5-lightning:30b', 'qwen3.8:27b'})
CLASS_SEED = 'effect of the seed'
CLASS_RUNS = 'change between runs'
RATERS = ('R1', 'R2', 'R3')
A2_RATES = (('false_positive_rate_unflagged', 'none', False), ('sensitivity_flagged', 'strong', True), ('sensitivity_weak', 'weak', True))
REFERENCES = (('tiebreaker', 'adjudicated'), ('pair', 'agreed'))
NOTE = 'Registered analyses A1 to A3 (registration section 5) on the 408 published rows. Points the registration left open are settled in llr/sample_analysis.py and recorded as S3 in docs/DEVIATIONS.md. No ranking of models is claimed.'
if {band for _, band, _ in A2_RATES} != set(BANDS):
    raise ImportError('A2 must cover every band of the published design')

@dataclass(frozen=True)
class Settings:
    replicates: int = REPLICATES
    seed: int = BOOTSTRAP_SEED
    confidence: float = CONFIDENCE

@dataclass(frozen=True)
class Episodes:
    answers: dict = field(default_factory=dict)
    counts: dict = field(default_factory=dict)

def episodes(records: Sequence[Mapping], model: str, model_digest: str, instrument: str, rows: Sequence[str], repeats: int=REPEATS, base_seed: int=BASE_SEED) -> Episodes:
    known = set(rows)
    answers: dict = {}
    attempts: Counter = Counter()
    statuses: Counter = Counter()
    for record in records:
        key, repeat, status = (record['item_key'], record['repeat'], record['status'])
        expected = {'pass': PASS, 'model': model, 'model_digest': model_digest, 'instrument_digest': instrument}
        wrong = [name for name, value in expected.items() if record.get(name) != value]
        if key not in known:
            wrong.append('item_key')
        if not isinstance(repeat, int) or not 0 <= repeat < repeats:
            wrong.append('repeat')
        elif record.get('seed') != base_seed + repeat:
            wrong.append('seed')
        if record.get('episode_id') != f'{PASS}|{model}|{key}|{repeat}':
            wrong.append('episode_id')
        if status not in ('ok', 'invalid', 'error'):
            wrong.append('status')
        if wrong:
            raise ValueError(f"{record.get('episode_id')}: {', '.join(wrong)} not as registered")
        attempts[key, repeat] += 1
        statuses[status] += 1
        if status == 'error':
            continue
        if (key, repeat) in answers:
            raise ValueError(f"{record['episode_id']}: a second answer of one episode")
        if status == 'ok':
            given = record.get('answers')
            if not isinstance(given, Mapping) or any((given.get(f) not in VOCABULARY[f] for f in FIELDS)):
                raise ValueError(f"{record['episode_id']}: a valid answer outside the vocabulary")
            answers[key, repeat] = {f: given[f] for f in FIELDS}
        else:
            answers[key, repeat] = None
    wanted = [(row, r) for row in sorted(known) for r in range(repeats)]
    first = [(row, 0) for row in sorted(known)]
    counts = {'episodes': len(wanted), 'records': sum(attempts.values()), 'valid': statuses['ok'], 'invalid': statuses['invalid'], 'error_attempts': statuses['error'], 'episodes_never_requested': sum((1 for e in wanted if e not in attempts)), 'episodes_without_answer': sum((1 for e in wanted if e not in answers)), 'episodes_with_more_than_one_attempt': sum((1 for v in attempts.values() if v > 1)), 'most_attempts': max(attempts.values(), default=0), 'invalid_at_repeat_0': sum((1 for e in first if e in answers and answers[e] is None)), 'without_answer_at_repeat_0': sum((1 for e in first if e not in answers)), 'invalid_by_repeat': [sum((1 for row in known if (row, r) in answers and answers[row, r] is None)) for r in range(repeats)]}
    return Episodes(answers, counts)

def model_values(run: Episodes, rows: Sequence[str]) -> dict:
    out: dict = {measure: {} for measure in MEASURES}
    for row in rows:
        given = run.answers.get((row, 0))
        for name in FIELDS:
            out[name][row] = given[name] if given else None
        out[DERIVED][row] = conjunction(given) if given else None
    return out

def human_values(sheets: Mapping[str, Mapping[str, Mapping[str, str]]], rows: Sequence[str]) -> dict:
    out: dict = {measure: {rater: {} for rater in sheets} for measure in MEASURES}
    for rater, sheet in sheets.items():
        for row in rows:
            for name in FIELDS:
                out[name][rater][row] = sheet[row][name]
            out[DERIVED][rater][row] = conjunction(sheet[row])
    return out

def repeat_labels(run: Episodes, rows: Sequence[str], repeats: int=REPEATS) -> dict:
    out = {}
    for row in rows:
        labels = []
        for r in range(repeats):
            if (row, r) not in run.answers:
                labels.append(MISSING)
            else:
                given = run.answers[row, r]
                labels.append(conjunction(given) if given else None)
        out[row] = labels
    return out

def _interval(strata: Mapping, statistic: Callable[[list[str]], 'float | None'], settings: Settings) -> 'list[float] | None':
    found = ag.stratified_bootstrap(strata, statistic, settings.replicates, settings.seed, settings.confidence)
    return list(found) if found is not None else None

def _pair_kappa(first: Mapping, second: Mapping) -> Callable[[list[str]], 'float | None']:
    return lambda sample: ag.cohen_kappa(ag.paired(first, second, sample))

def human_block(values: Mapping[str, Mapping[str, object]], strata: Mapping, settings: Settings) -> dict:
    found = ag.human_range(values)
    pairs = {}
    for name, kappa in found['pairs'].items():
        a, b = name.split('~')
        pairs[name] = {'kappa': kappa, 'rows': len(ag.paired(values[a], values[b])), 'interval': _interval(strata, _pair_kappa(values[a], values[b]), settings)}
    defined = sorted(((v['kappa'], name) for name, v in pairs.items() if v['kappa'] is not None))
    return {'pairs': pairs, 'lowest': found['lowest'], 'highest': found['highest'], 'lowest_pair': defined[0][1] if defined else None}

def model_block(model: Mapping[str, object], humans: Mapping[str, Mapping[str, object]], reference: Mapping, strata: Mapping, settings: Settings) -> dict:
    per_rater = {rater: {'kappa': ag.cohen_kappa(ag.paired(model, humans[rater])), 'rows': len(ag.paired(model, humans[rater]))} for rater in sorted(humans)}
    mean = ag.model_vs_humans(model, humans)
    lowest_pair = reference['lowest_pair']
    out = {'per_rater': per_rater, 'mean_kappa': mean, 'mean_interval': _interval(strata, lambda s: ag.model_vs_humans(model, humans, s), settings), 'reading': ag.a1_reading(mean, reference['lowest']), 'difference_from_lowest_pair': None, 'difference_interval': None}
    if lowest_pair is None:
        return out
    a, b = lowest_pair.split('~')
    lowest = _pair_kappa(humans[a], humans[b])

    def difference(sample: list[str]) -> 'float | None':
        m, h = (ag.model_vs_humans(model, humans, sample), lowest(sample))
        return None if m is None or h is None else m - h
    if mean is not None and reference['lowest'] is not None:
        out['difference_from_lowest_pair'] = mean - reference['lowest']
    out['difference_interval'] = _interval(strata, difference, settings)
    return out

def reference_counts(design: Design, references: Mapping[str, Mapping[str, 'bool | None']]) -> dict:
    out = {}
    for name, labels in references.items():
        out[name] = {}
        for band in BANDS:
            rows = [r for r, row in design.rows.items() if row.band == band]
            out[name][band] = {'rows': len(rows), 'lure': sum((1 for r in rows if labels[r] is True)), 'not_lure': sum((1 for r in rows if labels[r] is False)), 'unresolved': sum((1 for r in rows if labels[r] is None))}
    return out

def a2(labels: Mapping[str, 'bool | None'], without_answer: set, references: Mapping[str, Mapping[str, 'bool | None']], design: Design, weights: Mapping[str, float], confidence: float=CONFIDENCE) -> dict:
    out = {}
    for name, labels_of_reference in references.items():
        out[name] = {}
        for rate, band, value in A2_RATES:
            rows = sorted((r for r, row in design.rows.items() if row.band == band))
            found = ag.error_rate(labels, labels_of_reference, rows, value, weights, confidence)
            found['interval'] = list(found['interval']) if found['interval'] else None
            found['model_without_answer'] = sum((1 for r in rows if labels_of_reference.get(r) is value and r in without_answer))
            out[name][rate] = found
    return out

def analyse(design: Design, sheets: Mapping[str, Mapping[str, Mapping[str, str]]], roles: Mapping[str, object], references: Mapping[str, Mapping[str, 'bool | None']], runs: Mapping[str, Episodes], panel: Sequence[str], settings: Settings=Settings(), progress: Callable[[str], None]=lambda _: None) -> dict:
    rows = sorted(design.rows)
    missing_panel = [m for m in panel if m not in runs]
    if missing_panel:
        raise ValueError(f'panel models without a run: {missing_panel}')
    first, second = roles['pair']
    named = dict(zip(RATERS, (first, second, roles['adjudicator'])))
    humans = human_values({name: sheets[release_id] for name, release_id in named.items()}, rows)
    strata: dict = {}
    for row in rows:
        strata.setdefault(design.stratum_of(row), []).append(row)
    references_named = {name: references[source] for name, source in REFERENCES}
    weights = ag.design_weights({r: design.stratum_of(r) for r in rows}, design.population)
    progress('human raters')
    human = {measure: human_block(humans[measure], strata, settings) for measure in MEASURES}
    models = {}
    for model in sorted(runs):
        progress(model)
        run = runs[model]
        if run.counts.get('episodes') != len(rows) * REPEATS:
            raise ValueError(f'{model}: the run does not cover the {len(rows)} rows')
        values = model_values(run, rows)
        without_answer = {row for row in rows if (row, 0) not in run.answers}
        models[model] = {'panel': model in panel, 'a3_class': CLASS_RUNS if model in NOT_REPRODUCIBLE else CLASS_SEED, 'episodes': run.counts, 'a1': {measure: model_block(values[measure], humans[measure], human[measure], strata, settings) for measure in MEASURES}, 'a2': a2(values[DERIVED], without_answer, references_named, design, weights, settings.confidence), 'a3': ag.stability(repeat_labels(run, rows), REPEATS)}
    return {'note': NOTE, 'settings': {'bootstrap_replicates': settings.replicates, 'bootstrap_seed': settings.seed, 'confidence': settings.confidence, 'repeats': REPEATS, 'base_seed': BASE_SEED, 'label_of_record_repeat': 0}, 'sample': {'rows': len(rows), 'strata': len(strata), 'rows_by_band': {band: sum((1 for r in rows if design.rows[r].band == band)) for band in BANDS}}, 'raters': list(RATERS), 'references': reference_counts(design, references_named), 'humans': human, 'models': models, 'panel': sorted(panel)}
