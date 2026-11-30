"""Typed Jev-assisted tool-family routing, kept separate from backend transport."""
from __future__ import annotations

import json, os, time
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass; from datetime import datetime, UTC; from typing import Any

from mcp_toolcall_lab.jev_backend import Backend
from mcp_toolcall_lab.jev_shim import brier_score
from mcp_toolcall_lab.jev_typesafe import choice_question, noul_question
from mcp_toolcall_lab.mock.common import append_jsonl

EVENT_ROUTE_DECISION = "jev/route_decision"
TOOL_FAMILIES = ("ironmate", "wikipedia", "pokeapi", "mock", "none")

# A host can add hypotheses for other registered families, for example test results.
NLI_HYPOTHESES = {
    "wikipedia": "これは百科事典（Wikipedia）で人物・場所・物事を調べる質問だ。",
    "pokeapi": "これはポケモンについての質問だ。",
    "ironmate": "これは GitHub のリポジトリやその中のファイルについての質問だ。",
    "oembed": "これは動画や音楽の URL について、題名や作者を知りたい質問だ。",
    "uniprot": "これはタンパク質や遺伝子についての質問だ。",
    "none": "これは挨拶や文章の言い換えなど、何も調べずに答えられる依頼だ。",
}
NLI_KEYLESS_FAMILIES = {"oembed": ("fetch_oembed",), "uniprot": ("search_uniprot",)}


def nli_hypotheses(
    families: Mapping[str, Iterable[str]], tools: Iterable[str],
    hypotheses: Mapping[str, str] = NLI_HYPOTHESES,
) -> dict[str, str]:
    """Build the hypotheses for this host's available tool families."""
    names = set(tools)
    active = {family: text for family, text in hypotheses.items()
              if family != "none" and names.intersection(families.get(family, ()))}
    if active:
        active["none"] = hypotheses.get("none", NLI_HYPOTHESES["none"])
    return active


def apply_nli(
    route: dict, scores: Mapping[str, float], families: Mapping[str, Iterable[str]],
    tools: list[str], hypotheses: Mapping[str, str] = NLI_HYPOTHESES,
) -> dict:
    """Adopt a single confident family only when keyword routing offered no tools."""
    if route["offered"] or not isinstance(scores, Mapping) or not scores:
        return route
    if set(scores) != set(nli_hypotheses(families, tools, hypotheses)):
        return route
    if any(type(score) not in (int, float) or not 0 <= score <= 1 for score in scores.values()):
        return route
    family = max(scores, key=scores.__getitem__)
    confidence = scores[family]
    if family == "none" or confidence < 0.5 or sum(score == confidence for score in scores.values()) != 1:
        return route
    offered = [name for name in tools if name in families[family]]
    return {**route, "tool_family": family, "needs_tool": True, "confidence": confidence,
            "prob_source": "nli", "fallback_reason": None, "offered": offered}


@dataclass(frozen=True)
class RouteDecision:
    needs_tool: bool
    tool_family: str
    confidence: float
    prob_source: str
    decision_ms: float
    fallback_reason: str | None = None


def _confidence(answer: dict[str, Any]) -> float:
    if answer["type"] == "noul":
        return max(float(answer["noul"]), 1.0 - float(answer["noul"]))
    return float(answer["confidence"])


def decide_route(
    backend: Backend,
    state: Any,
    *,
    threshold: float = 0.75,
    meta: dict[str, Any] | None = None,
    debug: dict[str, Any] | None = None,
) -> RouteDecision:
    """Return a typed pre-route; low confidence falls back to the existing LLM."""
    started = time.monotonic()
    needs = backend.answer(
        "needs_tool",
        noul_question(instructions="Does this request require an external tool?"),
        state,
    )
    needs_tool = float(needs["noul"]) >= 0.5
    confidence = _confidence(needs)
    family = "none"
    fallback_reason = None

    if needs_tool:
        family_answer = backend.answer(
            "tool_family",
            choice_question(
                {name: None for name in TOOL_FAMILIES},
                instructions="Choose the single best tool family for this request.",
            ),
            state,
        )
        family = str(family_answer["choice"])
        confidence = min(confidence, _confidence(family_answer))
        if family == "none":
            fallback_reason = "needs_tool_but_no_family"

    if confidence < threshold and fallback_reason is None:
        fallback_reason = "low_confidence"
    if family not in TOOL_FAMILIES:
        family = "none"
        fallback_reason = "unknown_family"

    decision = RouteDecision(
        needs_tool=needs_tool,
        tool_family=family,
        confidence=confidence,
        prob_source=backend.prob_source,
        decision_ms=(time.monotonic() - started) * 1000,
        fallback_reason=fallback_reason,
    )
    record_route_decision(decision, meta=meta, debug=debug)
    return decision


def record_route_decision(
    decision: RouteDecision,
    *,
    meta: dict[str, Any] | None = None,
    debug: dict[str, Any] | None = None,
) -> None:
    path = os.environ.get("MCP_TOOLCALL_LOG")
    if not path:
        return
    row: dict[str, Any] = {"at": datetime.now(UTC).isoformat(), "event": EVENT_ROUTE_DECISION, **asdict(decision)}
    if meta:
        row["meta"] = meta
    if debug:
        row["debug"] = debug
        if debug.get("chat_id"):
            row["chat_id"] = debug["chat_id"]
    append_jsonl(path, row)


def confusion_matrix(rows: list[dict[str, Any]]) -> dict[str, int]:
    """Four-way matrix requested by #39 for routed vs fallback correctness."""
    out = {"routed-correct": 0, "routed-wrong": 0, "fallback-correct": 0, "fallback-wrong": 0}
    for row in rows:
        fallback = bool(row.get("fallback_reason"))
        correct = row.get("tool_family") == row.get("expected_tool_family")
        out[("fallback-" if fallback else "routed-") + ("correct" if correct else "wrong")] += 1
    return out


def calibration(rows: list[dict[str, Any]]) -> dict[str, dict[str, float | int | None]]:
    """Brier summaries partitioned by prob_source; incomparable sources never mix."""
    grouped: dict[str, list[tuple[float, bool]]] = {}
    for row in rows:
        source = str(row["prob_source"])
        grouped.setdefault(source, []).append(
            (float(row["confidence"]), row.get("tool_family") == row.get("expected_tool_family"))
        )
    return {source: {"n": len(values), "brier_score": brier_score(values)} for source, values in grouped.items()}


def latency_summary(rows: list[dict[str, Any]]) -> dict[str, float]:
    """Keep decision, fallback-LLM, and tool latency as separate measurements."""
    keys = ("decision_ms", "llm_ms", "tool_ms")
    return {key: sum(float(row.get(key, 0.0)) for row in rows) for key in keys}
