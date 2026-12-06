"""Stdlib OpenAI-compatible mock that *will* call MCP-shaped tools.

LibreChat (and Open WebUI) talk to a model over ``GET /v1/models`` and
``POST /v1/chat/completions``. This server does not call a real LLM. When the
request includes tools whose name contains ``find_municipalities`` and the user
asked about Exampleville / municipalities, it returns an OpenAI ``tool_calls``
payload so the chat UI can execute the MCP tool. A follow-up request that
already has ``role: tool`` gets a final assistant message containing the
mock result.

If the request has **no** tools, it replies in plain text saying so — that is
how the Playwright job distinguishes MCP_PICKER_OFF from MCP_NOT_CALLED.

Metadata and character counts (not request bodies) are appended to ``OPENAI_MOCK_LOG`` (JSONL) when set. Each
row includes ``completion_id`` (``chatcmpl-*``) and ``call_ids`` /
``inbound_call_ids`` so ``trace_probe`` can join them to a lab ``chat_id``.

Run: ``HOST=0.0.0.0 PORT=8090 python demos/openai_toolcall_mock.py``

The stub-pages ``cpu-llm`` service runs this same file (``PORT=8080``, ``OPENAI_MOCK_MODEL=lab-cpu-lite``);
``GET /health`` is its compose healthcheck.
"""

from __future__ import annotations

import json, os, sys, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer; from typing import Any; from urllib.parse import urlparse

try:
    from mcp_toolcall_lab.mock.common import (
        CHAT_ID_HEADER_KEYS,
        MESSAGE_ID_HEADER_KEYS,
        append_jsonl,
        close_http11_sse,
        id_from_headers,
        new_call_id,
    )
except ImportError:  # Docker smoke copies mock/common.py next to this file
    from common import (  # type: ignore[no-redef]
        CHAT_ID_HEADER_KEYS,
        MESSAGE_ID_HEADER_KEYS,
        append_jsonl,
        close_http11_sse,
        id_from_headers,
        new_call_id,
    )

MODEL_ID = os.environ.get("OPENAI_MOCK_MODEL", "lab-model")
LOG_PATH = os.environ.get("OPENAI_MOCK_LOG", "")


def _log(event: dict[str, Any], headers: Any = None) -> None:
    if not LOG_PATH:
        return
    row = dict(event)
    chat_id = id_from_headers(headers, CHAT_ID_HEADER_KEYS)
    if chat_id:
        row["chat_id"] = chat_id
    message_id = id_from_headers(headers, MESSAGE_ID_HEADER_KEYS)
    if message_id:
        row["message_id"] = message_id
    append_jsonl(LOG_PATH, row)



def _content_length(content: Any) -> int:
    """Count text only; reject unknown shapes rather than estimate."""
    if content is None:
        return 0
    if isinstance(content, str):
        return len(content)
    if isinstance(content, list):
        total = 0
        for part in content:
            if not isinstance(part, dict) or part.get("type") not in ("text", "input_text", "output_text"):
                raise ValueError("unsupported content part")
            if not isinstance(part.get("text"), str):
                raise ValueError("invalid content text")
            total += len(part["text"])
        return total
    raise ValueError("unsupported content")


def message_content_metrics(messages: Any) -> dict[str, Any]:
    """Compute non-reversible length telemetry, never returning content."""
    if not isinstance(messages, list):
        return {"content_measurement": "invalid_messages"}
    roles = {"system", "developer", "user", "assistant", "tool"}
    totals = {role: 0 for role in sorted(roles)}
    argument_chars = 0
    try:
        for message in messages:
            if not isinstance(message, dict) or message.get("role") not in roles:
                raise ValueError("invalid message role")
            totals[message["role"]] += _content_length(message.get("content"))
            if "tool_calls" in message:
                calls = message["tool_calls"]
                if message["role"] != "assistant" or not isinstance(calls, list):
                    raise ValueError("invalid tool calls")
                for call in calls:
                    if not isinstance(call, dict) or call.get("type") != "function":
                        raise ValueError("invalid tool call")
                    function = call.get("function")
                    if (not isinstance(call.get("id"), str)
                            or not isinstance(function, dict)
                            or not isinstance(function.get("name"), str)
                            or not isinstance(function.get("arguments"), str)):
                        raise ValueError("invalid tool function")
                    # Arguments are opaque strings, not parsed or trusted instructions.
                    argument_chars += len(function["arguments"])
        # Count Unicode code points, including keys, IDs, names and extra fields.
        # This serialization is transient: only its length is returned/logged.
        message_json_chars = len(json.dumps(
            messages, ensure_ascii=False, sort_keys=True, separators=(",", ":"),
            allow_nan=False,
        ))
    except (ValueError, TypeError):
        return {"content_measurement": "invalid_messages"}
    return {
        "content_measurement": "observed_request",
        "message_measurement": "observed_request",
        "message_json_format": "unicode_sorted_compact_v1",
        "message_json_chars": message_json_chars,
        "tool_call_argument_chars": argument_chars,
        "content_chars": sum(totals.values()),
        "role_content_chars": totals,
        "tool_content_chars": totals["tool"],
    }


