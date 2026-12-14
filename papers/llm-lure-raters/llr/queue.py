"""Pieces of the queue that runs one pass for several models, one model at a time.

Purpose
-------
``scripts/queue_development.py`` (and later the confirmatory queues) run models one after another
on a machine whose memory other studies share. This module holds the parts that decide something,
so that they are tested without a server:

* :func:`server_settings` reads the record written by ``scripts/serve.py`` and returns the settings
  that the runner records, after checking that the record belongs to the port in use.
* :func:`order_models` fixes the order: smallest weights first, so that the timing of the small
  models is known before the large ones take the machine.
* :class:`Gate` is called before every request. It ends the pass when the stop file exists, and,
  when available memory falls below a floor, unloads the model and waits until there is room for
  it again, so the queue yields memory to other jobs instead of pushing the machine into swap.
* :func:`run_steps` runs a sequence of :class:`Step` (a pass, its models, items, repeats and base
  seed) in the given order, one model at a time, with a gate per model, and unloads every model
  after its pass. A refused model (wrong digest, mismatched run, server error) is logged and
  counted and the queue goes on; the stop file ends the whole queue.

Side effects: :class:`Gate` and :func:`run_steps` call the functions they are given (sleep,
memory, unload, log) and :func:`run_steps` writes run records through ``llr.runner``.
Failure modes: ``ValueError`` for a missing, unreadable or mismatched server record, or an unknown
model name.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Mapping, Sequence

from . import memory, runner
from .backends import BackendError

SETTINGS_KEYS = ("runtime_version", "binary_sha256", "environment")


def server_settings(record_file: Path, port: int) -> dict:
    """Settings of the running server from its record; raises unless the record is for ``port``."""
    if not record_file.exists():
        raise ValueError(f"no server record at {record_file}; start the server with scripts/serve.py")
    try:
        record = json.loads(record_file.read_text(encoding="utf-8"))
        settings = {key: record[key] for key in SETTINGS_KEYS}
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError(f"{record_file} is unreadable") from error
    if record.get("port") != port:
        raise ValueError(f"the server record is for port {record.get('port')}, not {port}")
    return settings


def order_models(inventory: Mapping, names: "Sequence[str] | None" = None) -> list[str]:
    """Models of the inventory (or the named subset), smallest weights first, then by name."""
    models = inventory["models"]
    chosen = list(models) if not names else list(names)
    unknown = [name for name in chosen if name not in models]
    if unknown:
        raise ValueError(f"not in the inventory: {unknown}")
    if len(set(chosen)) != len(chosen):
        raise ValueError("a model is named twice")
    return sorted(chosen, key=lambda name: (models[name]["layer_bytes"], name))


@dataclass
class Gate:
    """Called before every request; returns ``False`` to end the pass."""

    stop_file: Path
    model_bytes: int
    reserve_bytes: int
    floor_bytes: int
    available: Callable[[], int]
    unload: Callable[[], None]
    sleep: Callable[[float], None]
    log: Callable[[str], None]
    poll_seconds: float = 60.0
    pauses: int = field(default=0, init=False)

    def wait_for_room(self) -> bool:
        """Block until the model may be loaded; ``False`` if the stop file appears meanwhile."""
        announced = False
        while True:
            now = self.available()
            if memory.may_load(now, self.model_bytes, self.reserve_bytes):
                break
            if self.stop_file.exists():
                return False
            if not announced:
                need = memory.bytes_needed(self.model_bytes, self.reserve_bytes) / memory.GIB
                self.log(f"waiting for memory: {now / memory.GIB:.1f} GiB available, "
                         f"{need:.1f} GiB needed")
                announced = True
            self.sleep(self.poll_seconds)
        if announced:
            self.log("memory available again")
        return True

    def __call__(self) -> bool:
        if self.stop_file.exists():
            self.log(f"stop file {self.stop_file.name} found; ending the pass between requests")
            return False
        if self.available() >= self.floor_bytes:
            return True
        self.pauses += 1
        self.log(f"available memory below {self.floor_bytes / memory.GIB:.0f} GiB; "
                 "unloading the model and pausing")
        self.unload()
        return self.wait_for_room()


@dataclass(frozen=True)
class Step:
    """One pass for several models: run in the order of ``models``."""

    pass_name: str
    models: tuple
    items: tuple
    repeats: int
    base_seed: int


def slug(model: str) -> str:
    """Directory name of a model's run."""
    return model.replace(":", "_").replace("/", "_")


