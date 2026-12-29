"""Record compact execution traces for each chat turn and emit live steps via callback."""
from __future__ import annotations

import re
import threading
import time
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from mcp_server.tools import call_mcp_tool

StepCallback = Callable[[dict[str, Any]], None]

_SENSITIVE_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "llm_api_key",
        "gemini_api_key",
        "authorization",
        "cookie",
        "set-cookie",
        "token",
        "access_token",
        "refresh_token",
        "secret",
        "password",
        "credential",
        "rb_owner_id",
    }
)
_SECRET_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?i)(Bearer\s+)[A-Za-z0-9._\-+/=]{8,}"), r"\1[REDACTED]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"), "sk-[REDACTED]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}\b"), "AIza[REDACTED]"),
    (re.compile(r"\b(rb_owner_id=)[0-9a-f]{32}\b", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(?i)((?:api[_-]?key|token|secret|password)\s*[=:]\s*)[^\s,;\"']+"), r"\1[REDACTED]"),
)


def redact_secrets(value: Any) -> Any:
    """Recursively mask credentials, API keys, tokens, and session cookies before tracing."""
    if isinstance(value, str):
        masked = value
        for pattern, replacement in _SECRET_PATTERNS:
            masked = pattern.sub(replacement, masked)
        return masked
    if isinstance(value, dict):
        return {
            k: ("[REDACTED]" if str(k).lower() in _SENSITIVE_KEYS else redact_secrets(v))
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [redact_secrets(v) for v in value]
    if isinstance(value, tuple):
        return [redact_secrets(v) for v in value]
    return value


def estimate_cost_usd(
    usage: dict[str, int] | None,
    price_per_1m_input_usd: float,
    price_per_1m_output_usd: float,
) -> float:
    """Estimate USD cost from prompt/completion token counts and per-1M prices."""
    if not usage:
        return 0.0
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    cost = (
        prompt_tokens * max(0.0, float(price_per_1m_input_usd))
        + completion_tokens * max(0.0, float(price_per_1m_output_usd))
    ) / 1_000_000.0
    return round(cost, 6)


def elapsed_ms(t0: float) -> float:
    return (time.perf_counter() - t0) * 1000


def _clean_usage(raw: dict[str, Any] | None) -> dict[str, int] | None:
    if not isinstance(raw, dict) or not raw:
        return None
    prompt = int(raw.get("prompt_tokens") or 0)
    completion = int(raw.get("completion_tokens") or 0)
    total = int(raw.get("total_tokens") or (prompt + completion))
    if total <= 0:
        return None
    return {
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": total,
    }


class ExecutionTracer:
    """Collects compact steps for a single turn and broadcasts updates through `on_step`."""

    def __init__(self, on_step: StepCallback | None) -> None:
        self._on_step = on_step
        self._steps: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()
        self.trace_id = f"tr_{uuid.uuid4().hex[:10]}"

    def emit(
        self,
        step_type: str,
        name: str,
        status: str,
        duration_ms: float = 0,
        *,
        step_id: str | None = None,
        parent_id: str | None = None,
        usage: dict[str, Any] | None = None,
        input_data: Any = None,
        output_data: Any = None,
    ) -> str:
        """Create or update a compact trace step and return its `step_id` (thread-safe)."""
        with self._lock:
            step_id = step_id or f"step_{len(self._steps) + 1:02d}"
            step: dict[str, Any] = {
                "step_id": step_id,
                "type": step_type,  # agent | skill | tool | llm | plan | context
                "name": name,
                "status": status,  # running | ok | error | blocked
                "duration_ms": round(duration_ms, 2),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
            if parent_id is not None:
                step["parent_id"] = parent_id
            clean_u = _clean_usage(usage)
            if clean_u is not None:
                step["usage"] = clean_u
            if input_data is not None:
                step["input"] = redact_secrets(input_data)
            if output_data is not None:
                step["output"] = redact_secrets(output_data)
            self._steps[step_id] = step
            callback = self._on_step
        if callback is not None:
            callback(step)
        return step_id

    def run_tool(self, tool_name: str, args: Any, *, parent_id: str | None = None) -> dict[str, Any]:
        """Execute an MCP tool and record `running` -> `ok`/`error` with duration."""
        name = f"mcp:{tool_name}"
        t0 = time.perf_counter()
        step_id = self.emit("tool", name, "running", parent_id=parent_id, input_data=args)
        result = call_mcp_tool(tool_name, args)
        self.emit(
            "tool",
            name,
            "error" if result.get("is_error") else "ok",
            elapsed_ms(t0),
            step_id=step_id,
            parent_id=parent_id,
            input_data=args,
            output_data=result,
        )
        return result

    def total_usage(self) -> dict[str, int] | None:
        prompt = 0
        completion = 0
        total = 0
        found = False
        with self._lock:
            steps_snapshot = list(self._steps.values())
        for step in steps_snapshot:
            if step.get("type") != "llm":
                continue
            usage = step.get("usage")
            if isinstance(usage, dict) and usage:
                found = True
                p = int(usage.get("prompt_tokens") or 0)
                c = int(usage.get("completion_tokens") or 0)
                prompt += p
                completion += c
                total += int(usage.get("total_tokens") or (p + c))
        if not found:
            return None
        return {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": total,
        }

    def summary(
        self,
        stop_reason: str,
        model: str,
        total_ms: float,
        *,
        cost: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            steps = list(self._steps.values())
        usage = self.total_usage()
        result: dict[str, Any] = {
            "trace_id": self.trace_id,
            "stop_reason": stop_reason,
            "model": model,
            "total_duration_ms": total_ms,
            "total_tokens": usage["total_tokens"] if usage else None,
            "usage": usage,
            "step_count": len(steps),
            "error_code": None if stop_reason == "NO_TOOL_CALL" else stop_reason,
            "steps": steps,
        }
        if cost is not None:
            result["cost"] = cost
        return result
