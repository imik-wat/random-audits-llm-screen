"""Count the models published before the human labels became public (post hoc P4, not registered)."""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
DATES = PAPER / 'config' / 'model_publication.json'
INVENTORY = PAPER / 'config' / 'models.json'
DEVELOPMENT_REPORT = PAPER / 'results' / 'development_report.json'
OUTPUT = PAPER / 'results' / 'model_publication.json'

def _date(value: str, what: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except (TypeError, ValueError) as error:
        raise ValueError(f'{what}: not an ISO date: {value!r}') from error

def summarise(dates: dict, models: list[str], panel: list[str]) -> dict:
    entries = dates['models']
    if sorted(entries) != sorted(models):
        raise ValueError(f'the dated models differ from the models of the study: {sorted(set(entries) ^ set(models))}')
    if not set(panel) <= set(models):
        raise ValueError('a panel model is not a model of the study')
    public = _date(dates['labels_public']['date'], 'labels_public')
    created = {}
    for model, entry in entries.items():
        if entry['created'] is None:
            if entry['repository'] is not None:
                raise ValueError(f'{model}: a repository without a date')
            continue
        created[model] = _date(entry['created'], model)
    before = sorted((m for m, day in created.items() if day < public))
    after = sorted((m for m, day in created.items() if day >= public))
    undated = sorted((m for m in models if m not in created))
    return {'labels_public': public.isoformat(), 'models': len(models), 'models_before': len(before), 'models_after': len(after), 'models_undated': undated, 'panel': len(panel), 'panel_before': sum((1 for m in panel if m in before)), 'panel_undated': sorted((m for m in panel if m in undated)), 'latest_before': max((created[m] for m in before)).isoformat() if before else None, 'months_between_latest_and_labels': (public.year - max((created[m] for m in before)).year) * 12 + public.month - max((created[m] for m in before)).month if before else None, 'inferred_repositories': sorted((m for m, e in entries.items() if e.get('inferred'))), 'before': before, 'after': after, 'accessed': dates['accessed'], 'note': "Post hoc P4 (docs/DEVIATIONS.md). Creation dates of the vendors' repositories, not statements of training data. Not a registered analysis."}

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out', type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    manifest_path = args.out.with_suffix('.manifest.json')
    if args.out.exists() or manifest_path.exists():
        print(f'{args.out} or its manifest exists; nothing written', file=sys.stderr)
        return 2
    dates = json.loads(DATES.read_text(encoding='utf-8'))
    models = sorted(json.loads(INVENTORY.read_text(encoding='utf-8'))['models'])
    report = json.loads(DEVELOPMENT_REPORT.read_text(encoding='utf-8'))
    panel = list(report['compute_rule']['frame_readers'])
    result = summarise(dates, models, panel)
    digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
    manifest = {'producer': 'papers/llm-lure-raters/scripts/model_dates.py', 'inputs_sha256': {'config/model_publication.json': digest(DATES), 'config/models.json': digest(INVENTORY), 'results/development_report.json': digest(DEVELOPMENT_REPORT)}, 'code_sha256': {'papers/llm-lure-raters/scripts/model_dates.py': digest(Path(__file__))}}
    args.out.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {args.out} and its manifest')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
