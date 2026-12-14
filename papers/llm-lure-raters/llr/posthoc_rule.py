"""The rule of the published study as a rater on the published sample (post hoc, P2)."""
from __future__ import annotations
from typing import Mapping, Sequence
from . import sample_analysis as sa
from .release import conjunction
MEASURES = ('destination', 'call_to_action', sa.DERIVED)
NOT_ASSESSED = ('purpose',)
NOTE = 'Post hoc analysis P2 (docs/DEVIATIONS.md): the released rule scored as a rater with the statistics of A1. Not a registered analysis.'

def rule_answers(verdict) -> dict:
    destination = bool(verdict.domains) or bool(verdict.aggregator_hosts) or bool(verdict.has_scheme)
    call = bool(verdict.verbs) or bool(verdict.telegram_handles) or bool(verdict.has_price)
    answers = {'destination': 'yes' if destination else 'no', 'call_to_action': 'yes' if call else 'no'}
    if band_of(answers) != verdict.strength:
        raise ValueError(f'answers give band {band_of(answers)}, verdict says {verdict.strength}')
    return answers

def band_of(answers: Mapping[str, str]) -> str:
    yes = sum((1 for name in ('destination', 'call_to_action') if answers[name] == 'yes'))
    return {2: 'strong', 1: 'weak', 0: 'none'}[yes]

def rule_values(answers_by_row: Mapping[str, Mapping[str, str]], rows: Sequence[str]) -> dict:
    missing = [row for row in rows if row not in answers_by_row]
    if missing:
        raise ValueError(f'{len(missing)} rows have no verdict of the rule')
    out: dict = {measure: {} for measure in MEASURES}
    for row in rows:
        given = answers_by_row[row]
        out['destination'][row] = given['destination']
        out['call_to_action'][row] = given['call_to_action']
        out[sa.DERIVED][row] = conjunction(given)
    return out

def analyse(answers_by_row: Mapping[str, Mapping[str, str]], humans: Mapping[str, Mapping[str, Mapping[str, object]]], strata: Mapping, settings: sa.Settings) -> dict:
    rows = sorted((row for members in strata.values() for row in members))
    values = rule_values(answers_by_row, rows)
    out = {'note': NOTE, 'settings': {'bootstrap_replicates': settings.replicates, 'bootstrap_seed': settings.seed, 'confidence': settings.confidence}, 'rows': len(rows), 'strata': len(strata), 'not_assessed': list(NOT_ASSESSED), 'measures': {}}
    for measure in MEASURES:
        human = sa.human_block(humans[measure], strata, settings)
        out['measures'][measure] = {'humans': human, 'rule': sa.model_block(values[measure], humans[measure], human, strata, settings), 'rule_answers': {str(k): v for k, v in sorted(_tally(values[measure].values()).items())}}
    return out

def _tally(values) -> dict:
    counts: dict = {}
    for value in values:
        counts[value] = counts.get(value, 0) + 1
    return counts
