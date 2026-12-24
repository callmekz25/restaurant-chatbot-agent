"""OpenAI-compatible LLM client service with function/tool calling support."""
from __future__ import annotations

import copy
import json
import logging
import urllib.error
import urllib.request
from typing import Any

from app.core.config import Settings

logger = logging.getLogger("uvicorn.error")


def _error_result(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error_code": code, "error": message, "content": "", "tool_calls": [], "usage": {}}


def call_chat_completions(
    messages: list[dict[str, Any]],
    settings: Settings,
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.2,
    max_tokens: int = 4096,
) -> dict[str, Any]:
    if not settings.has_api_key:
        return _error_result("MISSING_API_KEY", "Chưa cấu hình LLM_API_KEY trong file restaurant-api/.env")

    url = f"{settings.llm_base_url}/chat/completions"
    payload: dict[str, Any] = {
        "model": settings.llm_model,
        "messages": copy.deepcopy(messages),
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    def _err(code: str, message: str, raw_response: Any = None) -> dict[str, Any]:
        res = _error_result(code, message)
        res["request_payload"] = payload
        res["raw_response"] = raw_response
        return res

    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {settings.llm_api_key}",
            "User-Agent": "chef-bot-api/0.3",
        },
    )

    try:
        with urllib.request.urlopen(req, timeout=settings.llm_timeout_sec) as resp:
            status = getattr(resp, "status", 200)
            content_type = resp.headers.get("Content-Type", "")
            raw = resp.read().decode("utf-8", errors="replace")
        logger.info(
            "[LLM RAW] status=%s content_type=%s len=%d\n%s",
            status,
            content_type,
            len(raw),
            raw[:3000],
        )
        cleaned = raw.strip()
        if cleaned.endswith("data: [DONE]"):
            cleaned = cleaned[: -len("data: [DONE]")].strip()
        body = json.loads(cleaned)
        message = body["choices"][0]["message"]
        return {
            "ok": True,
            "content": message.get("content") or "",
            "tool_calls": message.get("tool_calls") or [],
            "raw_message": message,
            "finish_reason": body["choices"][0].get("finish_reason", "stop"),
            "usage": body.get("usage", {}),
            "model": body.get("model", settings.llm_model),
            "request_payload": payload,
            "raw_response": body,
        }
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:500]
        logger.warning("[LLM HTTP ERROR] status=%s body=%s", exc.code, detail)
        return _err(f"HTTP_{exc.code}", f"LLM HTTP {exc.code}: {detail}", raw_response=detail)
    except Exception as exc:
        return _err("LLM_REQUEST_ERROR", f"{type(exc).__name__}: {exc}")
