"""OpenAI-compatible LLM client service using the official OpenAI Python SDK."""
from __future__ import annotations

import copy
import logging
import time
from typing import Any

from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI

from app.core.config import Settings

logger = logging.getLogger("uvicorn.error")

_RETRYABLE_STATUS_CODES = frozenset({429, 500, 502, 503, 504})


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
    timeout_sec: float | None = None,
) -> dict[str, Any]:
    if not settings.has_api_key:
        return _error_result("MISSING_API_KEY", "Chưa cấu hình LLM_API_KEY trong file restaurant-api/.env")

    total_budget = settings.llm_timeout_sec if timeout_sec is None else max(0.5, float(timeout_sec))
    deadline = time.perf_counter() + total_budget
    max_retries = max(0, int(getattr(settings, "llm_max_retries", 2)))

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

    def _err(code: str, message: str, raw_response: Any = None, attempts: int = 1) -> dict[str, Any]:
        res = _error_result(code, message)
        res["request_payload"] = payload
        res["raw_response"] = raw_response
        res["attempts"] = attempts
        return res

    last_err: dict[str, Any] | None = None
    for attempt in range(1, max_retries + 2):
        remaining = deadline - time.perf_counter()
        if attempt > 1 and remaining <= 1.0:
            break
        per_call_timeout = max(0.5, min(float(settings.llm_timeout_sec), remaining))
        client = OpenAI(
            api_key=settings.llm_api_key,
            base_url=settings.llm_base_url,
            timeout=per_call_timeout,
            max_retries=0,  # Explicit bounded retry loop enforces the caller deadline.
        )
        try:
            response = client.chat.completions.create(**payload)
            body = response.model_dump()
            choice = body["choices"][0]
            message = choice["message"]
            logger.info(
                "[LLM RAW] model=%s finish_reason=%s len=%d attempt=%d",
                body.get("model", settings.llm_model),
                choice.get("finish_reason"),
                len(message.get("content") or ""),
                attempt,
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
                "attempts": attempt,
            }
        except APIStatusError as exc:
            detail = str(exc.message)[:500]
            logger.warning("[LLM HTTP ERROR] status=%s attempt=%d body=%s", exc.status_code, attempt, detail)
            last_err = _err(f"HTTP_{exc.status_code}", f"LLM HTTP {exc.status_code}: {detail}", raw_response=detail, attempts=attempt)
            if exc.status_code not in _RETRYABLE_STATUS_CODES or attempt > max_retries:
                return last_err
        except (APITimeoutError, APIConnectionError) as exc:
            logger.warning("[LLM TRANSIENT ERROR] type=%s attempt=%d err=%s", type(exc).__name__, attempt, exc)
            last_err = _err("LLM_REQUEST_ERROR", f"{type(exc).__name__}: {exc}", attempts=attempt)
            if attempt > max_retries:
                return last_err
        except Exception as exc:
            return _err("LLM_REQUEST_ERROR", f"{type(exc).__name__}: {exc}", attempts=attempt)

        backoff = min(1.5 * (2 ** (attempt - 1)), 4.0)
        if deadline - time.perf_counter() <= backoff + 1.0:
            break
        time.sleep(backoff)

    return last_err or _err("LLM_REQUEST_ERROR", "LLM request exhausted retries")
