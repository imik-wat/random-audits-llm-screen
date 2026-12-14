"""Post hoc description P9 (``docs/DEVIATIONS.md``): the panel's votes on the screened set and the"""
from __future__ import annotations
from typing import Mapping, Sequence
Label = 'bool | None'
LABEL_NAMES = {True: 'lure', False: 'not_a_lure', None: 'unresolved'}
NOTE = 'Post hoc description P9 (docs/DEVIATIONS.md), not a registered analysis. Counts from existing records; minutes are those the raters reported, not measured.'

def rebuilt_votes(labels_by_model: Mapping[str, Mapping[str, Label]]) -> dict[str, int]:
    if not labels_by_model:
        raise ValueError('the panel is empty')
    keys = set(next(iter(labels_by_model.values())))
    for model, labels in labels_by_model.items():
        if set(labels) != keys:
            raise ValueError(f"{model}: labels cover other contracts than the first model's")
    return {key: sum((1 for labels in labels_by_model.values() if labels[key] is True)) for key in sorted(keys)}

def check_votes(rebuilt: Mapping[str, int], recorded: Mapping[str, int]) -> None:
    if dict(rebuilt) != dict(recorded):
        differing = sum((1 for k in set(rebuilt) | set(recorded) if rebuilt.get(k) != recorded.get(k)))
        raise ValueError(f'the rebuilt votes differ from the key in {differing} contracts')

def _counts(keys: Sequence[str], labels: Mapping[str, Label]) -> dict[str, int]:
    missing = [k for k in keys if k not in labels]
    if missing:
        raise ValueError(f'{len(missing)} contracts with a vote have no human label')
    values = [labels[k] for k in keys]
    return {'contracts': len(values), 'lures': sum((1 for v in values if v is True)), 'not_lures': sum((1 for v in values if v is False)), 'unresolved': sum((1 for v in values if v is None))}

def members_of_h(members: Sequence[str], votes: Mapping[str, int], labels_by_model: Mapping[str, Mapping[str, Label]], readings: Mapping[str, Mapping[str, Label]]) -> list[dict]:
    out = []
    for rank, key in enumerate(members, start=1):
        for name, labels in readings.items():
            if key not in labels:
                raise ValueError(f'member {rank} of H has no label in the {name} reading')
        out.append({'rank': rank, 'votes': votes[key], 'models': sorted((m for m, labels in labels_by_model.items() if labels[key] is True)), 'labels': {name: LABEL_NAMES[labels[key]] for name, labels in sorted(readings.items())}})
    return out

def thresholds(votes: Mapping[str, int], readings: Mapping[str, Mapping[str, Label]], panel_size: int) -> list[dict]:
    out = []
    for cut in range(1, panel_size + 1):
        keys = sorted((k for k, v in votes.items() if v >= cut))
        out.append({'at_least_votes': cut, 'contracts': len(keys), 'readings': {name: _counts(keys, labels) for name, labels in sorted(readings.items())}})
    return out

def per_model(labels_by_model: Mapping[str, Mapping[str, Label]], readings: Mapping[str, Mapping[str, Label]]) -> dict[str, dict]:
    out = {}
    for model, labels in sorted(labels_by_model.items()):
        flagged = sorted((k for k, v in labels.items() if v is True))
        out[model] = {'labelled_lure': len(flagged), 'unresolved_or_invalid': sum((1 for v in labels.values() if v is None)), 'readings': {name: _counts(flagged, human) for name, human in sorted(readings.items())}}
    return out
FRAME_FIELDS = ('machine_hours', 'episodes', 'records', 'error_attempts')

def cost(frame_runs: Mapping[str, Mapping[str, object]], panel: Sequence[str], raters: Sequence[Mapping[str, object]], rows: int) -> dict:
    models = {}
    for model in panel:
        block = frame_runs.get(model)
        if block is None or any((f not in block for f in FRAME_FIELDS)):
            raise ValueError(f'{model}: the frame-pass record lacks a field')
        models[model] = {f: block[f] for f in FRAME_FIELDS}
    minutes = {str(r['id']): r['minutes_reported'] for r in raters}
    if any((not isinstance(v, (int, float)) for v in minutes.values())):
        raise ValueError("a rater's reported minutes are not a number")
    return {'panel_frame_pass': {'models': models, 'machine_hours': sum((float(m['machine_hours']) for m in models.values())), 'episodes': sum((int(m['episodes']) for m in models.values())), 'records': sum((int(m['records']) for m in models.values()))}, 'second_round_sheet': {'rows': rows, 'minutes_reported': minutes, 'minutes_reported_total': sum(minutes.values())}}

def describe(labels_by_model: Mapping[str, Mapping[str, Label]], recorded_votes: Mapping[str, int], members: Sequence[str], readings: Mapping[str, Mapping[str, Label]], frame_runs: Mapping[str, Mapping[str, object]], raters: Sequence[Mapping[str, object]], rows: int) -> dict:
    votes = rebuilt_votes(labels_by_model)
    check_votes(votes, recorded_votes)
    with_vote = sorted((k for k, v in votes.items() if v >= 1))
    if set(with_vote) - set(members):
        raise ValueError('a contract with a vote is not in H')
    panel = sorted(labels_by_model)
    distribution: dict[str, int] = {}
    for key in with_vote:
        distribution[str(votes[key])] = distribution.get(str(votes[key]), 0) + 1
    return {'note': NOTE, 'panel_size': len(panel), 'unflagged_contracts': len(votes), 'contracts_with_a_vote': len(with_vote), 'votes_distribution': dict(sorted(distribution.items(), key=lambda kv: int(kv[0]))), 'h': members_of_h(members, votes, labels_by_model, readings), 'thresholds': thresholds(votes, readings, len(panel)), 'models': per_model(labels_by_model, readings), 'cost': cost(frame_runs, panel, raters, rows)}
