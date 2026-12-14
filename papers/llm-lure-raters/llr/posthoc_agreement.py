"""Model answers against human labels on the rows of the second round (post hoc, not registered)."""
from __future__ import annotations
from collections import Counter
from dataclasses import dataclass
from typing import Callable, Mapping, Sequence
from . import agreement as ag
from . import sample_analysis as sa
from .release import VOCABULARY
FIELDS, DERIVED, MEASURES = (sa.FIELDS, sa.DERIVED, sa.MEASURES)
FRAME_PASS = 'frame'
BASE_SEED = sa.BASE_SEED
REPLICATES = sa.REPLICATES
BOOTSTRAP_SEED = 20270121
CONFIDENCE = sa.CONFIDENCE
ROUND_RATERS = ('P1', 'P2', 'T')
PUBLISHED_RATERS = sa.RATERS
GROUPS = ('weak', 'random', 'model')
CHOSEN_WITHOUT_MODELS = ('weak', 'random')
PUBLISHED_BANDS = ('weak', 'none')
SETS = ('chosen_without_model_answers', 'all_rows', 'published_same_bands')
NOTE = 'analysis added after the registered analyses had been run; not a registered analysis. Definitions in llr/posthoc_agreement.py, committed before it was run.'
NO_ANSWER = 'no answer'
_LABEL_NAMES = {True: 'lure', False: 'not a lure', None: 'unresolved or no answer'}

@dataclass(frozen=True)
class Settings:
    replicates: int = REPLICATES
    seed: int = BOOTSTRAP_SEED
    confidence: float = CONFIDENCE

    def for_a1(self) -> sa.Settings:
        return sa.Settings(replicates=self.replicates, seed=self.seed, confidence=self.confidence)

def frame_episodes(records: Sequence[Mapping], model: str, model_digest: str, instrument: str, frame_keys: Sequence[str], wanted: Sequence[str], base_seed: int=BASE_SEED) -> sa.Episodes:
    known = set(frame_keys)
    missing_keys = [k for k in wanted if k not in known]
    if missing_keys:
        raise ValueError(f'{len(missing_keys)} wanted keys are not keys of the frame pass')
    keep = set(wanted)
    answers: dict = {}
    answered: set = set()
    statuses: Counter = Counter()
    attempts: Counter = Counter()
    for record in records:
        key, status = (record.get('item_key'), record.get('status'))
        expected = {'pass': FRAME_PASS, 'model': model, 'model_digest': model_digest, 'instrument_digest': instrument, 'repeat': 0, 'seed': base_seed, 'episode_id': f'{FRAME_PASS}|{model}|{key}|0'}
        wrong = [name for name, value in expected.items() if record.get(name) != value]
        if key not in known:
            wrong.append('item_key')
        if status not in ('ok', 'invalid', 'error'):
            wrong.append('status')
        if wrong:
            raise ValueError(f"{record.get('episode_id')}: {', '.join(wrong)} not as registered")
        attempts[key] += 1
        if status == 'error':
            if key in keep:
                statuses['error'] += 1
            continue
        if key in answered:
            raise ValueError(f"{record['episode_id']}: a second answer of one episode")
        answered.add(key)
        given = record.get('answers')
        if status == 'ok' and (not isinstance(given, Mapping) or any((given.get(f) not in VOCABULARY[f] for f in FIELDS))):
            raise ValueError(f"{record['episode_id']}: a valid answer outside the vocabulary")
        if key in keep:
            statuses[status] += 1
            answers[key, 0] = {f: given[f] for f in FIELDS} if status == 'ok' else None
    counts = {'rows': len(keep), 'valid': statuses['ok'], 'invalid': statuses['invalid'], 'error_attempts': statuses['error'], 'without_answer': sum((1 for k in keep if (k, 0) not in answers)), 'records_of_the_run': sum(attempts.values())}
    return sa.Episodes(answers, counts)

