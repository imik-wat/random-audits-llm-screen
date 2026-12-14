"""Description of the study's design and runs, for the manuscript (not a registered analysis)."""
from __future__ import annotations
import hashlib
import json
import re
from collections import Counter
from typing import Iterable, Mapping, Sequence
from .prompt import parse_answer
from .release import VOCABULARY, conjunction
ANSWERED = ('ok', 'invalid')
_ATTESTATION = re.compile('BitcoinBlockHeaderAttestation\\((\\d+)\\)')
_ROOT = re.compile('Bitcoin block merkle root ([0-9a-f]{64})')
_FILE = re.compile('File sha256 hash: ([0-9a-f]{64})')
_VERSION = re.compile('Protocol version (\\d+(?:\\.\\d+)*)')
_QUEUE = re.compile('^(\\S+) (QUEUE STARTED|QUEUE STOPPED|QUEUE FINISHED|stop file)')
NOTE = 'Description of the design and runs, derived from the files of record; not a registered analysis. Run records of the frame and sample passes are read for status, timing, token counts and whether a reasoning text is present, never for an answer or a reasoning text. Answers are read only for the development requests of the seed check.'

def instrument(record: Mapping, protocol: str) -> dict:
    if hashlib.sha256(protocol.encode('utf-8')).hexdigest() != record['protocol_sha256']:
        raise ValueError('the protocol differs from the one in the freeze record')
    version = _VERSION.search(protocol)
    if not version:
        raise ValueError('the protocol states no version')
    return {'digest': record['instrument_digest'], 'version': record['instrument_version'], 'protocol_sha256': record['protocol_sha256'], 'protocol_version': version.group(1), 'protocol_words': len(protocol.split())}

def accounting(records: Iterable[Mapping], items: int, repeats: int) -> dict:
    records = list(records)
    attempts: Counter = Counter((r['episode_id'] for r in records))
    status: Counter = Counter((r['status'] for r in records))
    answered = {r['episode_id'] for r in records if r['status'] in ANSWERED}
    prompts = [r['meta']['prompt_eval_count'] for r in records if r['status'] in ANSWERED and (r.get('meta') or {}).get('prompt_eval_count')]
    totals = [r['meta']['prompt_eval_count'] + r['meta'].get('eval_count', 0) for r in records if r['status'] in ANSWERED and (r.get('meta') or {}).get('prompt_eval_count')]
    started = sorted((r['started_utc'] for r in records))
    return {'episodes': items * repeats, 'records': len(records), 'answered': len(answered), 'valid': status['ok'], 'invalid': status['invalid'], 'error_attempts': status['error'], 'episodes_with_more_than_one_attempt': sum((1 for v in attempts.values() if v > 1)), 'episodes_without_answer': items * repeats - len(answered), 'records_with_reasoning': sum((1 for r in records if r.get('thinking'))), 'machine_hours': sum((float(r.get('seconds') or 0.0) for r in records)) / 3600.0, 'prompt_tokens_min': min(prompts) if prompts else None, 'prompt_tokens_max': max(prompts) if prompts else None, 'prompt_and_reply_tokens_max': max(totals) if totals else None, 'first_started_utc': started[0] if started else None, 'last_started_utc': started[-1] if started else None}

def pass_summary(runs: Mapping[str, Mapping], accounts: Mapping[str, Mapping]) -> dict:
    designs = {(r['items'], r['repeats'], r['base_seed']) for r in runs.values()}
    if len(designs) != 1:
        raise ValueError('the runs of one pass differ in items, repeats or seed')
    items, repeats, seed = designs.pop()
    keys = ('episodes', 'records', 'answered', 'valid', 'invalid', 'error_attempts', 'episodes_with_more_than_one_attempt', 'episodes_without_answer', 'machine_hours')
    out = {'models': len(runs), 'items': items, 'repeats': repeats, 'base_seed': seed}
    out.update({key: sum((a[key] for a in accounts.values())) for key in keys})
    prompts = [a['prompt_tokens_min'] for a in accounts.values() if a['prompt_tokens_min']]
    out['prompt_tokens_min'] = min(prompts) if prompts else None
    out['prompt_tokens_max'] = max((a['prompt_tokens_max'] or 0 for a in accounts.values()))
    out['first_started_utc'] = min((a['first_started_utc'] for a in accounts.values()))
    out['last_started_utc'] = max((a['last_started_utc'] for a in accounts.values()))
    return out

