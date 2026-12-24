"""Gemini embedding service using the official `google-genai` SDK."""
from __future__ import annotations

import logging
import math

from google import genai
from google.genai import types

from app.core.config import Settings

logger = logging.getLogger("uvicorn.error")

_client_cache: dict[str, genai.Client] = {}


def _get_client(api_key: str) -> genai.Client:
    client = _client_cache.get(api_key)
    if client is None:
        client = genai.Client(api_key=api_key)
        _client_cache[api_key] = client
    return client


def embed_text(
    text: str,
    settings: Settings,
    *,
    task_type: str = "RETRIEVAL_DOCUMENT",
) -> list[float] | None:
    """Call Gemini `embed_content` via SDK and return the float embedding vector, or None on error."""
    if not settings.has_gemini_api_key:
        return None
    model = settings.gemini_embedding_model.removeprefix("models/")
    try:
        client = _get_client(settings.gemini_api_key)
        result = client.models.embed_content(
            model=model,
            contents=text,
            config=types.EmbedContentConfig(task_type=task_type),
        )
        if not result.embeddings or not result.embeddings[0].values:
            return None
        return [float(v) for v in result.embeddings[0].values]
    except Exception as exc:
        logger.warning("[GEMINI EMBED ERROR] %s: %s", type(exc).__name__, exc)
        return None


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if len(a) != len(b) or not a:
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return 0.0 if na == 0.0 or nb == 0.0 else dot / (na * nb)