def rekeyed(run: sa.Episodes, contract_of: Mapping[str, str]) -> sa.Episodes:
    answers = {(row, 0): run.answers[key, 0] for row, key in contract_of.items() if (key, 0) in run.answers}
    return sa.Episodes(answers, dict(run.counts))

def categories(values: Mapping[str, object], rows: Sequence[str]) -> dict[str, int]:
    found = Counter((NO_ANSWER if values.get(r) is None else str(values[r]) for r in rows))
    return dict(sorted(found.items()))

def label_categories(values: Mapping[str, 'bool | None'], rows: Sequence[str]) -> dict[str, int]:
    found = Counter((_LABEL_NAMES[values.get(r)] for r in rows))
    return dict(sorted(found.items()))

def _restrict(values: Mapping[str, object], rows: Sequence[str]) -> dict:
    return {r: values.get(r) for r in rows}

def agreement_set(humans: Mapping[str, Mapping[str, Mapping[str, object]]], models: Mapping[str, Mapping[str, Mapping[str, object]]], strata: Mapping[str, Sequence[str]], settings: Settings, progress: Callable[[str], None]=lambda _: None) -> dict:
    rows = sorted((r for members in strata.values() for r in members))
    if len(set(rows)) != len(rows):
        raise ValueError('a row lies in two strata')
    a1 = settings.for_a1()
    human_values = {m: {rater: _restrict(v, rows) for rater, v in humans[m].items()} for m in MEASURES}
    reference = {m: sa.human_block(human_values[m], strata, a1) for m in MEASURES}
    out_models, counted = ({}, {m: {} for m in MEASURES})
    for m in MEASURES:
        for rater, values in human_values[m].items():
            counted[m][rater] = label_categories(values, rows) if m == DERIVED else categories(values, rows)
    for model in sorted(models):
        progress(model)
        values = {m: _restrict(models[model][m], rows) for m in MEASURES}
        out_models[model] = {m: sa.model_block(values[m], human_values[m], reference[m], strata, a1) for m in MEASURES}
        for m in MEASURES:
            counted[m][model] = label_categories(values[m], rows) if m == DERIVED else categories(values[m], rows)
    return {'rows': len(rows), 'strata': {str(k): len(v) for k, v in sorted(strata.items())}, 'humans': reference, 'models': out_models, 'categories': counted}

def lure_labels_on_nonlures(model: Mapping[str, 'bool | None'], reference: Mapping[str, 'bool | None'], rows: Sequence[str], without_answer: set, confidence: float=CONFIDENCE) -> dict:
    found = ag.error_rate(model, reference, rows, False, {r: 1.0 for r in rows}, confidence)
    found.pop('weighted_rate')
    found['interval'] = list(found['interval']) if found['interval'] else None
    found['model_without_answer'] = sum((1 for r in rows if reference.get(r) is False and r in without_answer))
    return found

