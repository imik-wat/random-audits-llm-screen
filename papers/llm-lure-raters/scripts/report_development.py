"""Summarise the development pass: ``results/development_report.json``."""
from __future__ import annotations
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import development, runner
RUNS_ROOT = Path('/Volumes/Crucial X9/llr_runs')
OUTPUT = PAPER / 'results' / 'development_report.json'
SAMPLE_REQUESTS = 408 * 5
FRAME_REQUESTS = 5206

def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--runs-root', type=Path, default=RUNS_ROOT)
    args = parser.parse_args()
    reference = development.development_reference()
    models = {}
    for run_dir in sorted((args.runs_root / 'development').iterdir()):
        run_file = run_dir / runner.RUN_FILE
        if not run_file.exists():
            continue
        run = json.loads(run_file.read_text(encoding='utf-8'))
        records = runner.read_records(run_dir / runner.EPISODES_FILE)
        summary = development.summarise(records, reference, run['items'], run['repeats'])
        summary['complete'] = summary['episodes_answered'] == summary['episodes_designed']
        summary['sample_hours'] = development.projected_hours(summary['seconds_mean'], SAMPLE_REQUESTS)
        summary['frame_hours'] = development.projected_hours(summary['seconds_mean'], FRAME_REQUESTS)
        summary['server_version'] = run['server_version']
        summary['model_digest'] = run['model_digest']
        models[run['model']] = summary
    report = {'note': 'development rows only (earlier Base sample, outside the frame); not a result', 'written_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), 'reference_rows': len(reference), 'reference_lures': sum(reference.values()), 'gate': development.GATE, 'models': models, 'compute_rule': development.frame_readers(models) if models and all((s['complete'] for s in models.values())) else {'decided': False, 'reason': 'development pass not complete'}}
    OUTPUT.write_text(json.dumps(report, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    for model, s in models.items():
        kappa = '-' if s['dev_kappa'] is None else f"{s['dev_kappa']:.2f}"
        print(f"{model:28s} {s['episodes_answered']:4d}/{s['episodes_designed']} valid0 {s['repeat0_valid']}/{s['repeat0_answered']} mean {s['seconds_mean'] or 0:5.1f}s frame {s['frame_hours'] or 0:5.1f}h changed {s['repeat_items_changed']}/{s['repeat_items_complete']} kappa {kappa}")
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
