"""OpenAI-compatible LLM client service using the official OpenAI Python SDK."""
from __future__ import annotations

import copy
import logging
from typing import Any

from openai import APIStatusError, OpenAI

from app.core.config import Settings

logger = logging.getLogger("uvicorn.error")


def _error_result(code: str, message: str) -> dict[str, Any]:
    return {"ok": False, "error_code": code, "error": message, "content": "", "tool_calls": [], "usage": {}}


def call_chat_completions(
    messages: list[dict[str, Any]],
    settings: Settings,
    tools: list[dict[str, Any]] | None = None,
    response_format: dict[str, Any] | None = None,
    temperature: float = 0.2,
    max_tokens: int = 4096,
    reasoning_effort: str | None = None,
) -> dict[str, Any]:
    if not settings.has_api_key:
        return _error_result("MISSING_API_KEY", "Chưa cấu hình LLM_API_KEY trong file restaurant-api/.env")

    client = OpenAI(
        api_key=settings.llm_api_key,
        base_url=settings.llm_base_url,
        timeout=settings.llm_timeout_sec,
    )
    payload: dict[str, Any] = {
        "model": settings.llm_model,
        "messages": copy.deepcopy(messages),
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if response_format:
        payload["response_format"] = response_format
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    def _err(code: str, message: str, raw_response: Any = None) -> dict[str, Any]:
        res = _error_result(code, message)
        res["request_payload"] = payload
        res["raw_response"] = raw_response
        return res

    try:
        response = client.chat.completions.create(**payload)
        body = response.model_dump()
        choice = body["choices"][0]
        message = choice["message"]
        logger.info(
            "[LLM RAW] model=%s finish_reason=%s len=%d",
            body.get("model", settings.llm_model),
            choice.get("finish_reason"),
            len(message.get("content") or ""),
        )
        return {
            "ok": True,
            "content": message.get("content") or "",
            "tool_calls": message.get("tool_calls") or [],
            "raw_message": message,
            "finish_reason": choice.get("finish_reason") or "stop",
            "usage": body.get("usage") or {},
            "model": body.get("model", settings.llm_model),
            "request_payload": payload,
            "raw_response": body,
        }
    except APIStatusError as exc:
        detail = str(exc.message)[:500]
        logger.warning("[LLM HTTP ERROR] status=%s body=%s", exc.status_code, detail)
        return _err(f"HTTP_{exc.status_code}", f"LLM HTTP {exc.status_code}: {detail}", raw_response=detail)
    except Exception as exc:
        return _err("LLM_REQUEST_ERROR", f"{type(exc).__name__}: {exc}")
