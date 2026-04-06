from __future__ import annotations

import logging

logger = logging.getLogger(__name__)

_encoder = None


def _get_encoder(model: str = "gpt-4o"):
    global _encoder
    if _encoder is not None:
        return _encoder
    try:
        import tiktoken

        _encoder = tiktoken.encoding_for_model(model)
        return _encoder
    except (ImportError, KeyError):
        return None


def count_tokens(text: str, model: str = "gpt-4o") -> int:
    """Count tokens using tiktoken when available, otherwise estimate from char count."""
    enc = _get_encoder(model)
    if enc is not None:
        return len(enc.encode(text))
    return len(text) // 4