def _models_payload() -> dict[str, Any]:
    return {
        "object": "list",
        "data": [
            {
                "id": MODEL_ID,
                "object": "model",
                "created": 0,
                "owned_by": "mcp-toolcall-lab",
            }
        ],
    }


def _last_user_text(messages: list[dict[str, Any]]) -> str:
    for message in reversed(messages):
        if message.get("role") != "user":
            continue
        content = message.get("content", "")
        if isinstance(content, list):
            return "".join(
                part.get("text", "") for part in content if isinstance(part, dict)
            )
        return str(content)
    return ""


def _tool_names(body: dict[str, Any]) -> list[str]:
    names: list[str] = []
    for tool in body.get("tools") or []:
        if not isinstance(tool, dict):
            continue
        function = tool.get("function") or tool
        name = function.get("name") if isinstance(function, dict) else None
        if name:
            names.append(str(name))
    return names


def _municipality_tool(tool_names: list[str]) -> str | None:
    for name in tool_names:
        if "find_municipalities" in name:
            return name
    return None


def _has_tool_result(messages: list[dict[str, Any]]) -> bool:
    return any(message.get("role") == "tool" for message in messages)


def _user_wants_municipality(text: str) -> bool:
    lowered = text.lower()
    return "exampleville" in lowered or "municipalit" in lowered or "市区町村" in lowered


def tool_call_ids_from_message(message: dict[str, Any]) -> list[str]:
    ids: list[str] = []
    for tool in message.get("tool_calls") or []:
        if isinstance(tool, dict) and tool.get("id"):
            ids.append(str(tool["id"]))
    return ids


def inbound_call_ids_from_messages(messages: list[dict[str, Any]]) -> list[str]:
    ids: list[str] = []
    seen: set[str] = set()
    for message in messages:
        if not isinstance(message, dict):
            continue
        candidates = list(tool_call_ids_from_message(message))
        if message.get("role") == "tool" and message.get("tool_call_id"):
            candidates.append(str(message["tool_call_id"]))
        for item in candidates:
            if item in seen:
                continue
            seen.add(item)
            ids.append(item)
    return ids


def wire_message_projection(message: dict[str, Any]) -> dict[str, Any]:
    """OpenAI chat message, IDs only — lossless enough to replay the tool loop."""
    row: dict[str, Any] = {"role": message.get("role")}
    if message.get("tool_call_id"):
        row["tool_call_id"] = str(message["tool_call_id"])
    calls = []
    for tool in message.get("tool_calls") or []:
        if not isinstance(tool, dict):
            continue
        item: dict[str, Any] = {}
        if tool.get("id"):
            item["id"] = str(tool["id"])
        if tool.get("type"):
            item["type"] = tool["type"]
        function = tool.get("function") or {}
        if isinstance(function, dict) and function.get("name"):
            item["name"] = function["name"]
        if item:
            calls.append(item)
    if calls:
        row["tool_calls"] = calls
    return row


def wire_messages_projection(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        wire_message_projection(message)
        for message in messages
        if isinstance(message, dict)
    ]


def _tool_call_message(tool_name: str, query: str = "Exampleville") -> dict[str, Any]:
    call_id = new_call_id()
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {
                    "name": tool_name,
                    "arguments": json.dumps({"query": query}, ensure_ascii=False),
                },
            }
        ],
    }


def _final_message() -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": (
            "Exampleville (code 90001) is in Example Region. "
            "This came from the mcp-toolcall-lab mock tool find_municipalities."
        ),
    }


def _no_tools_message() -> dict[str, Any]:
    return {
        "role": "assistant",
        "content": (
            "No MCP tools were attached to this turn "
            "(chat MCP picker / tool_ids not applied)."
        ),
    }


