# Jev-assisted GitHub routing

This began as the first execution slice connecting the typed Jev router to the thin MCP client (`McpClient`; the family was called `ironmate` until Ironmate kept only Office documents). The optional direct-family extension keeps that original behavior as the default while allowing confident Wikipedia/mock routes to bypass the selector LLM when the caller supplies an execution boundary.

The optimization is intentionally narrow:

- high-confidence `github` -> call the MCP client directly and skip the heavier LLM selector;
- high-confidence `needs_tool=false` -> skip both LLM selection and tool execution;
- low-confidence or contradictory decisions -> preserve the caller-supplied existing LLM fallback;
- `wikipedia` and `mock` use the existing flow by default, but callers may now opt them into direct execution with injected `direct_calls`;

The executor does not know repository business logic. The caller supplies the MCP tool name and arguments, and `McpClient` performs the normal MCP call.

## Offline comparison

`benchmark_row()` and `benchmark_summary()` expose the #39 measurements without external credentials: LLM calls avoided, wrong routes, policy/uncertainty fallbacks, confident-but-not-yet-wired out-of-scope families, split decision/LLM/tool latency, and tool success/attempt counts.

The benchmark treats fewer LLM calls as useful only alongside the independent wrong-route count. A later live/authorized benchmark can feed the same row shape without changing deterministic default CI.

The Jev wire contract remains defined by #36 and #37; this module consumes `RouteDecision` from the existing router and does not redefine Jev payloads.


## Trace correlation

The Jev decision row and MCP caller row receive the caller's same `meta`/`debug` objects. Cross-layer correlation is therefore explicit rather than invented by this adapter: pass a shared identifier such as `debug["chat_id"]` (and/or a trace id in `meta`) when the two rows need to be joined. The Ironmate caller trace uses `source="jev-router"` unless the caller explicitly supplies another source.


## Execution failure behavior

A high-confidence `github` route is an optimization, not a new hard failure boundary. If the direct MCP call raises (for example, transport/server failure), the caller-supplied existing LLM flow is used instead. The benchmark records this separately as `execution_fallbacks`; it is not mixed with router-confidence `policy_fallbacks` or confident-but-unwired `out_of_scope_family`.

For a high-confidence `needs_tool=false` decision, `result=None` means only that this routing layer has no tool result. It is not a user-facing empty answer; the caller remains responsible for its normal no-tool conversational response path.
