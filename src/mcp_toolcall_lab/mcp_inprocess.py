"""MCP without HTTP: the server and its client in one process, for a host that has no socket.

A page that runs Python (Pyodide) cannot listen on a port, but it can still speak MCP's messages. ``Session`` answers
initialize, ping, tools/list and tools/call as this repository's Streamable HTTP ``/mcp`` does (``rpc``: one JSON-RPC 2.0
message in, its response out) and is its own client (``request``: the handshake once, then numbered requests). A tool runs
only when it is listed and its arguments pass its ``inputSchema`` (``check_arguments``): an unknown tool or bad arguments are
errors (-32602); a tool that ran and failed is a result with ``isError``. Every message and decision joins ``trace``.

The host owns the tools (name → ``{name, description, inputSchema}``, and ``run(name, arguments)`` → the text to read and,
or None, the record as ``structuredContent``) and the transport. ``browser_tools(get)`` gives this repository's readers that
a browser can use, with ``get(url) -> text``.

Around a model: ``ask`` (a new question: ⚖️ a judgment backend picks a tool family → the tools to offer), ``openai_tools``
(the offered tools as OpenAI ``tools``) and ``call`` (one tool call of the model: offered, within the question's budget,
JSON arguments, then the server's own check). Without a model: ``loose_arguments`` and ``from_words``.

Stdlib only at import, and no network: nothing here touches fastmcp, pydantic or a socket. The replies a person reads are
Japanese, as the chat this was written for (the portfolio's 💬) is.
"""
from __future__ import annotations

import dataclasses
import difflib
import json
import re
from pathlib import Path
from typing import Any, Callable, Mapping
from urllib.parse import quote, urlencode

PROTOCOL = '2025-06-18'
_KINDS = {'string': str, 'integer': int, 'number': (int, float), 'boolean': bool, 'object': dict, 'array': list, 'null': type(None)}
_JAPANESE = r'[぀-ヿ一-鿿]'


def check_arguments(schema: dict, value: Any, path: str = 'arguments') -> list[str]:
    """What is wrong with ``value`` under the JSON Schema subset the tools here use: type, required, properties,
    additionalProperties, enum, pattern, items. An empty list: it passes."""
    want = schema.get('type')
    if want in _KINDS and (not isinstance(value, _KINDS[want]) or (want in ('integer', 'number') and isinstance(value, bool))):
        return [f'{path}: {want} ではない（{type(value).__name__}）']
    problems = []
    if 'enum' in schema and value not in schema['enum']:
        problems.append(f'{path}: {schema["enum"]} のどれでもない')
    if 'pattern' in schema and isinstance(value, str) and not re.search(schema['pattern'], value):
        problems.append(f'{path}: {schema.get("description") or schema["pattern"]} の形ではない')
    if isinstance(value, dict):
        props = schema.get('properties', {})
        problems += [f'{path}.{key}: 必須' for key in schema.get('required', []) if key not in value]
        if schema.get('additionalProperties') is False:
            problems += [f'{path}.{key}: 広告にない引数' for key in value if key not in props]
        for key, item in value.items():
            if key in props:
                problems += check_arguments(props[key], item, f'{path}.{key}')
    if isinstance(value, list) and isinstance(schema.get('items'), dict):
        for i, item in enumerate(value):
            problems += check_arguments(schema['items'], item, f'{path}[{i}]')
    return problems


def call_text(response: dict) -> tuple[bool, str]:
    """✅ / ❌ and the text of a tools/call response (an error's message with its problems or did-you-mean)."""
    if 'error' in response:
        error, data = response['error'], response['error'].get('data', {})
        more = data.get('problems') or ([f'もしかして {data["did_you_mean"]}'] if data.get('did_you_mean') else [])
        return False, ' · '.join([f'{error["message"]} ({error["code"]})', *more])
    return not response['result']['isError'], response['result']['content'][0]['text']


