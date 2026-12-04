"""Strict llama.cpp payload tokenization shared by compression experiments."""
from __future__ import annotations

from collections.abc import Callable


def token_ids(text: str, post: Callable[[dict], dict]) -> list[int]:
    """Count ordinary payload text, excluding special tokens and token pieces.

    The caller supplies the transport and retains responsibility for evidence,
    caching and timeouts. Invalid responses raise instead of becoming estimates.
    """
    payload = post({"content": text, "add_special": False,
                    "parse_special": False, "with_pieces": False})
    tokens = payload.get("tokens") if isinstance(payload, dict) else None
    if not isinstance(tokens, list) or any(type(t) is not int or t < 0 for t in tokens):
        raise ValueError("tokenizer must return a list of nonnegative integer token IDs")
    if not text and tokens:
        raise ValueError("empty text must cost zero without special tokens")
    return tokens
