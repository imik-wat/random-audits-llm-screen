"""Model backends: a local Ollama server, and a scripted stand-in for tests.

Purpose
-------
The runner talks to a model through the small interface :class:`Backend`. Two implementations:

* :class:`OllamaBackend` sends one chat request per contract to a local Ollama server over HTTP.
  The transport is injected, so the request it builds and the reply it reads are tested without a
  server. No paid interface is used anywhere.
* :class:`FakeBackend` answers from a function supplied by a test.

Security notes: the server address is given explicitly and must be a loopback address; replies are
treated as untrusted text and only parsed by ``llr.prompt.parse_answer``.

Failure modes: transport and protocol failures raise :class:`BackendError`, which the runner
records as an error episode. Nothing is retried here.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Callable, Protocol

LOOPBACK_HOSTS = ("127.0.0.1", "localhost", "::1")
Transport = Callable[[str, "bytes | None", float], bytes]


class BackendError(RuntimeError):
    """A request could not be completed or its reply could not be read."""


@dataclass(frozen=True)
class Reply:
    """What a backend returned for one request."""

    content: str
    thinking: str
    meta: dict


class Backend(Protocol):
    """The interface the runner needs."""

    def describe(self, model: str) -> dict:
        """Identity of the model as the backend reports it (at least a digest)."""

    def version(self) -> str:
        """Version string of the server software."""

    def chat(self, model: str, system: str, user: str, schema: dict, options: dict,
             timeout: float) -> Reply:
        """One request, one reply."""


def http_transport(url: str, body: "bytes | None", timeout: float) -> bytes:
    """POST ``body`` as JSON (or GET when ``body`` is ``None``) and return the response bytes."""
    request = urllib.request.Request(url, data=body, method="POST" if body is not None else "GET",
                                     headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read()
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        raise BackendError(f"{type(error).__name__}: {error}") from error


def check_loopback(base_url: str) -> str:
    """Return ``base_url`` without a trailing slash; raise unless it is plain HTTP on loopback."""
    parts = urllib.parse.urlsplit(base_url)
    if parts.scheme != "http" or parts.hostname not in LOOPBACK_HOSTS or parts.port is None:
        raise ValueError("the model server must be given as http://<loopback address>:<port>")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("the model server address must not carry credentials or a query")
    return base_url.rstrip("/")


class OllamaBackend:
    """Chat requests to a local Ollama server. One request per call, not streamed."""

    def __init__(self, base_url: str, transport: Transport = http_transport) -> None:
        self.base_url = check_loopback(base_url)
        self._transport = transport

    @staticmethod
    def build_request(model: str, system: str, user: str, schema: dict, options: dict) -> dict:
        """The request body. ``options`` are passed through unchanged and recorded by the runner."""
        return {
            "model": model,
            "stream": False,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "format": schema,
            "options": dict(options),
        }

    def listed(self) -> list:
        """The server's model list (``/api/tags``), as given."""
        raw = self._transport(f"{self.base_url}/api/tags", None, 30.0)
        try:
            listed = json.loads(raw)["models"]
        except (ValueError, KeyError, TypeError) as error:
            raise BackendError("unreadable model list") from error
        if not isinstance(listed, list):
            raise BackendError("unreadable model list")
        return listed

    def describe(self, model: str) -> dict:
        for entry in self.listed():
            if entry.get("name") == model or entry.get("model") == model:
                details = entry.get("details") or {}
                return {"model": model, "digest": entry.get("digest"), "size": entry.get("size"),
                        "quantization": details.get("quantization_level"),
                        "parameter_size": details.get("parameter_size")}
        raise BackendError(f"model {model!r} is not in the server's list")

    def version(self) -> str:
        raw = self._transport(f"{self.base_url}/api/version", None, 30.0)
        try:
            version = json.loads(raw)["version"]
        except (ValueError, KeyError, TypeError) as error:
            raise BackendError("unreadable server version") from error
        if not isinstance(version, str) or not version:
            raise BackendError("the server reports no version")
        return version

    def unload(self, model: str) -> None:
        """Ask the server to release the model's memory now (``keep_alive`` 0)."""
        body = json.dumps({"model": model, "keep_alive": 0}).encode("utf-8")
        self._transport(f"{self.base_url}/api/generate", body, 120.0)

    def chat(self, model: str, system: str, user: str, schema: dict, options: dict,
             timeout: float) -> Reply:
        body = json.dumps(self.build_request(model, system, user, schema, options),
                          ensure_ascii=False).encode("utf-8")
        raw = self._transport(f"{self.base_url}/api/chat", body, timeout)
        try:
            payload = json.loads(raw)
            message = payload["message"]
            content = message["content"]
        except (ValueError, KeyError, TypeError) as error:
            raise BackendError("unreadable chat reply") from error
        if not isinstance(content, str):
            raise BackendError("chat reply content is not text")
        if payload.get("done") is not True:
            raise BackendError("chat reply is not complete")
        meta = {key: payload.get(key) for key in (
            "done_reason", "total_duration", "load_duration", "prompt_eval_count", "eval_count")}
        thinking = message.get("thinking") or ""
        return Reply(content=content, thinking=thinking if isinstance(thinking, str) else "",
                     meta=meta)


class FakeBackend:
    """A scripted backend for tests. ``answer`` maps a request to reply text or raises."""

    def __init__(self, answer: Callable[[str, str, dict], str], digest: str = "fake-digest",
                 server_version: str = "fake-server", meta: "dict | None" = None) -> None:
        self._answer = answer
        self._digest = digest
        self._version = server_version
        self._meta = dict(meta or {})
        self.calls: list[dict] = []
        self.unloaded: list[str] = []

    def describe(self, model: str) -> dict:
        return {"model": model, "digest": self._digest}

    def unload(self, model: str) -> None:
        self.unloaded.append(model)

    def version(self) -> str:
        return self._version

    def chat(self, model: str, system: str, user: str, schema: dict, options: dict,
             timeout: float) -> Reply:
        self.calls.append({"model": model, "system": system, "user": user, "schema": schema,
                           "options": dict(options), "timeout": timeout})
        return Reply(content=self._answer(model, user, options), thinking="", meta=dict(self._meta))