def _groups(key_rows: Sequence[Mapping[str, str]]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {g: [] for g in GROUPS}
    for row in key_rows:
        if row['group'] not in out:
            raise ValueError(f"row {row['row_id']}: unknown group {row['group']!r}")
        out[row['group']].append(row['row_id'])
    if len({r['row_id'] for r in key_rows}) != len(key_rows):
        raise ValueError('a row identifier occurs twice in the key')
    return {g: sorted(rows) for g, rows in out.items()}

def analyse(key_rows: Sequence[Mapping[str, str]], round_sheets: Mapping[str, Mapping[str, Mapping[str, str]]], round_reference: Mapping[str, 'bool | None'], frame_runs: Mapping[str, sa.Episodes], published_rows_by_band: Mapping[str, Sequence[str]], published_strata: Mapping[tuple, Sequence[str]], published_sheets: Mapping[str, Mapping[str, Mapping[str, str]]], published_reference: Mapping[str, 'bool | None'], sample_runs: Mapping[str, sa.Episodes], panel: Sequence[str], settings: Settings=Settings(), progress: Callable[[str], None]=lambda _: None) -> dict:
    if set(round_sheets) != set(ROUND_RATERS) or set(published_sheets) != set(PUBLISHED_RATERS):
        raise ValueError('the raters of a set are not those of the definitions')
    missing = [m for m in panel if m not in frame_runs or m not in sample_runs]
    if missing:
        raise ValueError(f'panel models without both runs: {missing}')
    groups = _groups(key_rows)
    round_rows = sorted((r['row_id'] for r in key_rows))
    if any((set(sheet) != set(round_rows) for sheet in round_sheets.values())):
        raise ValueError('a sheet of the round does not cover the rows of the key')
    if set(round_reference) != set(round_rows):
        raise ValueError('the reading of the round does not cover the rows of the key')
    published_rows = sorted((r for band in PUBLISHED_BANDS for r in published_rows_by_band[band]))
    if sorted((r for rows in published_strata.values() for r in rows)) != published_rows:
        raise ValueError('the published strata do not hold exactly the published rows given')
    contract_of = {r['row_id']: r['contract'] for r in key_rows}
    round_humans = sa.human_values(round_sheets, round_rows)
    published_humans = sa.human_values(published_sheets, published_rows)
    round_models, published_models, without = ({}, {}, {})
    for model in sorted(panel):
        run = rekeyed(frame_runs[model], contract_of)
        round_models[model] = sa.model_values(run, round_rows)
        published_models[model] = sa.model_values(sample_runs[model], published_rows)
        without[model] = {'round': {r for r in round_rows if (r, 0) not in run.answers}, 'published': {r for r in published_rows if (r, 0) not in sample_runs[model].answers}}
    chosen = {g: groups[g] for g in CHOSEN_WITHOUT_MODELS}
    every = {g: rows for g, rows in groups.items() if rows}
    x1 = {}
    for name, humans, models, strata in (('chosen_without_model_answers', round_humans, round_models, chosen), ('all_rows', round_humans, round_models, every), ('published_same_bands', published_humans, published_models, published_strata)):
        progress(name)
        x1[name] = agreement_set(humans, models, strata, settings, progress=lambda m, n=name: progress(f'  {n}: {m}'))
    round_sets = {**{g: groups[g] for g in CHOSEN_WITHOUT_MODELS}, 'chosen_without_model_answers': sorted((r for g in CHOSEN_WITHOUT_MODELS for r in groups[g]))}
    published_sets = {**{band: sorted(published_rows_by_band[band]) for band in PUBLISHED_BANDS}, 'both': published_rows}
    x2 = {'round': {}, 'published_same_bands': {}}
    for model in sorted(panel):
        x2['round'][model] = {name: lure_labels_on_nonlures(round_models[model][DERIVED], round_reference, rows, without[model]['round'], settings.confidence) for name, rows in round_sets.items()}
        x2['published_same_bands'][model] = {name: lure_labels_on_nonlures(published_models[model][DERIVED], published_reference, rows, without[model]['published'], settings.confidence) for name, rows in published_sets.items()}

    def reference_counts(reference, sets):
        return {name: label_categories(reference, rows) for name, rows in sets.items()}
    return {'note': NOTE, 'settings': {'bootstrap_replicates': settings.replicates, 'bootstrap_seed': settings.seed, 'confidence': settings.confidence, 'frame_pass_repeat': 0, 'published_label_of_record_repeat': 0}, 'rows': {'round': len(round_rows), 'round_by_group': {g: len(rows) for g, rows in groups.items()}, 'published_same_bands': len(published_rows), 'published_by_band': {b: len(published_rows_by_band[b]) for b in PUBLISHED_BANDS}}, 'references': {'round_tiebreaker_reading': reference_counts(round_reference, round_sets), 'published_tiebreaker': reference_counts(published_reference, published_sets)}, 'frame_runs': {m: frame_runs[m].counts for m in sorted(panel)}, 'x1': x1, 'x2': x2, 'panel': sorted(panel), 'raters': {'round': list(ROUND_RATERS), 'published': list(PUBLISHED_RATERS)}}
