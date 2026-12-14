"""Description of the second human round, added after the registered analyses had been run."""
from __future__ import annotations
import re
from collections import Counter
from typing import Iterable, Mapping, Optional
from llr.release import VOCABULARY, adjudicated, agreed, conjunction
Label = Optional[bool]
GROUPS = ('weak', 'random', 'model')
LABEL_NAMES = {True: 'lure', False: 'not_a_lure', None: 'unresolved'}
NOTE = 'description added after the registered analyses B1 to B5 had been run and their result seen; not a registered analysis; counts only'
HAN = re.compile('[㐀-䶿一-鿿豈-\ufaff]')
BARE_HANDLE = re.compile('(?<![A-Za-z0-9_./])@([A-Za-z0-9_]{3,64})')
HANDLE_LINK = re.compile('\\b(?:t\\.me|telegram\\.me|telegram\\.dog)/', re.I)
REWARD_WORDS = ('bonus', 'reward')
JUDGES = ('P1', 'P2', 'T')

def label_counts(labels: Iterable[Label]) -> dict[str, int]:
    counts = Counter((LABEL_NAMES[label] for label in labels))
    out = {name: counts.get(name, 0) for name in LABEL_NAMES.values()}
    out['rows'] = sum(out.values())
    return out

def field_counts(sheet: Mapping[str, Mapping[str, str]]) -> dict[str, dict[str, int]]:
    out = {}
    for field, allowed in VOCABULARY.items():
        counts = Counter((answers[field] for answers in sheet.values()))
        unknown = set(counts) - set(allowed)
        if unknown:
            raise ValueError(f'{field}: answers outside the vocabulary {sorted(unknown)}')
        out[field] = {value: counts.get(value, 0) for value in allowed}
    return out

def by_group(labels: Mapping[str, Label], groups: Mapping[str, str]) -> dict[str, dict[str, int]]:
    if set(labels) != set(groups):
        raise ValueError('labels and groups cover different rows')
    unknown = set(groups.values()) - set(GROUPS)
    if unknown:
        raise ValueError(f'unknown groups {sorted(unknown)}')
    return {group: label_counts((labels[row] for row in sorted(labels) if groups[row] == group)) for group in GROUPS}

def answer_agreement(first: Mapping[str, Mapping[str, str]], second: Mapping[str, Mapping[str, str]]) -> dict[str, dict]:
    if set(first) != set(second):
        raise ValueError('the two sheets cover different rows')
    out = {}
    for field, allowed in VOCABULARY.items():
        same = Counter((first[row][field] for row in first if first[row][field] == second[row][field]))
        out[field] = {'rows': len(first), 'same_answer': sum(same.values()), 'same_answer_by_value': {value: same.get(value, 0) for value in allowed}}
    return out

def disagreement_kinds(first: Mapping[str, Label], second: Mapping[str, Label], groups: Mapping[str, str]) -> dict[str, dict[str, int]]:
    if set(first) != set(second) or set(first) != set(groups):
        raise ValueError('the two sheets and the groups cover different rows')
    out: dict[str, dict[str, int]] = {}
    for row in sorted(first):
        if agreed(first[row], second[row]) is not None:
            continue
        kind = '|'.join(sorted((LABEL_NAMES[first[row]], LABEL_NAMES[second[row]])))
        cell = out.setdefault(kind, {group: 0 for group in GROUPS})
        cell[groups[row]] += 1
    return out

def panel_votes(votes: Mapping[str, int], unflagged: set[str], sampled: set[str]) -> dict:
    if set(votes) != unflagged:
        raise ValueError('the votes do not cover the unflagged band exactly')
    if any((v < 0 for v in votes.values())):
        raise ValueError('a negative vote count')
    voted = {c: v for c, v in votes.items() if v > 0}
    distribution = Counter(voted.values())
    return {'unflagged_contracts': len(unflagged), 'unflagged_contracts_in_the_published_sample': len(unflagged & sampled), 'contracts_with_a_vote': len(voted), 'contracts_with_a_vote_in_the_published_sample': len(set(voted) & sampled), 'votes_distribution': {str(k): distribution[k] for k in sorted(distribution)}, 'most_votes': max(voted.values()) if voted else 0}

def random_spread(allocation: Iterable[Mapping[str, object]]) -> dict[str, int]:
    cells = list(allocation)
    if any((int(c['random_rows']) < 0 for c in cells)):
        raise ValueError('a negative allocation')
    return {'strata': len(cells), 'strata_receiving_rows': sum((1 for c in cells if int(c['random_rows']) > 0)), 'rows': sum((int(c['random_rows']) for c in cells))}

def _text(strings: Mapping[str, tuple[str, str]], row: str) -> str:
    if row not in strings:
        raise ValueError(f'no strings for row {row}')
    name, symbol = strings[row]
    return f'{name} {symbol}'

