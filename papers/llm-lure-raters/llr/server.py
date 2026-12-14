"""The model server of this study: a pinned runtime, fixed settings, and the record of a start.

Purpose
-------
Every request of every pass goes to one Ollama server started by ``scripts/serve.py`` from a
pinned copy of the runtime on the external drive, never to the desktop application (which updates
itself) and never to a server of another study. The settings are fixed here and recorded, and the
runner makes them part of a run's identity, so a run cannot be resumed under other settings.

Choices, each recorded in every run:

* Runtime 0.40.5, the binary whose SHA-256 is pinned below. It is a byte-identical copy of the
  runtime used for the group's other local-model runs; the desktop application has since updated
  itself to a later version, which is why a pinned copy is used.
* One request at a time (``OLLAMA_NUM_PARALLEL`` 1) and one model in memory. The runner sends
  requests one by one anyway; a single slot also means that two requests are never computed in one
  batch, so differences between repeats come from the seed and not from batching.
* A context of 32,768 tokens, so that models that reason before answering are not cut short (the
  system message is about 1,300 tokens). A reply that still reaches the limit is invalid.
* The model store on the external drive.

Inputs: a port. Outputs: the environment of the server process and the record written at start.
Side effects: none here (the script starts the process). Failure modes: ``ValueError`` on a port
outside the user range.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

RUNTIME_VERSION = "0.40.5"
RUNTIME_DIR = Path("/Volumes/Crucial X9/llr_runs/tools/ollama-0.40.5")
BINARY = RUNTIME_DIR / "Resources" / "ollama"
BINARY_SHA256 = "3501c7c3d9885269fb5b3d141a0a3789e868f6ad15150d4a07b195965be33a5d"
MODEL_STORE = Path("/Volumes/Crucial X9/ollama_models")
DEFAULT_PORT = 11436
CONTEXT_LENGTH = 32768
KEEP_ALIVE = "30m"


def environment(port: int = DEFAULT_PORT) -> dict:
    """The ``OLLAMA_*`` variables of the server process."""
    if not 1024 < port < 65536:
        raise ValueError("port outside the user range")
    return {
        "OLLAMA_HOST": f"127.0.0.1:{port}",
        "OLLAMA_MODELS": str(MODEL_STORE),
        "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_MAX_LOADED_MODELS": "1",
        "OLLAMA_CONTEXT_LENGTH": str(CONTEXT_LENGTH),
        "OLLAMA_KEEP_ALIVE": KEEP_ALIVE,
    }


def settings(port: int = DEFAULT_PORT) -> dict:
    """What identifies the server of a run: runtime, binary digest and environment."""
    return {"runtime_version": RUNTIME_VERSION, "binary_sha256": BINARY_SHA256,
            "environment": environment(port)}


def file_sha256(path: Path) -> str:
    """SHA-256 of a file, read in blocks."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def port_of(host: str) -> int:
    """Port of an ``http://127.0.0.1:<port>`` address."""
    tail = host.rstrip("/").rsplit(":", 1)
    if len(tail) != 2 or not tail[1].isdigit():
        raise ValueError(f"no port in {host!r}")
    return int(tail[1])
