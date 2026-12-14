"""Build the sheet of the second human round (registration, section 6), or say what it still needs."""
from __future__ import annotations
import argparse
import csv
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import adequacy, frame, queue, release, runner
from llr import second_round as sr
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
FRAME_FILE = PAPER / 'data' / 'frame.jsonl'
INVENTORY_FILE = PAPER / 'config' / 'models.json'
REPORT_FILE = PAPER / 'results' / 'development_report.json'
MANIFEST = PAPER / 'results' / 'second_round.manifest.json'
PAGE_BUILDER = release.REPO_ROOT / 'papers' / 'lure-broadcast' / 'scripts' / 'build_rater_app.py'
BASE_SEED = 20270105
REFERENCE = 'adjudicated'
WEAK_EXPECTED = 73
FORMULA_TRIGGERS = ('=', '+', '-', '@', '\t', '\r')

def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def load_page_builder():
    spec = importlib.util.spec_from_file_location('build_rater_app', PAGE_BUILDER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def build_page(sheet_path: Path, addresses: set[str]) -> tuple[str, dict]:
    builder = load_page_builder()
    page_rows = builder.load_rows(sheet_path)
    protocol_bytes = builder.PROTOCOL.read_bytes()
    protocol = builder.parse_protocol(protocol_bytes.decode('utf-8'))
    meta = {'sheet_sha256': sha256(sheet_path), 'protocol_version': protocol['version'], 'protocol_sha256': builder.sha256_bytes(protocol_bytes), 'n_rows': len(page_rows), 'template_sha256': builder.sha256_bytes(builder.TEMPLATE.read_bytes()), 'core_sha256': builder.sha256_bytes(builder.CORE.read_bytes())}
    page_meta = {k: meta[k] for k in ('sheet_sha256', 'protocol_version', 'protocol_sha256', 'n_rows')}
    html = builder.build_html(page_rows, protocol, page_meta, builder.CORE.read_text(encoding='utf-8'), builder.TEMPLATE.read_text(encoding='utf-8'))
    builder.check_page(html, page_rows, addresses)
    return (html, meta)

def checked_run(run_dir: Path, pass_name: str, model: str, inventory: dict) -> list[dict]:
    run_file = run_dir / runner.RUN_FILE
    if not run_file.exists():
        return []
    run = json.loads(run_file.read_text(encoding='utf-8'))
    if (run['pass'], run['model'], run['base_seed']) != (pass_name, model, BASE_SEED):
        raise ValueError(f'{run_dir}: not the registered {pass_name} run of {model}')
    runner.check_inventory(model, run['model_digest'], inventory)
    records = runner.read_records(run_dir / runner.EPISODES_FILE)
    if any((r['model_digest'] != run['model_digest'] for r in records)):
        raise ValueError(f'{run_dir}: a record names another model digest')
    return records

def panel_labels(model: str, runs_root: Path, inventory: dict, unflagged: list[str], row_to_key: dict[str, str]) -> 'dict[str, bool | None] | int':
    frame_records = checked_run(runs_root / 'frame' / queue.slug(model), 'frame', model, inventory)
    sample_records = checked_run(runs_root / 'sample' / queue.slug(model), 'sample', model, inventory)
    for record in sample_records:
        record['item_key'] = row_to_key.get(record['item_key'], record['item_key'])
    records = frame_records + sample_records
    answered = {str(r['item_key']) for r in records if r['repeat'] == 0 and r['status'] in ('ok', 'invalid')}
    missing = sum((1 for key in unflagged if key not in answered))
    if missing:
        return missing
    return sr.label_of_record(records, unflagged)

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--build', action='store_true')
    parser.add_argument('--runs-root', type=Path, default=RUNS_ROOT)
    parser.add_argument('--manifest', type=Path, default=MANIFEST, help='for trial builds only')
    args = parser.parse_args()
    manifest = args.manifest
    out_dir = args.runs_root / 'second_round'
    outputs = [out_dir / 'sample_blinded.csv', out_dir / 'index.html', out_dir / 'key.json', manifest]
    if args.build and any((p.exists() for p in outputs)):
        print('an output exists already; nothing written:', *[str(p) for p in outputs if p.exists()], sep='\n  ', file=sys.stderr)
        return 2
    records = frame.from_json_lines(FRAME_FILE.read_text(encoding='utf-8'))
    by_key = {sr.contract_key(r): r for r in records}
    design = release.load_design()
    roles = release.tier_roles()
    raters = [*roles['pair'], roles['adjudicator']]
    sheets = {r: release.load_sheet(release.sheet_path(r), set(design.rows)) for r in raters}
    labels = adequacy.reference_labels(design, sheets, roles)[REFERENCE]
    row_to_key = {str(r['sampled_row_id']): sr.contract_key(r) for r in records if r['sampled_row_id']}
    if set(row_to_key) != set(design.rows):
        raise ValueError("the frame's sampled rows differ from the published design")
    weak = sr.weak_group(records)
    if len(weak) != WEAK_EXPECTED:
        raise ValueError(f'G-weak has {len(weak)} contracts, the registration says {WEAK_EXPECTED}')
    strata = sr.unflagged_strata(design, labels, records)
    allocation = sr.random_allocation(strata)
    random_rows = sr.random_group(strata, allocation)
    triggers = [k for k in weak + random_rows if any((str(by_key[k][f]).startswith(FORMULA_TRIGGERS) for f in ('name', 'symbol')))]
    print(f'G-weak: {len(weak)} contracts')
    print(f'G-random: {len(random_rows)} contracts over {sum((1 for a in allocation if a))} of {len(strata)} unflagged strata (largest share {max(allocation)} in one stratum)')
    print(f'formula triggers in G-weak or G-random: {len(triggers)}')
    inventory = json.loads(INVENTORY_FILE.read_text(encoding='utf-8'))
    report = json.loads(REPORT_FILE.read_text(encoding='utf-8'))
    panel = list(report['compute_rule']['frame_readers'])
    unflagged = sorted((sr.contract_key(r) for r in records if r['band'] == sr.UNFLAGGED))
    labels_by_model, waiting = ({}, {})
    for model in panel:
        found = panel_labels(model, args.runs_root, inventory, unflagged, row_to_key)
        if isinstance(found, int):
            waiting[model] = found
        else:
            labels_by_model[model] = found
    print(f'panel: {len(panel)} models; complete on the {len(unflagged)} unflagged contracts: {len(labels_by_model)}')
    for model, missing in waiting.items():
        print(f'  waiting for {model}: {missing} labels of record missing')
    if not args.build:
        return 0
    if waiting:
        print('not every panel model has its labels of record; nothing written', file=sys.stderr)
        return 3
    vote_counts = sr.votes(labels_by_model, unflagged)
    h = sr.select_h(vote_counts)
    sampled_keys = set(row_to_key.values())
    groups = sr.sheet_contracts(weak, random_rows, h['members'], sampled_keys)
    rows = sr.numbered_rows(groups)
    bad = [k for _, k in rows if any((str(by_key[k][f]).startswith(FORMULA_TRIGGERS) for f in ('name', 'symbol')))]
    if bad:
        print(f'{len(bad)} sheet rows start with a spreadsheet formula trigger; nothing written', file=sys.stderr)
        return 4
    out_dir.mkdir(parents=True, exist_ok=True)
    sheet_path = out_dir / 'sample_blinded.csv'
    with sheet_path.open('w', newline='', encoding='utf-8-sig') as handle:
        writer = csv.DictWriter(handle, fieldnames=release.SHEET_HEADER)
        writer.writeheader()
        for row_id, key in rows:
            writer.writerow({'row_id': row_id, 'name': by_key[key]['name'], 'symbol': by_key[key]['symbol'], 'destination': '', 'call_to_action': '', 'cta_language': '', 'purpose': '', 'notes': ''})
    html, meta = build_page(sheet_path, {str(r['address']) for r in records})
    page_path = out_dir / 'index.html'
    page_path.write_text(html, encoding='utf-8')
    in_h = set(h['members'])
    key_doc = {'note': 'registration section 6; not to be opened by the tie-breaker before hand-in', 'seeds': {'random': sr.RANDOM_SEED, 'sheet': sr.SHEET_SEED, 'h_ties': sr.H_SEED}, 'panel': panel, 'allocation': [{'chain': s['cell'][0], 'stratum': s['cell'][1], 'population': s['population'], 'labelled': s['labelled'], 'outside_sample': len(s['available']), 'random_rows': a} for s, a in zip(strata, allocation)], 'h': {'size': len(h['members']), 'with_a_vote': h['with_a_vote'], 'cut_votes': h['cut_votes'], 'tied_at_cut': h['tied_at_cut'], 'tied_taken': h['tied_taken'], 'members': [{'contract': k, 'votes': vote_counts[k], 'sampled_row_id': by_key[k]['sampled_row_id'], 'in_random': k in random_rows} for k in h['members']]}, 'rows': [{'row_id': row_id, 'contract': key, 'chain': by_key[key]['chain'], 'address': by_key[key]['address'], 'stratum': by_key[key]['stratum'], 'band': by_key[key]['band'], 'group': groups[key], 'in_h': key in in_h, 'votes': vote_counts.get(key)} for row_id, key in rows], 'votes': vote_counts}
    key_path = out_dir / 'key.json'
    key_path.write_text(json.dumps(key_doc, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    episode_files = {f'{p}/{queue.slug(m)}': sha256(args.runs_root / p / queue.slug(m) / runner.EPISODES_FILE) for m in panel for p in ('frame', 'sample')}
    count = {g: sum((1 for v in groups.values() if v == g)) for g in sr.GROUPS}
    manifest.write_text(json.dumps({'producer': 'papers/llm-lure-raters/scripts/build_second_round.py', 'outputs_sha256': {'sample_blinded.csv': sha256(sheet_path), 'index.html': sha256(page_path), 'key.json': sha256(key_path)}, 'outputs_kept_outside_the_repository': str(out_dir), 'rows': len(rows), 'rows_by_group': count, 'h_size': len(h['members']), 'seeds': key_doc['seeds'], 'inputs_sha256': {'data/frame.jsonl': sha256(FRAME_FILE), 'config/models.json': sha256(INVENTORY_FILE), 'results/development_report.json': sha256(REPORT_FILE), 'release:answer_key': sha256(release.RELEASE_ROOT / release.ANSWER_KEY), 'release:tier': sha256(release.RELEASE_ROOT / release.TIER), **{f'release:ratings_{r}': sha256(release.sheet_path(r)) for r in raters}, 'page:template': meta['template_sha256'], 'page:core.js': meta['core_sha256'], 'page:protocol': meta['protocol_sha256'], **{f'episodes:{k}': v for k, v in episode_files.items()}}}, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'sheet: {len(rows)} rows ({count}); files in {out_dir}; manifest {manifest}')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
