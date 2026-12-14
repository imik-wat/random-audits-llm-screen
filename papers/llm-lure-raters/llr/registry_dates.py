"""When the registry published the weights that were served (post hoc P11, not registered)."""
from __future__ import annotations
import datetime as dt
import re
from typing import Mapping, Sequence
URL_TEMPLATE = 'https://registry.ollama.ai/v2/library/{name}/manifests/{tag}'
ACCEPT = 'application/vnd.docker.distribution.manifest.v2+json'
USER_AGENT = 'llr-registry-check/1'
METHOD = 'HEAD'
HEADER_DIGEST = 'ollama-content-digest'
HEADER_PUSH = 'ollama-push-time'
BEFORE, AFTER, NOT_MATCHED = ('before', 'after', 'not matched')
NOTE = "Post hoc P11 (docs/DEVIATIONS.md). Push times of the registry's manifests with the digest that was served; not a statement about training data beyond the order of the dates. Not a registered analysis."
_PART = re.compile('[a-z0-9][a-z0-9._-]*')
_DIGEST = re.compile('[0-9a-f]{64}')
_SECONDS = re.compile('[0-9]{1,12}')

def manifest_url(model: str) -> str:
    name, sep, tag = model.partition(':')
    if not sep or not _PART.fullmatch(name) or (not _PART.fullmatch(tag)):
        raise ValueError(f'not a model name of the form name:tag: {model!r}')
    return URL_TEMPLATE.format(name=name, tag=tag)

def parsed_digest(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip().lower().removeprefix('sha256:')
    if not _DIGEST.fullmatch(value):
        raise ValueError(f'malformed content digest: {value!r}')
    return value

def parsed_push_time(value: str | None) -> int | None:
    if value is None:
        return None
    value = value.strip()
    if not _SECONDS.fullmatch(value):
        raise ValueError(f'malformed push time: {value!r}')
    return int(value)

def utc(seconds: int) -> str:
    return dt.datetime.fromtimestamp(seconds, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

def cutoff_seconds(labels_public: dt.date) -> int:
    start = dt.datetime(labels_public.year, labels_public.month, labels_public.day, tzinfo=dt.timezone.utc)
    return int(start.timestamp())

def classify(answer: Mapping, served_digest: str, cutoff: int) -> tuple[str, dict]:
    served = parsed_digest(served_digest)
    headers = answer.get('headers') or {}
    digest = parsed_digest(headers.get(HEADER_DIGEST))
    push = parsed_push_time(headers.get(HEADER_PUSH))
    fields = {'status': answer.get('status'), 'registry_digest': digest, 'served_digest': served, 'push_time': push, 'push_time_utc': utc(push) if push is not None else None}
    if answer.get('status') != 200 or digest is None or push is None or (digest != served):
        return (NOT_MATCHED, fields)
    return (BEFORE if push < cutoff else AFTER, fields)

def summarise(record: Mapping, served: Mapping[str, str], panel: Sequence[str], labels_public: dt.date) -> dict:
    answers = record['answers']
    if sorted(answers) != sorted(served):
        raise ValueError(f'the recorded models differ from the models of the study: {sorted(set(answers) ^ set(served))}')
    if not set(panel) <= set(served):
        raise ValueError('a panel model is not a model of the study')
    for model, answer in answers.items():
        if answer.get('url') != manifest_url(model):
            raise ValueError(f'{model}: the recorded URL is not the manifest URL')
    cutoff = cutoff_seconds(labels_public)
    per_model, classes = ({}, {})
    for model in sorted(answers):
        cls, fields = classify(answers[model], served[model], cutoff)
        per_model[model] = {'class': cls, **fields}
        classes[model] = cls

    def count(models, cls):
        return sum((1 for m in models if classes[m] == cls))
    before_times = [per_model[m]['push_time'] for m in classes if classes[m] == BEFORE]
    return {'labels_public': labels_public.isoformat(), 'cutoff_utc': utc(cutoff), 'models': len(served), 'panel': len(panel), 'counts': {cls: count(served, cls) for cls in (BEFORE, AFTER, NOT_MATCHED)}, 'panel_counts': {cls: count(panel, cls) for cls in (BEFORE, AFTER, NOT_MATCHED)}, 'latest_before_utc': utc(max(before_times)) if before_times else None, 'earliest_before_utc': utc(min(before_times)) if before_times else None, 'not_matched': sorted((m for m in classes if classes[m] == NOT_MATCHED)), 'after': sorted((m for m in classes if classes[m] == AFTER)), 'per_model': per_model, 'requested': record['requested'], 'note': NOTE}
