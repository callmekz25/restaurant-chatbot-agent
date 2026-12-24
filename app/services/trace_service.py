"""Ghi nhận execution trace cho từng lượt chat và phát step realtime qua callback."""
from __future__ import annotations

import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from app.mcp.tools import call_mcp_tool

StepCallback = Callable[[dict[str, Any]], None]


def elapsed_ms(t0: float) -> float:
    return (time.perf_counter() - t0) * 1000


class ExecutionTracer:
    """Gom các step của một lượt chat và phát từng step qua `on_step`."""

    def __init__(self, on_step: StepCallback | None) -> None:
        self._on_step = on_step
        self._steps: dict[str, dict[str, Any]] = {}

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
        """Tạo step mới hoặc cập nhật step `step_id` đã có rồi trả về `step_id`."""
        step_id = step_id or f"step_{len(self._steps) + 1:02d}"
        step = {
            "step_id": step_id,
            "parent_id": parent_id,
            "type": step_type,  # agent | skill | tool | llm
            "name": name,
            "status": status,  # running | ok | error | blocked
            "duration_ms": round(duration_ms, 2),
            "usage": usage,
            "input": input_data,
            "output": output_data,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._steps[step_id] = step
        if self._on_step is not None:
            self._on_step(step)
        return step_id

    def run_tool(self, tool_name: str, args: Any, *, parent_id: str | None = None) -> dict[str, Any]:
        """Gọi MCP tool và ghi cặp step `running` → `ok`/`error` kèm thời gian."""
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
        for step in self._steps.values():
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

    def summary(self, stop_reason: str, model: str, total_ms: float) -> dict[str, Any]:
        steps = list(self._steps.values())
        usage = self.total_usage()
        return {
            "stop_reason": stop_reason,
            "model": model,
            "total_duration_ms": total_ms,
            "total_tokens": usage["total_tokens"] if usage else None,
            "usage": usage,
            "step_count": len(steps),
            "steps": steps,
        }
