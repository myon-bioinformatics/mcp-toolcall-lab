"""Read-only source dispatch and explicit local snapshot capture; no MCP dependency."""
from __future__ import annotations

import argparse, hashlib, inspect, json
from datetime import datetime, timezone; from pathlib import Path; from urllib.parse import urlsplit; from urllib.request import build_opener, HTTPRedirectHandler, Request

from .adapters.html_snapshot import MAX_BYTES, extract


class Registry:
    """Trusted handlers only; request JSON cannot import or evaluate code."""

    def __init__(self):
        self._operations = {}

    def register(self, provider, operation, handler, *, network=False):
        key = (provider, operation)
        if key in self._operations:
            raise ValueError('duplicate source operation')
        self._operations[key] = (handler, network)

    def invoke(self, provider, operation, arguments, *, allow_network=False):
        if not isinstance(provider, str) or not isinstance(operation, str) or not isinstance(arguments, dict):
            raise ValueError('provider/operation must be strings and arguments an object')
        if not all(isinstance(key, str) for key in arguments):
            raise ValueError('argument names must be strings')
        if type(allow_network) is not bool:
            raise ValueError('allow_network must be boolean')
        try:
            handler, network = self._operations[(provider, operation)]
        except KeyError:
            raise ValueError('unknown source operation') from None
        try:
            inspect.signature(handler).bind(**arguments)
        except TypeError:
            raise ValueError('invalid operation arguments') from None
        if network and not allow_network:
            raise ValueError('network operation requires explicit allow_network')
        return {'provider': provider, 'operation': operation, 'data': handler(**arguments)}


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _url(url):
    if not isinstance(url, str):
        raise ValueError('source URL must be a string')
    parts = urlsplit(url)
    if parts.scheme not in {'http', 'https'} or not parts.hostname or parts.username or parts.password:
        raise ValueError('source URL must be HTTP(S) without embedded credentials')
    return url


def fetch_bytes(url, *, accept, content_types, label, limit=MAX_BYTES, opener=None):
    """One bounded GET, no retries/redirects/assets; the body and its declared charset (or None).

    Shared by every provider that reads a single public URL (HTML snapshots, PokéAPI JSON).
    Not registered in the dispatcher or MCP: this is not a remote URL proxy.
    """
    request = Request(_url(url), headers={
        'User-Agent': 'mcp-toolcall-lab/source-snapshot', 'Accept': accept, 'Accept-Encoding': 'identity'})
    open_request = opener or build_opener(_NoRedirect()).open
    with open_request(request, timeout=15) as response:
        if response.status != 200:
            raise ValueError('expected HTTP 200')
        if response.headers.get_content_type() not in content_types:
            raise ValueError(f'response is not {label}')
        if response.headers.get('Content-Encoding', 'identity').lower() != 'identity':
            raise ValueError('compressed response is not supported')
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError(f'{label} response exceeds {limit // (1024 * 1024)} MiB')
        return raw, response.headers.get_content_charset()


def fetch_snapshot(url, *, opener=None):
    """One bounded GET of an HTML page; explicit local use only.

    Charset comes from Content-Type or defaults to UTF-8 (strict decoding).
    """
    raw, charset = fetch_bytes(url, accept='text/html,application/xhtml+xml', opener=opener,
                               content_types={'text/html', 'application/xhtml+xml'}, label='HTML')
    encoding = charset or 'utf-8'
    return make_snapshot(raw.decode(encoding), url, fetched_at=datetime.now(timezone.utc).isoformat(),
                         encoding=encoding, response_sha256=hashlib.sha256(raw).hexdigest())


def make_snapshot(html, url, *, fetched_at=None, encoding='utf-8', response_sha256=None):
    if not isinstance(html, str) or len(html.encode('utf-8')) > MAX_BYTES:
        raise ValueError('HTML must be a string of at most 2 MiB')
    return {'schema': 'html-snapshot/1', 'url': _url(url), 'html': html,
            'fetched_at': fetched_at, 'encoding': encoding,
            'response_sha256': response_sha256,
            'content_sha256': hashlib.sha256(html.encode('utf-8')).hexdigest()}


