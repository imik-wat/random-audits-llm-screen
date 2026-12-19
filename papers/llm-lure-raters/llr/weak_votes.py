"""Post hoc description P15 (``docs/DEVIATIONS.md``): the panel as a whole on the weak band."""
from __future__ import annotations
from typing import Mapping, Sequence
from .screen_votes import rebuilt_votes
NOTE = 'Post hoc description P15 (docs/DEVIATIONS.md), not a registered analysis. Counts from existing records.'

def part(keys: Sequence[str], votes: Mapping[str, int], labels: Mapping) -> dict:
    missing = [k for k in keys if k not in labels]
    if missing:
        raise ValueError(f'{len(missing)} contracts of the weak band have no human label')
    lures = [k for k in keys if labels[k] is True]
    others = [k for k in keys if labels[k] is False]
    return {'contracts': len(keys), 'lures': len(lures), 'lures_with_a_vote': sum((1 for k in lures if votes[k] > 0)), 'votes_of_lures': sorted((votes[k] for k in lures), reverse=True), 'not_lures': len(others), 'not_lures_with_a_vote': sum((1 for k in others if votes[k] > 0)), 'unresolved': len(keys) - len(lures) - len(others)}

def describe(labels_by_model: Mapping[str, Mapping], readings: Mapping[str, Mapping], published: 'set[str]') -> dict:
    votes = rebuilt_votes(labels_by_model)
    groups = {'published': [k for k in votes if k in published], 'second_round': [k for k in votes if k not in published]}
    return {'panel': len(labels_by_model), 'contracts': len(votes), 'trial': False, 'note': NOTE, 'readings': {name: {group: part(keys, votes, labels) for group, keys in groups.items()} for name, labels in readings.items()}}