def split_rows(first: Mapping[str, Label], second: Mapping[str, Label], groups: Mapping[str, str], strings: Mapping[str, tuple[str, str]], row_votes: Mapping[str, Optional[int]]) -> dict:
    rows = sorted((r for r in groups if first[r] != second[r]))
    texts = {r: _text(strings, r) for r in rows}
    handles = {h.lower() for r in rows for h in BARE_HANDLE.findall(texts[r])}
    return {'rows': len(rows), 'by_group': dict(sorted(Counter((groups[r] for r in rows)).items())), 'votes': sorted((int(row_votes[r]) for r in rows if row_votes.get(r) is not None)), 'rows_with_han_characters': sum((1 for r in rows if HAN.search(texts[r]))), 'rows_with_a_bare_handle': sum((1 for r in rows if BARE_HANDLE.search(texts[r]))), 'rows_with_a_handle_link': sum((1 for r in rows if HANDLE_LINK.search(texts[r]))), 'distinct_bare_handles': len(handles), 'distinct_names': len({strings[r][0] for r in rows})}

def tiebreaker_only_calls(sheets: Mapping[str, Mapping[str, Mapping[str, str]]], strings: Mapping[str, tuple[str, str]]) -> dict:
    rows = sorted((r for r in sheets['T'] if sheets['P1'][r]['call_to_action'] == 'no' and sheets['P2'][r]['call_to_action'] == 'no' and (sheets['T'][r]['call_to_action'] == 'yes')))

    def destination_by_all(row: str, value: str) -> bool:
        return all((sheets[j][row]['destination'] == value for j in JUDGES))

    def reward_word(row: str) -> bool:
        text = _text(strings, row).lower()
        return any((word in text for word in REWARD_WORDS))

    def reward_gauge(row: str) -> bool:
        name = strings[row][0].lower()
        return 'reward' in name and 'gauge' in name
    return {'rows': len(rows), 'destination_yes_by_all_three': sum((destination_by_all(r, 'yes') for r in rows)), 'destination_no_by_all_three': sum((destination_by_all(r, 'no') for r in rows)), 'destination_no_by_all_three_with_a_reward_word': sum((destination_by_all(r, 'no') and reward_word(r) for r in rows)), 'names_with_reward_and_gauge': sum((reward_gauge(r) for r in rows)), 'reward_words': list(REWARD_WORDS)}

def describe(sheets: Mapping[str, Mapping[str, Mapping[str, str]]], key_rows: Iterable[Mapping[str, object]], panel: Iterable[str], votes: Mapping[str, int], unflagged: set[str], sampled: set[str], minutes: Mapping[str, Optional[int]], allocation: Iterable[Mapping[str, object]], strings: Optional[Mapping[str, tuple[str, str]]]=None) -> dict:
    if set(sheets) != {'P1', 'P2', 'T'}:
        raise ValueError('sheets must be P1 and P2 (the pair) and T (the tie-breaker)')
    key_rows = list(key_rows)
    groups = {str(r['row_id']): str(r['group']) for r in key_rows}
    for name, sheet in sheets.items():
        if set(sheet) != set(groups):
            raise ValueError(f'{name}: rows differ from the key')
    derived = {name: {row: conjunction(a) for row, a in sheet.items()} for name, sheet in sheets.items()}
    first, second, third = (derived['P1'], derived['P2'], derived['T'])
    readings = {'tiebreaker': {row: adjudicated(first[row], second[row], third[row]) for row in groups}, 'pair': {row: agreed(first[row], second[row]) for row in groups}}
    tie_alone_differs = sum((1 for row in groups if third[row] != readings['tiebreaker'][row]))
    extra = {}
    if strings is not None:
        row_votes = {str(r['row_id']): r.get('votes') for r in key_rows}
        extra = {'rows_the_pair_split_on': split_rows(first, second, groups, strings, row_votes), 'calls_to_action_seen_by_the_tiebreaker_only': tiebreaker_only_calls(sheets, strings)}
    return {'note': NOTE, 'rows': len(groups), 'rows_by_group': dict(sorted(Counter(groups.values()).items())), 'raters': {name: {'fields': field_counts(sheets[name]), 'derived_by_group': by_group(derived[name], groups), 'derived': label_counts(derived[name].values()), 'minutes_reported': minutes.get(name)} for name in ('P1', 'P2', 'T')}, 'readings_on_the_sheet': {reading: by_group(labels, groups) for reading, labels in readings.items()}, 'pair_disagreements': disagreement_kinds(first, second, groups), 'answer_agreement': {f'{a}-{b}': answer_agreement(sheets[a], sheets[b]) for a, b in (('P1', 'P2'), ('P1', 'T'), ('P2', 'T'))}, 'rows_where_the_tiebreaker_alone_differs_from_the_tiebreaker_reading': tie_alone_differs, 'panel': {'models': len(list(panel)), **panel_votes(votes, unflagged, sampled)}, 'random_group': random_spread(allocation), **extra}