def loose_arguments(schema: dict, raw: str) -> dict:
    """🗣️ A tool's arguments as a person types them: JSON, or words — ``key=値`` (``:`` ``＝`` ``：`` too), a value of an enum,
    and the rest for the required properties in order (the last takes the words left; an array, if nothing is required).
    Quotes are optional (「」 too); numbers and true / false follow the schema, and Japanese words set an unset ``lang`` to ja."""
    raw = raw.strip()
    if raw.startswith('{'):
        return json.loads(raw)
    props, args, rest = schema.get('properties', {}), {}, []
    unquote = lambda word: re.sub(r'^([「“\x22\x27])(.*)[」”\x22\x27]$', r'\2', word, flags=re.S)
    for word in re.findall(r'(?:[A-Za-z_]\w*[=:＝：])?(?:「[^」]*」|“[^”]*”|\x22[^\x22]*\x22|\x27[^\x27]*\x27|\S+)', raw):
        key = re.match(r'([A-Za-z_]\w*)[=:＝：](.*)', word, re.S)
        if key and key[1] in props:
            args[key[1]] = unquote(key[2])
        elif enum := next((k for k, p in props.items() if unquote(word) in p.get('enum', ()) and k not in args), None):
            args[enum] = unquote(word)
        else:
            rest.append(unquote(word))
    slots = [k for k in schema.get('required', []) if k not in args] or [k for k, p in props.items() if p.get('type') == 'array' and k not in args][:1]
    for i, key in enumerate(slots):
        if rest[i:]:
            args[key] = rest[i:] if props[key].get('type') == 'array' else ' '.join(rest[i:]) if i == len(slots) - 1 else rest[i]
    for key, value in args.items():
        want = props.get(key, {}).get('type')
        if isinstance(value, str) and want == 'array':
            args[key] = [v for v in re.split(r'[,、\s]+', value) if v]
        elif isinstance(value, str) and want in ('integer', 'number') and re.fullmatch(r'-?\d+(\.\d+)?', value):
            args[key] = int(value) if want == 'integer' and value.lstrip('-').isdigit() else float(value)
        elif isinstance(value, str) and want == 'boolean' and value.casefold() in ('true', 'false', 'yes', 'no', 'はい', 'いいえ'):
            args[key] = value.casefold() in ('true', 'yes', 'はい')
    if 'lang' in props and 'lang' not in args and re.search(_JAPANESE, ' '.join(map(str, args.values()))):
        args['lang'] = 'ja'
    return args


