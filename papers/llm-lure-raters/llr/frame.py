"""The sampling frame: every contract of the published design, with its stratum and its two strings."""
from __future__ import annotations
import json
from typing import Iterable, Mapping, Sequence
Population = Mapping[str, Mapping[str, Sequence[Mapping[str, object]]]]
ROW_FIELDS = ('stratum', 'strength', 'volume_rank')
RECORD_FIELDS = ('chain', 'address', 'stratum', 'band', 'volume_rank', 'name', 'symbol', 'sampled_row_id')

def verify_against_key(population: Population, dropped: Mapping[str, Mapping[str, int]], key: Mapping[str, object]) -> list[str]:
    problems: list[str] = []
    chains = key['chains']
    if set(population) != set(chains):
        problems.append(f'chains differ: rebuilt {sorted(population)}, key {sorted(chains)}')
    for chain in sorted(set(population) & set(chains)):
        rebuilt = {stratum: len(rows) for stratum, rows in population[chain].items()}
        expected = dict(chains[chain]['population_by_stratum'])
        if rebuilt != expected:
            for stratum in sorted(set(rebuilt) | set(expected)):
                if rebuilt.get(stratum) != expected.get(stratum):
                    problems.append(f'{chain}/{stratum}: rebuilt {rebuilt.get(stratum)}, key {expected.get(stratum)}')
        if dict(dropped.get(chain, {})) != dict(chains[chain]['excluded']):
            problems.append(f"{chain}: exclusions rebuilt {dict(dropped.get(chain, {}))}, key {dict(chains[chain]['excluded'])}")
    index = {(chain, str(row['address']).lower()): row for chain, strata in population.items() for rows in strata.values() for row in rows}
    for row_id, meta in sorted(key['rows'].items()):
        found = index.get((meta['chain'], str(meta['address']).lower()))
        if found is None:
            problems.append(f'{row_id}: sampled contract is not in the rebuilt frame')
            continue
        for field in ROW_FIELDS:
            if found[field] != meta[field]:
                problems.append(f'{row_id}: {field} rebuilt {found[field]!r}, key {meta[field]!r}')
    return problems

def frame_records(population: Population, key: Mapping[str, object]) -> list[dict[str, object]]:
    sampled = {(meta['chain'], str(meta['address']).lower()): row_id for row_id, meta in key['rows'].items()}
    records: list[dict[str, object]] = []
    seen: set[tuple[str, str]] = set()
    for chain in sorted(population):
        for stratum in sorted(population[chain]):
            for row in population[chain][stratum]:
                address = str(row['address']).lower()
                if (chain, address) in seen:
                    raise ValueError(f'contract {address} appears twice on {chain}')
                seen.add((chain, address))
                records.append({'chain': chain, 'address': address, 'stratum': stratum, 'band': row['strength'], 'volume_rank': row['volume_rank'], 'name': row['name'], 'symbol': row['symbol'], 'sampled_row_id': sampled.get((chain, address), '')})
    records.sort(key=lambda record: (record['chain'], record['address']))
    return records

def to_json_lines(records: Iterable[Mapping[str, object]]) -> str:
    lines = []
    for record in records:
        if tuple(record) != RECORD_FIELDS:
            raise ValueError(f'unexpected record fields {tuple(record)}')
        lines.append(json.dumps(record, ensure_ascii=True, sort_keys=False))
    return '\n'.join(lines) + '\n'

def from_json_lines(text: str) -> list[dict[str, object]]:
    records = []
    for number, line in enumerate(text.splitlines(), start=1):
        if not line:
            continue
        record = json.loads(line)
        if tuple(record) != RECORD_FIELDS:
            raise ValueError(f'line {number}: unexpected record fields')
        records.append(record)
    return records

def summary(records: Sequence[Mapping[str, object]]) -> dict[str, object]:
    by_chain: dict[str, int] = {}
    by_band: dict[str, int] = {}
    for record in records:
        by_chain[record['chain']] = by_chain.get(record['chain'], 0) + 1
        by_band[record['band']] = by_band.get(record['band'], 0) + 1
    return {'contracts': len(records), 'by_chain': dict(sorted(by_chain.items())), 'by_band': dict(sorted(by_band.items())), 'sampled': sum((1 for record in records if record['sampled_row_id']))}
