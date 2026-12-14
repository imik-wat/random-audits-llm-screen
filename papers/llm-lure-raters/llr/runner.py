"""Run a model rater over a list of contracts and keep a complete, resumable record.

Purpose
-------
One *pass* sends every item to one model, once per repeat, and appends one record per request to a
JSON Lines file. The record holds everything needed to audit or re-derive a result: the seed, the
options, the raw reply, the validated answer or the reason it is invalid, the time taken, and
digests of the instrument and of the exact request.

Three passes exist:

* ``development``: the earlier Base sample. The only pass allowed before the registration is
  frozen.
* ``sample``: the 408 published rows, with repeats. Repeat 0 is the label of record.
* ``frame``: every frame contract outside the sample, once (repeat 0).

Guards (each raises instead of proceeding):

* A confirmatory pass (``sample`` or ``frame``) needs a freeze record (``llr/freeze.py``) whose
  instrument digest and file digests all equal what is in use. Until the registration is frozen no
  model can be run on the published rows through this module.
* The model must be in the inventory (``config/models.json``) and the digest the server reports
  must equal the served manifest digest recorded there, so a run uses the weights that were
  inventoried and no other.
* A run directory belongs to one model, one pass, one instrument, one base seed, one server
  version and one set of server settings. A later invocation with anything different is
  refused, so records of different runs cannot mix.
* A record file with an unreadable line stops the run; nothing is skipped silently.
* A reply that the server stopped at its length limit is invalid, whatever its text.
* :func:`other_queues_running` lets the caller refuse to start while another paper's queue uses
  the model server.

Resuming: episodes with a recorded answer (valid or invalid) are not requested again. Episodes
that ended in an error are requested again; every attempt stays in the file.

Side effects: appends to ``<out_dir>/episodes.jsonl`` and writes ``<out_dir>/run.json`` once.
Complexity: linear in the number of episodes.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Iterable, Mapping, Sequence

from . import freeze, prompt
from .backends import Backend, BackendError
from .release import RELEASE_ROOT

PASSES = ("development", "sample", "frame")
CONFIRMATORY_PASSES = ("sample", "frame")
STATUS_OK, STATUS_INVALID, STATUS_ERROR = "ok", "invalid", "error"
EPISODES_FILE = "episodes.jsonl"
RUN_FILE = "run.json"
DEVELOPMENT_SHEET = (Path("papers") / "lure-broadcast" / "results" / "annotation"
                     / "base_sample_blinded.csv")
QUEUE_PID_PATTERN = "queue_*.pid"


class RegistrationError(RuntimeError):
    """A confirmatory pass was requested without a matching freeze record."""


class RunMismatchError(RuntimeError):
    """A run directory already holds a run with other parameters."""


class InventoryError(RuntimeError):
    """The model is not in the inventory, or the server serves other weights under its tag."""


LENGTH_LIMIT_REASON = "the server stopped the reply at its length limit"


def check_inventory(model: str, digest: str, inventory: Mapping) -> None:
    """Raise :class:`InventoryError` unless ``digest`` is the recorded manifest SHA-256 of ``model``."""
    try:
        expected = inventory["models"][model]["served_manifest_sha256"]
    except (KeyError, TypeError) as error:
        raise InventoryError(f"model {model!r} is not in the inventory") from error
    if digest != expected:
        raise InventoryError(f"the server serves {model!r} with digest {digest[:12]}..., "
                             f"the inventory records {expected[:12]}...")


def settings_digest(settings: Mapping) -> str:
    """SHA-256 of the server settings as canonical JSON."""
    body = json.dumps(dict(settings), sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(body.encode("ascii")).hexdigest()


@dataclass(frozen=True)
class Item:
    """One contract as the model may see it. ``key`` identifies the record and is never sent."""

    key: str
    name: str
    symbol: str


def development_items(release_root: Path = RELEASE_ROOT) -> list[Item]:
    """The earlier Base sample: row identifier, name and symbol. No label column is read."""
    path = release_root / DEVELOPMENT_SHEET
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    items = [Item(row["row_id"], row["name"], row["symbol"]) for row in rows]
    if len({item.key for item in items}) != len(items):
        raise ValueError("development sheet has duplicated row identifiers")
    return items


def frame_items(records: Iterable[dict], pass_name: str) -> list[Item]:
    """Items of a confirmatory pass from frame records.

    ``sample`` gives the sampled contracts, keyed by their published row identifier. ``frame``
    gives every other contract, keyed by chain and address.
    """
    if pass_name not in CONFIRMATORY_PASSES:
        raise ValueError(f"{pass_name!r} is not a confirmatory pass")
    items = []
    for record in records:
        sampled = bool(record["sampled_row_id"])
        if pass_name == "sample" and sampled:
            items.append(Item(record["sampled_row_id"], record["name"], record["symbol"]))
        elif pass_name == "frame" and not sampled:
            items.append(Item(f"{record['chain']}|{record['address']}", record["name"],
                              record["symbol"]))
    if len({item.key for item in items}) != len(items):
        raise ValueError("duplicated item key")
    return sorted(items, key=lambda item: item.key)


def seed_for(base_seed: int, repeat: int) -> int:
    """Seed of a repeat: the base seed plus the repeat index. Repeat 0 is the label of record."""
    if base_seed < 0 or repeat < 0:
        raise ValueError("base seed and repeat must not be negative")
    return base_seed + repeat


def episode_id(pass_name: str, model: str, key: str, repeat: int) -> str:
    """Identifier of one request."""
    return f"{pass_name}|{model}|{key}|{repeat}"


def read_records(path: Path) -> list[dict]:
    """All records of an episodes file. Raises ``ValueError`` on a line that is not a record."""
    if not path.exists():
        return []
    records = []
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line)
                record["episode_id"], record["status"]
            except (ValueError, KeyError, TypeError) as error:
                raise ValueError(f"{path}: line {number} is not a readable record") from error
            records.append(record)
    return records


def answered(records: Sequence[dict]) -> set[str]:
    """Identifiers of episodes that already have an answer, valid or invalid."""
    return {record["episode_id"] for record in records
            if record["status"] in (STATUS_OK, STATUS_INVALID)}


def other_queues_running(pid_dirs: Iterable[Path]) -> list[str]:
    """Pid files of queues whose process is alive, as ``path (pid)`` strings.

    A pid file that cannot be read as an integer is reported as running: the caller should look
    before starting, not assume the queue is gone.
    """
    alive = []
    for directory in pid_dirs:
        if not directory.is_dir():
            continue
        for pid_file in sorted(directory.glob(QUEUE_PID_PATTERN)):
            try:
                pid = int(pid_file.read_text(encoding="utf-8").strip())
            except (OSError, ValueError):
                alive.append(f"{pid_file} (unreadable)")
                continue
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                continue
            except PermissionError:
                pass  # the process exists and belongs to someone else
            alive.append(f"{pid_file} ({pid})")
    return alive


def require_frozen(pass_name: str, freeze_file: Path, instrument: str) -> None:
    """Raise :class:`RegistrationError` unless a confirmatory pass is covered by a freeze record."""
    if pass_name not in PASSES:
        raise ValueError(f"unknown pass {pass_name!r}")
    if pass_name not in CONFIRMATORY_PASSES:
        return
    if not freeze_file.exists():
        raise RegistrationError(
            f"pass {pass_name!r} uses the published rows and the registration is not frozen "
            f"({freeze_file.name} is absent)")
    try:
        record = json.loads(freeze_file.read_text(encoding="utf-8"))
        found = freeze.differences(freeze_file.resolve().parents[1], record, instrument)
    except (ValueError, KeyError, TypeError) as error:
        raise RegistrationError(f"{freeze_file.name} is unreadable") from error
    if found:
        raise RegistrationError(f"differs from the frozen registration: {found}")


def request_digest(model: str, system: str, user: str, schema: dict, options: dict) -> str:
    body = json.dumps({"model": model, "system": system, "user": user, "schema": schema,
                       "options": options}, sort_keys=True, ensure_ascii=True)
    return hashlib.sha256(body.encode("ascii")).hexdigest()


def _utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _check_or_write_run_file(out_dir: Path, description: dict) -> None:
    """Write ``run.json`` on first use; afterwards require the identifying fields to be equal."""
    path = out_dir / RUN_FILE
    identity = ("pass", "model", "model_digest", "instrument_digest", "base_seed", "repeats",
                "server_version", "server_settings_sha256")
    if path.exists():
        previous = json.loads(path.read_text(encoding="utf-8"))
        different = [key for key in identity if previous.get(key) != description.get(key)]
        if different:
            raise RunMismatchError(f"{path} holds a run that differs in {different}")
        return
    path.write_text(json.dumps(description, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def run_pass(backend: Backend, model: str, items: Sequence[Item], pass_name: str, repeats: int,
             base_seed: int, out_dir: Path, protocol: str, freeze_file: Path,
             timeout: float = 600.0, limit: "int | None" = None, *,
             inventory: Mapping, server_settings: "Mapping | None" = None,
             before_request: "Callable[[], bool] | None" = None,
             monotonic: Callable[[], float] = time.monotonic,
             now: Callable[[], str] = _utc_now) -> dict:
    """Send every item to ``model`` once per repeat; append one record per request.

    ``limit`` stops after that many new requests (for timing checks). ``inventory`` is the content
    of ``config/models.json``. ``server_settings`` describes how the server was started (recorded,
    and part of the run's identity). ``before_request`` is called before every request; when it
    returns ``False`` the pass stops there (a stop request), and it may block (a memory pause).
    Returns counts of the requests made in this invocation and of the episodes still without an
    answer, and ``stopped`` when ``before_request`` ended the pass.
    Raises :class:`RegistrationError`, :class:`InventoryError`, :class:`RunMismatchError` or
    ``ValueError`` before any request is sent when a guard fails.
    """
    if repeats < 1:
        raise ValueError("repeats must be at least 1")
    if pass_name == "frame" and repeats != 1:
        raise ValueError("the frame pass has one request per contract")
    instrument = prompt.instrument_digest(protocol)
    require_frozen(pass_name, freeze_file, instrument)
    system = prompt.system_message(protocol)
    schema = prompt.answer_schema()
    identity = backend.describe(model)
    if not identity.get("digest"):
        raise ValueError("the backend reports no digest for the model")
    check_inventory(model, identity["digest"], inventory)
    server_version = backend.version()
    settings = dict(server_settings or {})
    out_dir.mkdir(parents=True, exist_ok=True)
    _check_or_write_run_file(out_dir, {
        "pass": pass_name, "model": model, "model_digest": identity["digest"],
        "model_details": identity, "instrument_digest": instrument,
        "instrument_version": prompt.INSTRUMENT_VERSION,
        "protocol_sha256": hashlib.sha256(protocol.encode("utf-8")).hexdigest(),
        "base_seed": base_seed, "repeats": repeats, "items": len(items), "timeout": timeout,
        "server_version": server_version, "server_settings": settings,
        "server_settings_sha256": settings_digest(settings), "first_started_utc": now(),
    })
    episodes_path = out_dir / EPISODES_FILE
    done = answered(read_records(episodes_path))
    counts = {STATUS_OK: 0, STATUS_INVALID: 0, STATUS_ERROR: 0, "skipped_already_answered": 0}
    made = 0
    stopped = False
    with episodes_path.open("a", encoding="utf-8") as handle:
        for repeat in range(repeats):
            seed = seed_for(base_seed, repeat)
            options = {"seed": seed}
            for item in items:
                identifier = episode_id(pass_name, model, item.key, repeat)
                if identifier in done:
                    counts["skipped_already_answered"] += 1
                    continue
                if limit is not None and made >= limit:
                    continue
                if stopped or (before_request is not None and before_request() is False):
                    stopped = True
                    continue
                user = prompt.user_message(item.name, item.symbol)
                record = {
                    "episode_id": identifier, "pass": pass_name, "model": model,
                    "model_digest": identity["digest"], "item_key": item.key, "repeat": repeat,
                    "seed": seed, "options": options, "instrument_digest": instrument,
                    "request_sha256": request_digest(model, system, user, schema, options),
                    "started_utc": now(), "answers": None, "invalid_reason": "", "error": "",
                    "content": "", "thinking": "", "meta": {},
                }
                started = monotonic()
                try:
                    reply = backend.chat(model, system, user, schema, options, timeout)
                except BackendError as error:
                    record.update(status=STATUS_ERROR, error=str(error))
                else:
                    parsed = prompt.parse_answer(reply.content)
                    if reply.meta.get("done_reason") == "length":
                        parsed = prompt.Parsed(False, None, LENGTH_LIMIT_REASON)
                    record.update(content=reply.content, thinking=reply.thinking, meta=reply.meta,
                                  status=STATUS_OK if parsed.valid else STATUS_INVALID,
                                  answers=parsed.answers, invalid_reason=parsed.reason)
                record["seconds"] = monotonic() - started
                handle.write(json.dumps(record, ensure_ascii=True, sort_keys=True) + "\n")
                handle.flush()
                os.fsync(handle.fileno())
                counts[record["status"]] += 1
                made += 1
    total = len(items) * repeats
    still_open = total - len(answered(read_records(episodes_path)))
    return {"requests_made": made, **counts, "episodes": total,
            "episodes_without_answer": still_open, "stopped": stopped}
