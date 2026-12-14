"""Record the registry's answer for the manifest of every model's tag (post hoc P11, not registered)."""
from __future__ import annotations
import argparse
import datetime as dt
import importlib.util
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
PAPER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PAPER))
from llr import registry_dates as rd
from llr import release
BRANCH = 'iccs-llm-lure-raters'
INVENTORY = PAPER / 'config' / 'models.json'
OUTPUT = PAPER / 'config' / 'registry_manifests.json'
ATTEMPTS = 3
WAIT_SECONDS = 5
TIMEOUT_SECONDS = 30
_PAPER_REL = Path('papers') / 'llm-lure-raters'
CODE = tuple((str(p) for p in (_PAPER_REL / 'llr' / 'registry_dates.py', _PAPER_REL / 'scripts' / 'fetch_registry_manifests.py')))

def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, PAPER / 'scripts' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def request_for(model: str) -> urllib.request.Request:
    return urllib.request.Request(rd.manifest_url(model), method=rd.METHOD, headers={'Accept': rd.ACCEPT, 'User-Agent': rd.USER_AGENT})

def _kept(headers) -> dict:
    lower = {k.lower(): v for k, v in headers.items()} if headers is not None else {}
    return {rd.HEADER_DIGEST: lower.get(rd.HEADER_DIGEST), rd.HEADER_PUSH: lower.get(rd.HEADER_PUSH)}

def attempt(request: urllib.request.Request, opener) -> dict:
    at = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    try:
        with opener(request, timeout=TIMEOUT_SECONDS) as response:
            return {'requested_utc': at, 'status': response.status, 'headers': _kept(response.headers), 'error': None}
    except urllib.error.HTTPError as error:
        return {'requested_utc': at, 'status': error.code, 'headers': _kept(error.headers), 'error': f'HTTP {error.code}'}
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return {'requested_utc': at, 'status': None, 'headers': _kept(None), 'error': type(error).__name__ + ': ' + str(error)[:200]}

def fetch(model: str, opener=urllib.request.urlopen, sleep=time.sleep) -> dict:
    request = request_for(model)
    attempts = []
    for number in range(ATTEMPTS):
        result = attempt(request, opener)
        attempts.append(result)
        retry = result['status'] is None or result['status'] >= 500
        if not retry:
            break
        if number + 1 < ATTEMPTS:
            sleep(WAIT_SECONDS)
    last = attempts[-1]
    return {'url': request.full_url, 'status': last['status'], 'headers': last['headers'], 'attempts': attempts}

def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--branch', default=BRANCH)
    parser.add_argument('--out', type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    sample = _script('analyse_sample')
    differing = sample.committed_differences(CODE, args.branch, release.REPO_ROOT)
    if differing:
        print('the code differs from its committed version; nothing requested:', *differing, sep='\n  ', file=sys.stderr)
        return 3
    if args.out.exists():
        print(f'{args.out} exists; nothing requested', file=sys.stderr)
        return 2
    models = sorted(json.loads(INVENTORY.read_text(encoding='utf-8'))['models'])
    answers = {model: fetch(model) for model in models}
    record = {'note': 'Answers of the model registry to one HEAD request per model for the manifest of its tag; only the two headers named are kept. Entry P11 of docs/DEVIATIONS.md.', 'requested': {'method': rd.METHOD, 'url_template': rd.URL_TEMPLATE, 'accept': rd.ACCEPT, 'user_agent': rd.USER_AGENT, 'attempts_at_most': ATTEMPTS}, 'branch_commit': sample.branch_commit(args.branch, release.REPO_ROOT), 'answers': answers}
    args.out.write_text(json.dumps(record, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    print(f'wrote {args.out}', file=sys.stderr)
    return 0
if __name__ == '__main__':
    raise SystemExit(main())