def shared_value(runs: Sequence[Mapping], key: str):
    values = {json_key(r[key]) for r in runs}
    if len(values) != 1:
        raise ValueError(f'the runs differ in {key}')
    return runs[0][key]

def json_key(value) -> str:
    return json.dumps(value, sort_keys=True)

def seed_check_answers(resent: Iterable[Mapping], development: Iterable[Mapping]) -> dict:
    recorded: dict[str, Mapping] = {}
    for record in development:
        if record['repeat'] == 0 and record['status'] in ANSWERED:
            recorded[str(record['item_key'])] = record
    out = {'requests': 0, 'replies_differ': 0, 'coded_fields_differ': 0, 'label_differs': 0}
    for again in resent:
        key = str(again['item_key'])
        if key not in recorded:
            raise ValueError(f'resent row {key} has no recorded development reply')
        first, second = (parse_answer(recorded[key]['content']), parse_answer(again['content']))
        if not (first.valid and second.valid):
            raise ValueError(f'resent row {key}: a reply is invalid')
        out['requests'] += 1
        out['replies_differ'] += recorded[key]['content'] != again['content']
        out['coded_fields_differ'] += any((first.answers[f] != second.answers[f] for f in VOCABULARY))
        out['label_differs'] += conjunction(first.answers) != conjunction(second.answers)
    return out

def same_server(runs: Sequence[Mapping]) -> dict:
    versions = {r['server_version'] for r in runs}
    settings = {r['server_settings_sha256'] for r in runs}
    if len(versions) != 1 or len(settings) != 1:
        raise ValueError('the runs were made with different server settings')
    return {'server_version': versions.pop(), 'settings': runs[0]['server_settings']}

def model_rows(inventory: Mapping, report: Mapping, seed_check: Mapping, panel: Sequence[str]) -> dict:
    out = {}
    for tag, entry in sorted(inventory['models'].items()):
        params = entry.get('default_params') or {}
        development = report['models'][tag]
        check = seed_check['models'][tag]
        out[tag] = {'weights_bytes': entry['layer_bytes'], 'format': entry.get('format') or '', 'runner': entry.get('runner') or '', 'default_temperature': params.get('temperature'), 'default_context': params.get('num_ctx'), 'panel': tag in panel, 'development_valid_share': development['repeat0_valid_share'], 'development_median_seconds': development['seconds_median'], 'predicted_frame_hours': development['frame_hours'], 'seed_check': {k: check[k] for k in ('requests', 'same_content', 'same_thinking', 'errors')}, 'same_reply_and_reasoning': check['errors'] == 0 and check['same_content'] == check['requests'] and (check['same_thinking'] == check['requests'])}
    return out

def proof_blocks(ots_info: str) -> list[dict]:
    out = []
    lines = ots_info.splitlines()
    for i, line in enumerate(lines):
        found = _ATTESTATION.search(line)
        if not found:
            continue
        root = next((m.group(1) for m in (_ROOT.search(x) for x in lines[i + 1:i + 3]) if m), None)
        out.append({'height': int(found.group(1)), 'merkle_root': root})
    return sorted(out, key=lambda b: b['height'])

def proof_file_digest(ots_info: str) -> str:
    found = _FILE.search(ots_info)
    if not found:
        raise ValueError('the listing names no file digest')
    return found.group(1)

def anchored_blocks(proof: Sequence[Mapping], looked_up: Mapping[str, Mapping]) -> list[dict]:
    out = []
    for block in proof:
        data = looked_up.get(str(block['height']))
        if data is None:
            raise ValueError(f"block {block['height']} was not looked up")
        reversed_root = bytes.fromhex(data['merkle_root'])[::-1].hex()
        if block['merkle_root'] not in (data['merkle_root'], reversed_root):
            raise ValueError(f"block {block['height']}: Merkle root differs from the proof")
        out.append({'height': block['height'], 'time_utc': data['time_utc']})
    return out

def queue_events(log: str) -> dict:
    events = [m.groups() for m in map(_QUEUE.match, log.splitlines()) if m]
    starts = [t for t, kind in events if kind == 'QUEUE STARTED']
    return {'starts': len(starts), 'first_start_utc': starts[0] if starts else None, 'stops_on_request': sum((1 for _, kind in events if kind == 'stop file')), 'finished': sum((1 for _, kind in events if kind == 'QUEUE FINISHED')), 'anchored_at_every_start': bool(starts) and all(('anchored=True' in line for line in log.splitlines() if 'QUEUE STARTED' in line))}