def extract_snapshot(snapshot, profile='generic', selector=None, include_css=False, stylesheets=None):
    if not isinstance(snapshot, dict) or snapshot.get('schema') != 'html-snapshot/1':
        raise ValueError('expected html-snapshot/1')
    checked = make_snapshot(snapshot.get('html'), snapshot.get('url'))
    if checked['content_sha256'] != snapshot.get('content_sha256'):
        raise ValueError('snapshot content hash mismatch')
    return {'snapshot': {k: snapshot.get(k) for k in
                         ('schema', 'url', 'fetched_at', 'content_sha256', 'response_sha256', 'encoding')},
            'extraction': extract(snapshot['html'], snapshot['url'], profile, selector,
                                  include_css, stylesheets)}


def default_registry(*, niconico_adapter=None):
    from .adapters.wikipedia import article
    registry = Registry()
    registry.register('html', 'extract', extract_snapshot)
    from .adapters.css_inspect import inspect_css
    registry.register('css', 'inspect', inspect_css)
    registry.register('wikipedia', 'article', article, network=True)
    from .adapters.pokeapi import pokemon, pokemon_source
    registry.register('pokeapi', 'pokemon', pokemon, network=True)
    registry.register('pokeapi', 'source', pokemon_source)
    from .adapters import keyless                       # 🌐 keyless public APIs: one GET of JSON each (allow_network)
    get = lambda url: (lambda raw, charset: raw.decode(charset or 'utf-8'))(*fetch_bytes(
        url, accept='application/json', content_types={'application/json'}, label='JSON'))
    reader = lambda name: lambda **arguments: keyless.read(name, arguments, get)   # (the arguments cannot pick another reader)
    for name in keyless.TOOLS:
        registry.register('keyless', name, reader(name), network=True)
    if niconico_adapter is not None:
        from .adapters.niconico_source import register_niconico
        register_niconico(registry, niconico_adapter)
    return registry


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('request', type=Path, help='JSON request, local HTML with --html-url, or new snapshot destination with --fetch-url')
    parser.add_argument('--allow-network', action='store_true')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--fetch-url', help='GET once and create snapshot; existing files are never overwritten')
    mode.add_argument('--html-url', help='extract local UTF-8 HTML with this source URL; never fetch')
    args = parser.parse_args(argv)
    try:
        if args.fetch_url:
            if not args.allow_network:
                raise ValueError('--fetch-url requires --allow-network')
            if args.request.exists() or args.request.is_symlink():
                raise ValueError('snapshot destination already exists')
            snapshot = fetch_snapshot(args.fetch_url)
            with args.request.open('x', encoding='utf-8') as output:
                json.dump(snapshot, output, ensure_ascii=False)
            result = {k: v for k, v in snapshot.items() if k != 'html'}
        elif args.html_url is not None:
            if args.allow_network:
                raise ValueError('--html-url is offline; omit --allow-network')
            with args.request.open('rb') as source:
                raw = source.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES:
                raise ValueError('HTML must be at most 2 MiB')
            snapshot = make_snapshot(raw.decode('utf-8'), args.html_url)
            result = default_registry().invoke('html', 'extract', {'snapshot': snapshot})
        else:
            with args.request.open('rb') as source:
                raw = source.read(MAX_BYTES * 6 + 1)
            if len(raw) > MAX_BYTES * 6:
                raise ValueError('request JSON too large')
            request = json.loads(raw)
            if not isinstance(request, dict) or set(request) != {'provider', 'operation', 'arguments'}:
                raise ValueError('expected provider, operation, arguments')
            result = default_registry().invoke(**request, allow_network=args.allow_network)
        print(json.dumps({'ok': True, 'result': result}, ensure_ascii=False))
        return 0
    except (ValueError, TypeError, OSError, LookupError, RuntimeError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
