"""The sheet of the second human round (registration, section 6), built from fixed rules."""
from __future__ import annotations
import random
from typing import Iterable, Mapping, Sequence
from . import estimators
from .release import Design, conjunction
RANDOM_SEED = 20270106
SHEET_SEED = 20270107
H_SEED = 20270108
RANDOM_SIZE = 100
H_SIZE = 127
MAX_ROWS = 300
UNFLAGGED, WEAK = ('none', 'weak')
ROW_PREFIX = 's'
GROUPS = ('weak', 'random', 'model')

def contract_key(record: Mapping[str, object]) -> str:
    return f"{record['chain']}|{record['address']}"

def _outside_sample(records: Iterable[Mapping[str, object]], band: str) -> list[Mapping]:
    return [r for r in records if r['band'] == band and (not r['sampled_row_id'])]

def weak_group(records: Sequence[Mapping[str, object]]) -> list[str]:
    return sorted((contract_key(r) for r in _outside_sample(records, WEAK)))

def unflagged_strata(design: Design, labels: Mapping[str, 'bool | None'], records: Sequence[Mapping[str, object]]) -> list[dict]:
    out = []
    for cell in sorted((c for c in design.population if c[1].split('|', 1)[0] == UNFLAGGED)):
        members = [r for r in records if (r['chain'], r['stratum']) == cell]
        if len(members) != design.population[cell]:
            raise ValueError(f'stratum {cell}: frame holds {len(members)} contracts, design {design.population[cell]}')
        labelled = sum((1 for row_id, value in labels.items() if value is not None and design.stratum_of(row_id) == cell))
        available = sorted((r for r in members if not r['sampled_row_id']), key=lambda r: str(r['address']))
        out.append({'cell': cell, 'population': design.population[cell], 'labelled': labelled, 'available': [contract_key(r) for r in available]})
    return out

def random_allocation(strata: Sequence[Mapping[str, object]], size: int=RANDOM_SIZE) -> list[int]:
    added = estimators.equalising_allocation([(s['population'], s['labelled']) for s in strata], size)
    for stratum, count in zip(strata, added):
        if count > len(stratum['available']):
            raise ValueError(f"stratum {stratum['cell']}: {count} rows asked, {len(stratum['available'])} outside the sample")
    return added

def random_group(strata: Sequence[Mapping[str, object]], allocation: Sequence[int], seed: int=RANDOM_SEED) -> list[str]:
    if len(strata) != len(allocation):
        raise ValueError('one allocation per stratum is needed')
    generator = random.Random(seed)
    chosen: list[str] = []
    for stratum, count in zip(strata, allocation):
        chosen.extend(generator.sample(list(stratum['available']), count))
    return chosen

def label_of_record(records: Iterable[Mapping[str, object]], keys: Iterable[str]) -> dict:
    latest: dict[str, Mapping] = {}
    for record in records:
        if record['repeat'] == 0 and record['status'] in ('ok', 'invalid'):
            latest[str(record['item_key'])] = record
    out = {}
    missing = []
    for key in keys:
        record = latest.get(key)
        if record is None:
            missing.append(key)
            continue
        out[key] = conjunction(record['answers']) if record['status'] == 'ok' else None
    if missing:
        raise ValueError(f'{len(missing)} contracts have no answer at repeat 0')
    return out

def votes(labels_by_model: Mapping[str, Mapping[str, 'bool | None']], keys: Sequence[str]) -> dict[str, int]:
    for model, labels in labels_by_model.items():
        if set(labels) != set(keys):
            raise ValueError(f'{model}: labels do not cover exactly the unflagged contracts')
    return {key: sum((1 for labels in labels_by_model.values() if labels[key] is True)) for key in keys}

def select_h(vote_counts: Mapping[str, int], size: int=H_SIZE, seed: int=H_SEED) -> dict:
    candidates = sorted((key for key, count in vote_counts.items() if count >= 1))
    random.Random(seed).shuffle(candidates)
    ranked = sorted(candidates, key=lambda key: -vote_counts[key])
    members = ranked[:size]
    cut = vote_counts[members[-1]] if members else None
    return {'members': members, 'with_a_vote': len(candidates), 'cut_votes': cut, 'tied_at_cut': sum((1 for k in candidates if vote_counts[k] == cut)) if members else 0, 'tied_taken': sum((1 for k in members if vote_counts[k] == cut))}

def sheet_contracts(weak: Sequence[str], random_rows: Sequence[str], h: Sequence[str], sampled: Iterable[str]) -> dict[str, str]:
    sampled = set(sampled)
    if set(weak) & set(random_rows):
        raise ValueError('G-weak and G-random overlap')
    if (set(weak) | set(random_rows)) & sampled:
        raise ValueError('G-weak or G-random holds a contract of the published sample')
    if set(h) & set(weak):
        raise ValueError('H holds a weak-band contract')
    out = {key: 'weak' for key in weak}
    out.update({key: 'random' for key in random_rows})
    out.update({key: 'model' for key in h if key not in sampled and key not in out})
    if len(out) > MAX_ROWS:
        raise ValueError(f'the sheet would have {len(out)} rows, more than {MAX_ROWS}')
    return out

def numbered_rows(keys: Iterable[str], seed: int=SHEET_SEED) -> list[tuple[str, str]]:
    order = sorted(keys)
    random.Random(seed).shuffle(order)
    width = max(4, len(str(len(order))))
    return [(f'{ROW_PREFIX}{i:0{width}d}', key) for i, key in enumerate(order, start=1)]
