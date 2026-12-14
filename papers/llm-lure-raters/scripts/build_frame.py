"""Gate G2: rebuild the sampling frame of the published design and check it against the answer key."""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import frame, release
RELEASE_SCRIPTS = release.RELEASE_ROOT / 'papers' / 'lure-broadcast' / 'scripts'
RELEASE_RESULTS = release.RELEASE_ROOT / 'papers' / 'lure-broadcast' / 'results'
V1_KEY = RELEASE_RESULTS / 'annotation' / 'base_answer_key.json'
LOCAL_RESULTS = release.REPO_ROOT / 'results'
FRAME = PAPER / 'data' / 'frame.jsonl'
REPORT = PAPER / 'results' / 'frame.json'
MANIFEST = PAPER / 'results' / 'frame.manifest.json'
BASE_CHAIN = 'base'

def load_release_draw_script():
    sys.path.insert(0, str(RELEASE_SCRIPTS))
    import build_annotation_sample_v2 as draw
    detector_file = Path(draw.ml.__file__).resolve()
    if release.RELEASE_ROOT.resolve() not in detector_file.parents:
        raise RuntimeError(f'detector loaded from {detector_file}, not from the release copy')
    return (draw, detector_file)

def rank_file(chain: str) -> tuple[Path, str]:
    released = RELEASE_RESULTS / f'{chain}_token_volumes.csv'
    if released.exists():
        return (released, 'release')
    local = LOCAL_RESULTS / f'{chain}_token_volumes.csv'
    if not local.exists():
        raise FileNotFoundError(f'no rank file for {chain}')
    return (local, 'repository')

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--check-only', action='store_true', help='compare and write nothing')
    parser.add_argument('--force', action='store_true', help='overwrite existing outputs')
    args = parser.parse_args()
    if not args.check_only and FRAME.exists() and (not args.force):
        print(f'{FRAME} exists; pass --force to overwrite', file=sys.stderr)
        return 2
    draw, detector_file = load_release_draw_script()
    key = json.loads((release.RELEASE_ROOT / release.ANSWER_KEY).read_text(encoding='utf-8'))
    earlier = [row['address'] for row in json.loads(V1_KEY.read_text(encoding='utf-8'))['rows'].values()]
    population, dropped, inputs, rank_sources = ({}, {}, {}, {})
    for chain in sorted(key['chains']):
        metadata_path = draw.metadata_path(chain)
        loaded = json.loads(metadata_path.read_text(encoding='utf-8'))
        metadata = loaded.get(chain, loaded) if chain == BASE_CHAIN else loaded
        ranks_path, source = rank_file(chain)
        ranks = draw.read_ranks(ranks_path, {address.lower() for address in metadata})
        strata, excluded = draw.build_population(metadata, ranks, earlier if chain == BASE_CHAIN else ())
        population[chain], dropped[chain] = (strata, excluded)
        rank_sources[chain] = source
        for path in (metadata_path, ranks_path):
            root = release.RELEASE_ROOT if release.RELEASE_ROOT in path.parents else release.REPO_ROOT
            inputs[f"{('release' if root == release.RELEASE_ROOT else 'repository')}:{path.relative_to(root)}"] = release.sha256(path)
    problems = frame.verify_against_key(population, dropped, key)
    if problems:
        print(f'rebuilt frame differs from the published design in {len(problems)} places:', file=sys.stderr)
        for line in problems[:40]:
            print('  ' + line, file=sys.stderr)
        return 1
    records = frame.frame_records(population, key)
    report = {'matches_published_design': True, 'summary': frame.summary(records), 'strata': sum((len(strata) for strata in population.values())), 'rank_file_source_by_chain': rank_sources}
    print(f"frame equals the published design: {report['summary']['contracts']} contracts, {report['strata']} strata, {report['summary']['sampled']} sampled")
    if args.check_only:
        return 0
    inputs[f'release:{release.ANSWER_KEY}'] = release.sha256(release.RELEASE_ROOT / release.ANSWER_KEY)
    inputs[f'release:{V1_KEY.relative_to(release.RELEASE_ROOT)}'] = release.sha256(V1_KEY)
    inputs[f'release:{detector_file.relative_to(release.RELEASE_ROOT)}'] = release.sha256(detector_file)
    text = frame.to_json_lines(records)
    FRAME.parent.mkdir(parents=True, exist_ok=True)
    FRAME.write_text(text, encoding='ascii')
    REPORT.write_text(json.dumps(report, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    MANIFEST.write_text(json.dumps({'producer': 'papers/llm-lure-raters/scripts/build_frame.py', 'inputs_sha256': dict(sorted(inputs.items())), 'frame_sha256': release.sha256(FRAME), 'note': 'rank files of four chains are not part of the public release of the earlier study and were read from this repository'}, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {FRAME.relative_to(PAPER)}')
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