def decide_assistant_message(body: dict[str, Any]) -> dict[str, Any]:
    messages = list(body.get("messages") or [])
    names = _tool_names(body)
    user_text = _last_user_text(messages)
    last_user = max((i for i, m in enumerate(messages) if m.get("role") == "user"), default=-1)
    if _has_tool_result(messages[last_user + 1:]):  # the tool loop answered the latest user turn
        return _final_message()
    tool = _municipality_tool(names)
    if tool and _user_wants_municipality(user_text):
        return _tool_call_message(tool)
    if not names:
        return _no_tools_message()
    return {
        "role": "assistant",
        "content": (
            "Tools were advertised but this prompt does not map to a lab mock tool. "
            f"Ask for Exampleville municipalities. tools={names}"
        ),
    }


def _completion(message: dict[str, Any], completion_id: str | None = None) -> dict[str, Any]:
    finish = "tool_calls" if message.get("tool_calls") else "stop"
    return {
        "id": completion_id or f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": MODEL_ID,
        "choices": [
            {"index": 0, "message": message, "finish_reason": finish}
        ],
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
    }


def _stream_chunks(message: dict[str, Any], chunk_id: str | None = None) -> list[str]:
    chunk_id = chunk_id or f"chatcmpl-{uuid.uuid4().hex}"
    created = int(time.time())

    def chunk(delta: dict[str, Any], finish_reason: str | None) -> str:
        payload = {
            "id": chunk_id,
            "object": "chat.completion.chunk",
            "created": created,
            "model": MODEL_ID,
            "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
        }
        return f"data: {json.dumps(payload)}\n\n"

    out: list[str] = []
    if message.get("tool_calls"):
        tool = message["tool_calls"][0]
        out.append(
            chunk(
                {
                    "role": "assistant",
                    "tool_calls": [
                        {
                            "index": 0,
                            "id": tool["id"],
                            "type": "function",
                            "function": {"name": tool["function"]["name"], "arguments": ""},
                        }
                    ],
                },
                None,
            )
        )
        out.append(
            chunk(
                {
                    "tool_calls": [
                        {"index": 0, "function": {"arguments": tool["function"]["arguments"]}}
                    ]
                },
                None,
            )
        )
        out.append(chunk({}, "tool_calls"))
    else:
        out.append(chunk({"role": "assistant", "content": message.get("content") or ""}, None))
        out.append(chunk({}, "stop"))
    out.append("data: [DONE]\n\n")
    return out


class Handler(BaseHTTPRequestHandler):
    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

    def _send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/")
        if path in {"", "/health"}:
            self._send_json({"ok": True, "model": MODEL_ID})
            return
        if path.endswith("/models"):
            self._send_json(_models_payload())
            return
        self._send_json({"error": "not found"}, status=404)

    def do_POST(self) -> None:  # noqa: N802
        path = urlparse(self.path).path.rstrip("/")
        if not path.endswith("/chat/completions"):
            self._send_json({"error": "not found"}, status=404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except json.JSONDecodeError:
            self._send_json({"error": "invalid JSON body"}, status=400)
            return

        if not isinstance(body, dict):
            self._send_json({"error": "invalid request object"}, status=400)
            return
        received_messages = body.get("messages")
        metrics = message_content_metrics(received_messages)
        if metrics.get("content_measurement") != "observed_request":
            self._send_json({"error": "invalid messages"}, status=400)
            return
        names = _tool_names(body)
        messages = received_messages
        message = decide_assistant_message(body)
        completion_id = f"chatcmpl-{uuid.uuid4().hex}"
        _log(
            {
                "kind": "chat.completions",
                "stream": bool(body.get("stream")),
                "tool_names": names,
                "has_tool_result": _has_tool_result(messages),
                "completion_id": completion_id,
                "call_ids": tool_call_ids_from_message(message),
                "inbound_call_ids": inbound_call_ids_from_messages(messages),
                "wire_messages": wire_messages_projection(messages),
                **metrics,
                "wire_assistant": wire_message_projection(message),
            },
            headers=self.headers,
        )
        if body.get("stream"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            close_http11_sse(self)
            self._cors()
            self.end_headers()
            for piece in _stream_chunks(message, chunk_id=completion_id):
                self.wfile.write(piece.encode("utf-8"))
                self.wfile.flush()
            return
        self._send_json(_completion(message, completion_id=completion_id))

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        sys.stderr.write("openai_toolcall_mock: " + (format % args) + "\n")


def serve(host: str = "127.0.0.1", port: int = 8090) -> None:
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"openai_toolcall_mock listening on http://{host}:{port}/v1", file=sys.stderr)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    serve(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "8090")),
    )