class Session:
    """One host's MCP session without HTTP: the server (``rpc``), its client (``request``), what a model may call
    (``ask`` → ``openai_tools`` → ``call``) and the 🧾 ``trace`` of all of it.

    ``tools`` and ``info`` (serverInfo) are a mapping, or a function that returns one (a host whose tools arrive later);
    ``run(name, arguments)`` answers ``(text, record or None)`` and may raise. ``families`` maps a judgment backend's tool
    family to its tools (``none``: no tool), ``cues`` a tool to words that name it (for a tool no family covers), and
    ``backend`` is a ``jev_backend`` Backend (None: every tool is offered). A question gets ``calls`` tool calls, and the
    model reads ``clip`` characters of each result; the trace keeps its last ``rows``."""

    def __init__(self, tools: Mapping[str, dict] | Callable[[], Mapping[str, dict]], run: Callable[[str, dict], tuple[str, dict | None]], *,
                 info: Mapping[str, str] | Callable[[], Mapping[str, str]] | None = None, families: Mapping[str, tuple] | None = None,
                 cues: Mapping[str, tuple] | None = None, backend: Any = None, calls: int = 2, clip: int = 600, rows: int = 400,
                 nli_prompts: Mapping[str, str] | None = None) -> None:
        self._tools, self.run, self._info = tools, run, info or {'name': 'mcp-toolcall-lab', 'version': '-'}
        self.families, self.cues, self.backend = dict(families or {}), dict(cues or {}), backend
        self.calls, self.clip, self.rows = calls, clip, rows
        self.nli_prompts = dict(nli_prompts or {})
        self.trace: list[dict] = []
        self.route: dict | None = None            # ⚖️ the last question's decision (ask)
        self.trail: list[dict] = []               # 🔧 the last question's calls (call)
        self._id, self._ready = 0, False

    def tools(self) -> dict[str, dict]:
        return dict(self._tools() if callable(self._tools) else self._tools)

    def note(self, event: str, **row: Any) -> None:
        self.trace.append({'event': event, **row})
        del self.trace[:-self.rows]

    def rpc(self, message: Any) -> dict | None:
        """🔌 The server: one JSON-RPC 2.0 message (a dict or its JSON text) in, its response out (None for a notification)."""
        try:
            request = json.loads(message) if isinstance(message, str) else message
        except json.JSONDecodeError:
            request = None
        self.note('mcp/request', message=request if request is not None else str(message)[:200])
        rid = request.get('id') if isinstance(request, dict) else None

        def reply(result: Any = None, code: int = 0, text: str = '', data: Any = None) -> dict:
            error = {'code': code, 'message': text, **({'data': data} if data else {})}
            response = {'jsonrpc': '2.0', 'id': rid, **({'error': error} if code else {'result': result})}
            self.note('mcp/response', message=response)
            return response
        if not isinstance(request, dict) or request.get('jsonrpc') != '2.0' or not isinstance(request.get('method'), str):
            return reply(code=-32700 if request is None else -32600, text='Parse error' if request is None else 'Invalid Request')
        method, params = request['method'], request.get('params') or {}
        if 'id' not in request:                               # 📣 a notification (notifications/initialized): no response
            return None
        if method == 'initialize':
            return reply({'protocolVersion': PROTOCOL, 'capabilities': {'tools': {'listChanged': False}},
                          'serverInfo': dict(self._info() if callable(self._info) else self._info)})
        if method == 'ping':
            return reply({})
        tools = self.tools()
        if method == 'tools/list':
            return reply({'tools': list(tools.values())})
        if method != 'tools/call':
            return reply(code=-32601, text=f'Method not found: {method}')
        name, args = params.get('name'), params.get('arguments', {})
        if name not in tools:
            near = difflib.get_close_matches(str(name), tools, n=1)
            return reply(code=-32602, text=f'Unknown tool: {name}', data={'did_you_mean': near[0]} if near else None)
        problems = check_arguments(tools[name]['inputSchema'], args)
        if problems:
            return reply(code=-32602, text='Invalid params', data={'problems': problems})
        try:
            (text, record), failed = self.run(name, args), False
        except Exception as exc:                              # ⚠️ the tool ran and failed (404, CORS, offline): the model reads why
            (text, record), failed = (f'{type(exc).__name__}: {exc}', None), True
        return reply({'content': [{'type': 'text', 'text': text}], **({'structuredContent': record} if record is not None else {}), 'isError': failed})

    def request(self, method: str, params: dict | None = None, *, notify: bool = False) -> dict | None:
        """🔌 The client: one message to the server; the session starts with initialize → notifications/initialized."""
        if not self._ready and method != 'initialize':
            self._ready = True
            self.request('initialize', {'protocolVersion': PROTOCOL, 'capabilities': {}, 'clientInfo': {'name': 'chat', 'version': '1'}})
            self.request('notifications/initialized', notify=True)
        message = {'jsonrpc': '2.0', 'method': method, **({'params': params} if params is not None else {})}
        if not notify:
            self._id += 1
            message['id'] = self._id
        return self.rpc(message)

    def decide(self, question: str, *, nli_scores: Mapping[str, float] | None = None, trace: bool = True) -> dict:
        """⚖️ Which of the server's tools a question is offered: one family's when the backend is confident, none when it is
        confident no tool is needed, else every tool. A tool whose ``cues`` the question names joins them, and alone stands in
        for none or every tool (the backend has no family for it). The decision joins the trace; ``offered`` and ``cued`` are in it."""
        tools, text = list(self.tools()), question.casefold()
        cued = [name for name, words in self.cues.items() if name in tools and any(word in text for word in words)]
        if self.backend is None:
            row = {'needs_tool': None, 'tool_family': None, 'fallback_reason': 'no_backend', 'offered': cued or tools}
        else:
            from mcp_toolcall_lab.jev_router import decide_route
            decision = dataclasses.asdict(decide_route(self.backend, question))
            family = decision['tool_family'] if not decision['fallback_reason'] else None
            chosen = [t for t in tools if t in self.families[family]] if family in self.families and family != 'none' else None
            row = {**decision, 'offered': list(dict.fromkeys([*(chosen or []), *cued])) if chosen or cued else [] if family == 'none' else tools}
        row['cued'] = cued
        if nli_scores is not None and not row['offered']:
            from mcp_toolcall_lab.jev_router import NLI_HYPOTHESES, apply_nli
            row = apply_nli(row, nli_scores, self.families, tools, NLI_HYPOTHESES | self.nli_prompts)
        if trace:
            self.note('jev/route_decision', question=question, **row)
        return row

    def nli_hypotheses(self, question: str) -> dict[str, str]:
        """Pairs for an optional NLI model in the host, after a keyword miss."""
        from mcp_toolcall_lab.jev_router import NLI_HYPOTHESES, nli_hypotheses
        if self.decide(question, trace=False)['offered']:
            return {}
        return nli_hypotheses(self.families, self.tools(), NLI_HYPOTHESES | self.nli_prompts)

    def ask(self, question: str, *, nli_scores: Mapping[str, float] | None = None) -> dict:
        """🤖 A new question: a new 🔧 trail, and ⚖️ ``decide`` says which tools it is offered (kept as ``route``)."""
        self.trail, self.route = [], self.decide(question, nli_scores=nli_scores)
        return self.route

    def openai_tools(self) -> list[dict]:
        """🔧 The tools the question is offered, from the server's tools/list, as OpenAI-style ``tools``."""
        offered = (self.route or {}).get('offered')
        return [{'type': 'function', 'function': {'name': t['name'], 'description': t['description'], 'parameters': t['inputSchema']}}
                for t in self.request('tools/list')['result']['tools'] if offered is None or t['name'] in offered]

    def call(self, name: str, arguments: Any) -> dict:
        """🔧 One tool call of the model (``arguments``: the JSON text it wrote, or a dict) → ``{ok, call, result}``. It is sent
        as tools/call only when the tool was offered, the question has calls left and the arguments are JSON; the server then
        checks them against the tool's inputSchema. ``result`` says why not when it did not run (the model reads it either way)."""
        offered = (self.route or {}).get('offered')
        problems, args = [], arguments
        if offered is not None and name not in offered:
            near = difflib.get_close_matches(str(name), offered, n=1)
            problems.append('渡していない道具' + (f'（もしかして {near[0]}）' if near else ''))
        elif len(self.trail) >= self.calls:
            problems.append(f'道具は 1 つの質問につき {self.calls} 回まで')
        else:
            try:
                args = json.loads(arguments or '{}') if isinstance(arguments, str) else arguments
            except json.JSONDecodeError as exc:
                problems.append(f'引数が JSON ではない（{exc.msg}）')
        if problems:
            ok, result = False, '❌ ' + ' · '.join(problems)
            self.note('ask/refused', name=name, problems=problems)
        else:
            ok, result = call_text(self.request('tools/call', {'name': name, 'arguments': args}))
            result = result if ok else '❌ ' + result
        call = f'{name} ' + (json.dumps(args, ensure_ascii=False) if isinstance(args, dict) else str(arguments)[:60])
        self.trail.append({'call': call, 'ok': ok})
        return {'ok': ok, 'call': call, 'result': result if len(result) <= self.clip else result[:self.clip - 1] + '…'}

    def from_words(self, sentence: str) -> tuple[str, dict, str] | None:
        """🗣️ A tool call in words, without a model: each tool whose required arguments the sentence fills — a shaped one (its
        JSON Schema ``pattern``: a URL, Q42, OWNER/NAME) by a run of ASCII in it, at most one free string by what is left once
        the naming words (tool names, ``cues``, the backend's keywords) and the particles around them go. The tool the sentence
        names (🏷️) wins, then the ones ``decide`` offers (⚖️; it joins the trace, ``route`` stays), then more shaped arguments
        (🧩), then the server's order. → (name, arguments, why), or None when no tool fits."""
        tools, route = self.tools(), self.decide(sentence)
        parts = {t: {p for p in t.split('_') if p not in ('fetch', 'search')} for t in tools}
        naming = ({p for ps in parts.values() for p in ps} | {cue for cues in self.cues.values() for cue in cues if '://' not in cue}
                  | {cue for cues in getattr(self.backend, 'weights', {}).values() for cue in cues})
        runs = [w.rstrip('.,;:!?)]') for w in re.findall(r'[!-~]+', sentence)]
        named = set(route['cued']) | {t for t, ps in parts.items() if ps & {w.casefold() for w in runs}}
        best = None
        for order, (name, tool) in enumerate(tools.items()):
            props, required, args = tool['inputSchema'].get('properties', {}), tool['inputSchema'].get('required', []), {}
            free = [k for k in required if 'pattern' not in props[k]]
            for key in required:
                if 'pattern' in props[key]:
                    args[key] = next((w for w in runs if w.casefold() not in naming and re.search(props[key]['pattern'], w)), None)
            if not required or None in args.values() or len(free) > 1 or any(props[k].get('type') != 'string' for k in free):
                continue
            if free:
                left = sentence
                for value in args.values():
                    left = left.replace(value, ' ')
                for word in sorted(naming, key=len, reverse=True):
                    edge = rf'(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])' if word.isascii() else re.escape(word)
                    left = re.sub(rf'[のをでにと]?\s*{edge}(?:って|[てでのをはがにと])?', ' ', left, flags=re.I)
                left = re.sub(r'(?:\s|[、。,.？?！!]|について|って何|ってなに|とは|って|は何|はなに|は誰|を?(?:調べて|教えて|見せて|知りたい)|ください|下さい)+$', '', left)
                if not (left := re.sub(r'\s+', ' ', left).strip(' 、。,.')):
                    continue
                args[free[0]] = left
            if 'lang' in props and re.search(_JAPANESE, ' '.join(args.values())):
                args['lang'] = 'ja'
            rank = (2 if name in named else 1 if name in route['offered'] else 0, len(required) - len(free), -order)
            if best is None or rank > best[0]:
                best = (rank, name, args)
        if best is None:
            return None
        (level, shaped, _), name, args = best
        return name, args, ' · '.join(['🏷️ 名指し', '⚖️ Jev', '既定の順'][2 - level:3 - level] + (['🧩 形'] if shaped else []))

    def summary(self) -> dict:
        """🧾 The trace in numbers: requests by method, tools/call outcomes (✅ ran, ⚠️ isError, ❌ refused) and ⚖️ decisions."""
        sent = {row['message'].get('id'): row['message'].get('method') for row in self.trace
                if row['event'] == 'mcp/request' and isinstance(row['message'], dict)}
        methods, outcomes, routes = {}, {'✅': 0, '⚠️': 0, '❌': 0}, {}
        for row in self.trace:
            if row['event'] == 'mcp/request' and isinstance(row['message'], dict):
                methods[row['message'].get('method')] = methods.get(row['message'].get('method'), 0) + 1
            elif row['event'] == 'mcp/response' and sent.get(row['message'].get('id')) == 'tools/call':
                outcomes['❌' if 'error' in row['message'] else '⚠️' if row['message']['result']['isError'] else '✅'] += 1
            elif row['event'] == 'jev/route_decision':
                key = row['tool_family'] if not row.get('fallback_reason') else f'⏸ {row["fallback_reason"]}'
                routes[key] = routes.get(key, 0) + 1
            elif row['event'] == 'ask/refused':
                outcomes['❌'] += 1
        return {'methods': methods, 'outcomes': outcomes, 'routes': routes, 'rows': len(self.trace)}


