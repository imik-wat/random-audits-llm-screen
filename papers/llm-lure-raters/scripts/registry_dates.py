"""Compare the registry's push times of the served weights with the date the labels became public."""
from __future__ import annotations
import argparse
import datetime as dt
import importlib.util
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import registry_dates as rd
from llr import release
BRANCH = 'iccs-llm-lure-raters'
RECORD = PAPER / 'config' / 'registry_manifests.json'
INVENTORY = PAPER / 'config' / 'models.json'
PUBLICATION = PAPER / 'config' / 'model_publication.json'
DEVELOPMENT_REPORT = PAPER / 'results' / 'development_report.json'
OUTPUT = PAPER / 'results' / 'registry_dates.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'registry_dates.manifest.json'
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'registry_dates.py', _PAPER_REL / 'scripts' / 'registry_dates.py')))

def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, PAPER / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--branch', default=BRANCH)
    args = parser.parse_args(argv)
    sample = _script('analyse_sample')
    differing = sample.committed_differences(CODE, args.branch, release.REPO_ROOT)
    if differing:
        print('the code differs from its committed version; nothing read:', *differing, sep='\n  ', file=sys.stderr)
        return 3
    if OUTPUT.exists() or OUTPUT_MANIFEST.exists():
        print(f'{OUTPUT} or its manifest exists; nothing written', file=sys.stderr)
        return 2
    record = json.loads(RECORD.read_text(encoding='utf-8'))
    inventory = json.loads(INVENTORY.read_text(encoding='utf-8'))['models']
    served = {model: entry['served_manifest_sha256'] for model, entry in inventory.items()}
    publication = json.loads(PUBLICATION.read_text(encoding='utf-8'))
    labels_public = dt.date.fromisoformat(publication['labels_public']['date'])
    report = json.loads(DEVELOPMENT_REPORT.read_text(encoding='utf-8'))
    panel = list(report['compute_rule']['frame_readers'])
    result = rd.summarise(record, served, panel, labels_public)
    manifest = {'producer': 'papers/llm-lure-raters/scripts/registry_dates.py', 'note': rd.NOTE, 'branch': args.branch, 'branch_commit': sample.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {'config/registry_manifests.json': release.sha256(RECORD), 'config/models.json': release.sha256(INVENTORY), 'config/model_publication.json': release.sha256(PUBLICATION), 'results/development_report.json': release.sha256(DEVELOPMENT_REPORT)}}
    OUTPUT.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {OUTPUT} and its manifest', file=sys.stderr)
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
