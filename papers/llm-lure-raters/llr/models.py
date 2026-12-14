"""Inventory of the locally stored open-weight models that are candidates for rating."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from typing import Mapping
STORE = Path('/Volumes/Crucial X9/ollama_models')
LIBRARY = Path('manifests') / 'registry.ollama.ai' / 'library'
BLOBS = Path('blobs')
EXCLUDED_TAGS = {'qwen3.8:27b-mtp-q4_K_M': 'second quantisation of a model that is included under its default tag'}
PARAMS_SUFFIX = '.params'
MAX_MANIFEST_BYTES = 64 * 1024 * 1024
MAX_PARAMS_BYTES = 64 * 1024

def candidate_tags(store: Path=STORE, excluded: 'Mapping[str, str] | None'=None) -> dict:
    excluded = dict(EXCLUDED_TAGS if excluded is None else excluded)
    library = store / LIBRARY
    if not library.is_dir():
        raise ValueError(f'no model library under {store}')
    kept_all: dict[str, Path] = {}
    seen_excluded: set[str] = set()
    for directory in sorted((p for p in library.iterdir() if p.is_dir())):
        kept = []
        for manifest in sorted((p for p in directory.iterdir() if p.is_file() and (not p.name.startswith('.')))):
            tag = f'{directory.name}:{manifest.name}'
            if tag in excluded:
                seen_excluded.add(tag)
                continue
            kept.append((tag, manifest))
        if len(kept) != 1:
            raise ValueError(f'model {directory.name} has {len(kept)} tags after exclusions; the rule needs exactly one')
        kept_all[kept[0][0]] = kept[0][1]
    stale = sorted(set(excluded) - seen_excluded)
    if stale:
        raise ValueError(f'excluded tags not present in the store: {stale}')
    return kept_all

def _parse(raw: bytes, what: str) -> dict:
    try:
        manifest = json.loads(raw)
        manifest['config']['digest']
        for layer in manifest['layers']:
            (layer['digest'], layer['mediaType'], int(layer['size']))
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError(f'unreadable manifest: {what}') from error
    return manifest

def _is_manifest_reference(layer: dict) -> bool:
    media = layer['mediaType']
    return 'manifest' in media and media.endswith('+json')

def _params(store: Path, manifest: dict, tag: str) -> 'dict | None':
    found = [layer for layer in manifest['layers'] if layer['mediaType'].endswith(PARAMS_SUFFIX)]
    if not found:
        return None
    if len(found) > 1:
        raise ValueError(f'{tag}: more than one parameter layer')
    path = store / BLOBS / found[0]['digest'].replace(':', '-')
    if path.stat().st_size > MAX_PARAMS_BYTES:
        raise ValueError(f'{tag}: parameter layer too large')
    try:
        return json.loads(path.read_bytes())
    except ValueError as error:
        raise ValueError(f'{tag}: unreadable parameter layer') from error

def served_entry(store: Path, tag: str, legacy_path: Path, digest: str) -> dict:
    legacy_raw = legacy_path.read_bytes()
    legacy_digest = hashlib.sha256(legacy_raw).hexdigest()
    blob = store / BLOBS / f'sha256-{digest}'
    if blob.is_file():
        if blob.stat().st_size > MAX_MANIFEST_BYTES:
            raise ValueError(f'{tag}: served manifest too large')
        served_raw = blob.read_bytes()
    elif digest == legacy_digest:
        served_raw = legacy_raw
    else:
        raise ValueError(f'{tag}: no manifest in the store has the reported digest {digest[:12]}...')
    if hashlib.sha256(served_raw).hexdigest() != digest:
        raise ValueError(f'{tag}: the served manifest does not hash to the reported digest')
    served = _parse(served_raw, f'{tag} (served)')
    legacy = _parse(legacy_raw, f'{tag} (legacy)')
    if served['config']['digest'] != legacy['config']['digest']:
        raise ValueError(f'{tag}: served and legacy manifests have different configs')
    served_layers = {layer['digest'] for layer in served['layers']}
    legacy_layers = {layer['digest']: layer for layer in legacy['layers']}
    if not served_layers <= set(legacy_layers):
        raise ValueError(f'{tag}: the served manifest has layers the legacy one lacks')
    extra = [legacy_layers[d] for d in set(legacy_layers) - served_layers]
    if not all((_is_manifest_reference(layer) for layer in extra)):
        raise ValueError(f'{tag}: the legacy manifest has weights the served one lacks')
    return {'served_manifest_sha256': digest, 'legacy_manifest_sha256': legacy_digest, 'config_digest': served['config']['digest'], 'layers': len(served['layers']), 'layer_bytes': sum((int(layer['size']) for layer in served['layers'])), 'runner': served.get('runner', ''), 'format': served.get('format', ''), 'default_params': _params(store, served, tag)}

def inventory(reported: Mapping[str, str], store: Path=STORE, excluded: 'Mapping[str, str] | None'=None) -> dict:
    excluded = dict(EXCLUDED_TAGS if excluded is None else excluded)
    tags = candidate_tags(store, excluded)
    missing = sorted(set(tags) - set(reported))
    if missing:
        raise ValueError(f'the server reports no digest for {missing}')
    models = {tag: served_entry(store, tag, path, reported[tag]) for tag, path in tags.items()}
    return {'models': models, 'excluded': excluded}
