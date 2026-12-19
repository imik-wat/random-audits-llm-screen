"""Analysis of the post hoc experiment P19 (docs/DEVIATIONS.md, ``llr/screening_analysis.py``)."""
from __future__ import annotations
import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
sys.path.insert(0, str(PAPER / 'scripts'))
from llr import queue, release, runner, screening
from llr import screening_analysis as sa
import describe_screen as p9
import run_screening as rs
OUTPUT = PAPER / 'results' / 'screening.json'
OUTPUT_MANIFEST = PAPER / 'results' / 'screening.manifest.json'
REL = 'papers/llm-lure-raters/'
CODE = tuple((REL + name for name in ('llr/screening_analysis.py', 'scripts/posthoc_screening.py', 'llr/screening.py', 'config/screening_data.json', 'llr/posthoc_exact.py', 'llr/estimators.py', 'llr/simulation.py')))

def episodes(runs_root: Path, model: str, review: str) -> Path:
    return runs_root / 'screening' / queue.slug(model) / review / runner.EPISODES_FILE

def seconds(path: Path) -> float:
    return sum((float(r['seconds']) for r in runner.read_records(path)))

def one(task: tuple[str, str]) -> tuple[str, dict]:
    runs_root, review = (Path(task[0]), task[1])
    data = runs_root / 'synergy'
    records = screening.records(data / 'data_v1', review)
    labels = screening.labels(data / 'data_v1', review)
    about = screening.description(data / 'data' / 'reviews.csv', review)
    paths = {model: episodes(runs_root, model, review) for model in screening.MODELS}
    decisions = {m: screening.decisions(path, list(records)) for m, path in paths.items()}
    result = sa.review(review, labels, records, f"{about['title']} {about['question']}", decisions)
    result['machine_hours'] = {m: seconds(path) / 3600 for m, path in paths.items()}
    result['error_attempts'] = {m: sum((1 for r in runner.read_records(path) if r['status'] == runner.STATUS_ERROR)) for m, path in paths.items()}
    return (review, result)

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--runs-root', type=Path, default=p9.RUNS_ROOT)
    parser.add_argument('--branch', default=p9.BRANCH)
    parser.add_argument('--workers', type=int, default=4)
    args = parser.parse_args(argv)
    second = p9._script('analyse_second_round')
    differing = second.committed_differences(CODE, args.branch, release.REPO_ROOT)
    if differing:
        print('the code differs from its committed version; nothing read:', *differing, sep='\n  ', file=sys.stderr)
        return 3
    if OUTPUT.exists() or OUTPUT_MANIFEST.exists():
        print(f'{OUTPUT} or its manifest exists; nothing written', file=sys.stderr)
        return 2
    rs.check_data(args.runs_root / 'synergy')
    tasks = [(str(args.runs_root), review) for review in screening.REVIEWS]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        reviews = dict(pool.map(one, tasks))
    result = {'note': sa.NOTE, 'trial': False, 'reviews': reviews, 'settings': {'confidence': sa.CONFIDENCE, 'draws': sa.DRAWS, 'betting_draws': sa.BETTING_DRAWS, 'seed': sa.SEED, 'random_rows': list(sa.RANDOM_ROWS), 'strata': sa.STRATA, 'models': list(screening.MODELS)}}
    manifest = {'producer': REL + 'scripts/posthoc_screening.py', 'note': sa.NOTE, 'trial': False, 'branch': args.branch, 'branch_commit': second.branch_commit(args.branch, release.REPO_ROOT), 'code_sha256': {path: release.sha256(release.REPO_ROOT / path) for path in CODE}, 'inputs_sha256': {**{f'data:{name}': digest for name, digest in json.loads(rs.DATA_FILE.read_text(encoding='utf-8'))['sha256'].items()}, **{f'episodes:screening/{queue.slug(m)}/{r}': release.sha256(episodes(args.runs_root, m, r)) for m in screening.MODELS for r in screening.REVIEWS}}}
    OUTPUT.write_text(json.dumps(result, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    OUTPUT_MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {OUTPUT} and its manifest', file=sys.stderr)
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
