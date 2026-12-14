"""Run the registered confirmatory passes (docs/PREREG.md section 4), one model at a time.

Order, fixed in the registration: first the ``frame`` pass (the 5,206 contracts outside the
published sample, one repeat) by the nine models that the compute rule admits, then the ``sample``
pass (the 408 published rows, five repeats) by all eleven models. The frame pass comes first so
that the sheet of the second human round, which needs the panel's votes, can be built while the
sample pass runs. Base seed 20270105; the seed of repeat r is the base seed plus r. Within a pass,
models run smallest weights first. Memory gate, stop file and resumption as in
``scripts/queue_development.py``.

Refuses to start: without the freeze record; while the OpenTimestamps proof of the freeze record
is not anchored in a Bitcoin block (``--without-anchor`` overrides, and the log says so); when the
frame readers here differ from those of ``results/development_report.json``; when the item counts
differ from the registered ones; and for the reasons of ``llr.queue.preflight``. Each model's run
is checked against the freeze record by ``llr.runner.run_pass``.

Usage: python scripts/queue_confirmatory.py [--limit N] [--without-anchor]
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))

from llr import frame, memory, prompt, queue, runner, server  # noqa: E402
from llr.backends import OllamaBackend  # noqa: E402

RUNS_ROOT = Path("/Volumes/Crucial X9/llr_runs")
OTHER_QUEUE_DIRS = (Path("/Volumes/Crucial X9/ptl_runs"),)
INVENTORY_FILE = PAPER / "config" / "models.json"
FRAME_FILE = PAPER / "data" / "frame.jsonl"
FREEZE_FILE = PAPER / "docs" / "prereg_freeze.json"
DEVELOPMENT_REPORT = PAPER / "results" / "development_report.json"
OTS = Path("/Volumes/Crucial X9/ptl_runs/tools/ots-venv/bin/ots")
BASE_SEED = 20270105
FRAME_REPEATS = 1
SAMPLE_REPEATS = 5
FRAME_ITEMS = 5206
SAMPLE_ITEMS = 408
FRAME_READERS = ("gemma4:31b", "gpt-oss:20b", "granite4.1:30b", "llama3.3:70b", "llama4:16x17b",
                 "mistral-small3.1:24b", "mistral-small3.2:24b", "nemotron-3.5-lightning:30b",
                 "qwen3.8:27b")
RESERVE_GIB = 24
FLOOR_GIB = 8


def proof_anchored(ots_file: Path, ots: Path = OTS) -> bool:
    """Whether the OpenTimestamps proof holds a Bitcoin block attestation."""
    if not ots_file.exists() or not ots.exists():
        return False
    shown = subprocess.run([str(ots), "info", str(ots_file)], capture_output=True, text=True)
    return shown.returncode == 0 and "BitcoinBlockHeaderAttestation" in shown.stdout


def steps(inventory: dict, records: list) -> list:
    """The two registered steps, after checking readers and item counts."""
    frame_items = runner.frame_items(records, "frame")
    sample_items = runner.frame_items(records, "sample")
    if len(frame_items) != FRAME_ITEMS or len(sample_items) != SAMPLE_ITEMS:
        raise ValueError(f"item counts {len(frame_items)} / {len(sample_items)} differ from "
                         f"{FRAME_ITEMS} / {SAMPLE_ITEMS}")
    return [queue.Step("frame", tuple(queue.order_models(inventory, list(FRAME_READERS))),
                       tuple(frame_items), FRAME_REPEATS, BASE_SEED),
            queue.Step("sample", tuple(queue.order_models(inventory)), tuple(sample_items),
                       SAMPLE_REPEATS, BASE_SEED)]


def readers_agree(report: dict) -> bool:
    """Whether the compute rule of the development report admits exactly ``FRAME_READERS``."""
    rule = report.get("compute_rule", {})
    return bool(rule.get("decided")) and sorted(rule.get("frame_readers", [])) == sorted(FRAME_READERS)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", default=f"http://127.0.0.1:{server.DEFAULT_PORT}")
    parser.add_argument("--limit", type=int, default=None, help="requests per model (smoke test)")
    parser.add_argument("--runs-root", type=Path, default=RUNS_ROOT)
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--without-anchor", action="store_true")
    args = parser.parse_args()

    runs_root = args.runs_root
    pid_file = runs_root / "queue_llr_confirmatory.pid"
    stop_file = runs_root / "STOP_confirmatory"
    if not FREEZE_FILE.exists():
        print("not starting: the registration is not frozen", file=sys.stderr)
        return 3
    anchored = proof_anchored(FREEZE_FILE.with_name(FREEZE_FILE.name + ".ots"))
    if not anchored and not args.without_anchor:
        print("not starting: the timestamp proof of the freeze record is not anchored yet "
              "(run ots upgrade)", file=sys.stderr)
        return 3
    report = json.loads(DEVELOPMENT_REPORT.read_text(encoding="utf-8"))
    if not readers_agree(report):
        print("not starting: frame readers differ from the development report", file=sys.stderr)
        return 3
    inventory = json.loads(INVENTORY_FILE.read_text(encoding="utf-8"))
    records = frame.from_json_lines(FRAME_FILE.read_text(encoding="ascii"))
    try:
        planned = steps(inventory, records)
    except ValueError as error:
        print(f"not starting: {error}", file=sys.stderr)
        return 3
    backend = OllamaBackend(args.host)
    try:
        settings = queue.preflight(backend, runs_root, OTHER_QUEUE_DIRS, stop_file,
                                   server.port_of(args.host), server.RUNTIME_VERSION)
    except ValueError as error:
        print(f"not starting: {error}", file=sys.stderr)
        return 3
    log = queue.file_logger(runs_root / "logs" / "queue_confirmatory.log")

    pid_file.write_text(f"{os.getpid()}\n", encoding="utf-8")
    log(f"QUEUE STARTED confirmatory seed={BASE_SEED} anchored={anchored} limit={args.limit} "
        f"server={server.RUNTIME_VERSION} "
        + "; ".join(f"{s.pass_name}: {len(s.models)} models x {len(s.items)} items x {s.repeats}"
                    for s in planned))
    try:
        result = queue.run_steps(backend, planned, runs_root=runs_root,
                                 protocol=prompt.protocol_text(), freeze_file=FREEZE_FILE,
                                 inventory=inventory, settings=settings, stop_file=stop_file,
                                 log=log, reserve_bytes=RESERVE_GIB * memory.GIB,
                                 floor_bytes=FLOOR_GIB * memory.GIB, timeout=args.timeout,
                                 limit=args.limit)
        if not result["stopped"]:
            log(f"QUEUE FINISHED refused={result['refused']}")
        return 0 if result["refused"] == 0 else 1
    finally:
        pid_file.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