def browser_tools(get: Callable[[str], str]) -> dict:
    """This repository's readers a browser can use, for a ``Session``: ``tools`` (the Wikipedia tools as the FastMCP server
    advertises them, the PokéAPI reader and the keyless API readers, ``adapters/keyless.py``), ``run``, ``families`` (which
    tools a judgment backend's family means) and ``cues``. ``get(url) -> text`` is the only transport (a page's XMLHttpRequest:
    MediaWiki is asked with ``origin=*`` for CORS). ``keyless.BROWSER_BLOCKED`` providers (Niconico, pixiv) are not listed."""
    from mcp_toolcall_lab import catalog, wikipedia_tool
    from mcp_toolcall_lab.adapters import keyless, pokeapi

    def mediawiki(title: str, lang: str) -> dict:             # 🌐 the request wikipedia_tool makes, through ``get``
        query = urlencode({'action': 'query', 'format': 'json', 'prop': 'extracts', 'explaintext': 1, 'exsectionformat': 'wiki',
                           'redirects': 1, 'titles': title, 'origin': '*'})
        try:
            return json.loads(get(f'{wikipedia_tool.WIKIPEDIA_API.format(lang=lang)}?{query}'))
        except (OSError, ValueError) as exc:
            raise wikipedia_tool.WikipediaFetchError(f'could not fetch {title!r} from {lang}.wikipedia.org: {exc}') from exc
    wikipedia_tool._fetch_extract_payload = mediawiki
    listed = json.loads((Path(__file__).resolve().parents[2] / 'deploy/wikipedia-mcp/catalog.generated.json').read_text(encoding='utf-8'))['tools']
    tools = {t['name']: {key: t[key] for key in ('name', 'description', 'inputSchema')} for t in listed}
    tools['fetch_pokemon'] = {'name': 'fetch_pokemon', 'description': 'PokéAPI の pokemon（タイプ・種族値・特性）。名前は英語の小文字（pikachu）か図鑑番号（25）',
                              'inputSchema': {'type': 'object', 'properties': {'name': {'type': 'string'}}, 'required': ['name'], 'additionalProperties': False}}
    tools.update({name: {'name': name, 'description': what, 'inputSchema': schema} for name, (_, what, schema, _) in keyless.TOOLS.items()})

    def run(name: str, args: dict) -> tuple[str, dict | None]:
        if name in keyless.TOOLS:                             # 🌐 a keyless API: its record, and the same record to read
            record = keyless.read(name, args, get)
            return keyless.markdown(name, record), record
        if name == 'fetch_pokemon':
            url = pokeapi.API.format(name=quote(args['name'].strip().lower(), safe=''))
            record = pokeapi.pokemon_source(get(url), url)
            return record.pop('markdown', '') or json.dumps(record, ensure_ascii=False), record
        result = catalog.dispatch_tool(name, args)            # 📚 Wikipedia, through the catalog's dispatch
        if name == 'fetch_wikipedia_article':                 # the heading tree, then the start of the extract
            tree = '\n'.join('  ' * (h.get('level', 1) - 1) + f'- {h["heading"]}' for h in result['headings'][:16])
            return f'### 📚 {result["canonical_title"]} ({result["lang"]})\n\n{tree}\n\n{result["extract"][:800]}', result
        if any('body' in row for row in result):              # 📑 a section: its heading and body
            return '\n\n'.join(f'{row["heading_markdown"]}\n\n{row["body"][:800]}' for row in result), {'sections': result}
        return '\n'.join(f'- {row["heading"]}' for row in result) or '0 件', {'sections': result}   # 📑 the headings to pick from
    from mcp_toolcall_lab.jev_router import NLI_KEYLESS_FAMILIES

    return {'tools': tools, 'run': run, 'cues': {name: cues for name, (*_, cues) in keyless.TOOLS.items()},
            'families': {'wikipedia': ('fetch_wikipedia_article', 'fetch_wikipedia_section', 'search_wikidata', 'fetch_wikidata_entity'),
                         'pokeapi': ('fetch_pokemon',), 'github': ('fetch_github_repo',), 'none': (), **NLI_KEYLESS_FAMILIES}}