def run_steps(backend, steps: Sequence[Step], *, runs_root: Path, protocol: str, freeze_file: Path,
              inventory: Mapping, settings: Mapping, stop_file: Path, log: Callable[[str], None],
              reserve_bytes: int, floor_bytes: int,
              available: Callable[[], int] = memory.available_bytes,
              sleep: Callable[[float], None] = time.sleep, timeout: float = 600.0,
              limit: "int | None" = None, run_pass: Callable = runner.run_pass) -> dict:
    """Run every step in order; returns ``{"refused": n, "stopped": bool}``."""
    refused = 0
    for step in steps:
        for model in step.models:
            gate = Gate(stop_file=stop_file, model_bytes=inventory["models"][model]["layer_bytes"],
                        reserve_bytes=reserve_bytes, floor_bytes=floor_bytes, available=available,
                        unload=lambda m=model: backend.unload(m), sleep=sleep, log=log)
            if not gate.wait_for_room():
                log(f"QUEUE STOPPED before {step.pass_name} {model}")
                return {"refused": refused, "stopped": True}
            log(f"{step.pass_name} {model} begins")
            started = time.monotonic()
            try:
                counts = run_pass(backend, model, list(step.items), step.pass_name, step.repeats,
                                  step.base_seed, runs_root / step.pass_name / slug(model),
                                  protocol, freeze_file, timeout=timeout, limit=limit,
                                  inventory=inventory, server_settings=dict(settings),
                                  before_request=gate)
            except (runner.InventoryError, runner.RunMismatchError, runner.RegistrationError,
                    BackendError, ValueError) as error:
                refused += 1
                log(f"{step.pass_name} {model} REFUSED: {error}")
                continue
            finally:
                try:
                    backend.unload(model)
                except BackendError as error:
                    log(f"unload of {model} failed: {error}")
            minutes = (time.monotonic() - started) / 60
            log(f"{step.pass_name} {model} ended in {minutes:.1f} min, pauses={gate.pauses}: "
                + json.dumps(counts, sort_keys=True))
            if counts["stopped"]:
                log("QUEUE STOPPED")
                return {"refused": refused, "stopped": True}
    return {"refused": refused, "stopped": False}


def preflight(backend, runs_root: Path, other_queue_dirs: Sequence[Path], stop_file: Path,
              port: int, runtime_version: str) -> dict:
    """Checks before a queue starts; returns the server settings or raises ``ValueError``."""
    busy = runner.other_queues_running([*other_queue_dirs, runs_root])
    if busy:
        raise ValueError("another queue is running: " + ", ".join(busy))
    if stop_file.exists():
        raise ValueError(f"remove {stop_file} first")
    settings = server_settings(runs_root / "server" / "server.json", port)
    version = backend.version()
    if version != runtime_version:
        raise ValueError(f"server reports {version}, expected {runtime_version}")
    return settings


def file_logger(log_file: Path) -> Callable[[str], None]:
    """A log function that appends UTC-stamped lines to ``log_file`` and prints them."""
    from datetime import datetime, timezone
    log_file.parent.mkdir(parents=True, exist_ok=True)

    def log(message: str) -> None:
        stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with log_file.open("a", encoding="utf-8") as handle:
            handle.write(f"{stamp} {message}\n")
        print(f"{stamp} {message}", flush=True)
    return log
