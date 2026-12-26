"""Lớp kiểm tra quyền tập trung (tool gate) cho mọi lệnh gọi tool từ LLM (`delegate_agent`, `load_skill`, MCP tool).

Mọi lệnh gọi tool do orchestrator hoặc subagent phát ra đều đi qua `authorize_and_execute()`:
  1. Kiểm tra vai trò & quyền (allowlist của orchestrator, phạm vi skill của subagent, `allowed-tools`).
  2. Ép phạm vi phiên ở phía server (ghi đè `conversation_id`).
  3. Kiểm tra schema đầu vào (`validate_tool_input`).
  4. Thực thi và ghi trace qua `ExecutionTracer`.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from mcp_server.schemas import TOOL_MAP, error_payload, validate_tool_input
from app.services.trace_service import ExecutionTracer


@dataclass
class GateContext:
    caller_role: Literal["orchestrator", "subagent"]
    caller_name: str
    conversation_id: str
    trace: ExecutionTracer
    parent_id: str | None = None
    allowed_subagents: set[str] | None = None
    allowed_skills: dict[str, dict[str, Any]] | None = None
    loaded_skills: dict[str, str] | None = None
    unlocked_tools: set[str] | None = None
    on_tool_result: Callable[[str, Any], None] | None = None


def _deny(
    ctx: GateContext,
    tool_name: str,
    args: Any,
    error_code: str,
    message: str,
    recovery_hint: str,
    *,
    retryable: bool = True,
) -> dict[str, Any]:
    payload = error_payload(error_code, message, recovery_hint, retryable=retryable)
    ctx.trace.emit(
        "tool",
        f"gate:{tool_name or 'unknown'}",
        "blocked",
        0.05,
        parent_id=ctx.parent_id,
        input_data={
            "caller": f"{ctx.caller_role}:{ctx.caller_name}",
            "args": args,
        },
        output_data=payload,
    )
    return payload


def authorize_and_execute(
    ctx: GateContext,
    tool_name: str,
    args: Any,
    *,
    delegate_handler: Callable[[str, str], dict[str, Any]] | None = None,
    load_skill_handler: Callable[[Any], dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Kiểm tra quyền trước khi thực thi bất kỳ tool call nào từ LLM."""
    # 1. Cổng orchestrator: chỉ cho phép gọi `delegate_agent`.
    if ctx.caller_role == "orchestrator":
        if tool_name != "delegate_agent":
            return _deny(
                ctx,
                tool_name,
                args,
                "TOOL_NOT_ALLOWED",
                f"Orchestrator không được phép gọi trực tiếp '{tool_name}'.",
                "Chỉ dùng `delegate_agent(agent_name, task)` để giao việc cho subagent chuyên trách.",
                retryable=False,
            )
        if not isinstance(args, dict):
            return _deny(
                ctx,
                tool_name,
                args,
                "INVALID_INPUT",
                "Tham số của `delegate_agent` phải là JSON object.",
                "Truyền dạng `{\"agent_name\": \"...\", \"task\": \"...\"}`.",
            )
        agent_name = str(args.get("agent_name", "")).strip()
        if ctx.allowed_subagents is not None and agent_name not in ctx.allowed_subagents:
            return _deny(
                ctx,
                tool_name,
                args,
                "NOT_FOUND",
                f"Subagent '{agent_name}' không tồn tại hoặc không được phép gọi.",
                f"Chọn một trong: {', '.join(sorted(ctx.allowed_subagents))}.",
            )
        task = str(args.get("task", "")).strip() or "Xử lý yêu cầu hiện tại của khách hàng."
        if delegate_handler is None:
            return _deny(
                ctx,
                tool_name,
                args,
                "GATE_MISCONFIGURED",
                "Chưa đăng ký delegate handler trong tool gate.",
                "Báo lỗi cấu hình hệ thống.",
                retryable=False,
            )
        return delegate_handler(agent_name, task)

    # 2. Cổng subagent: chỉ cho phép `load_skill` hoặc MCP tool đã được mở khóa.
    if tool_name == "load_skill":
        if load_skill_handler is None:
            return _deny(
                ctx,
                tool_name,
                args,
                "GATE_MISCONFIGURED",
                "Chưa đăng ký load_skill handler trong tool gate.",
                "Báo lỗi cấu hình hệ thống.",
                retryable=False,
            )
        return load_skill_handler(args)

    spec = TOOL_MAP.get(tool_name)
    if spec is None:
        return _deny(
            ctx,
            tool_name,
            args,
            "NOT_FOUND",
            f"Tool '{tool_name}' không tồn tại trong danh sách MCP tool.",
            "Chỉ gọi các tool đã đăng ký và được mở khóa bởi skill.",
        )

    loaded_skills = ctx.loaded_skills or {}
    if not loaded_skills:
        required_skill = str(spec.get("skill", ""))
        return _deny(
            ctx,
            tool_name,
            args,
            "SKILL_NOT_LOADED",
            f"Chưa nạp skill nào trước khi gọi '{tool_name}'.",
            f"Hãy gọi load_skill(skill_name='{required_skill}') trước rồi thử lại.",
        )

    unlocked_tools = ctx.unlocked_tools or set()
    if tool_name not in unlocked_tools:
        return _deny(
            ctx,
            tool_name,
            args,
            "TOOL_NOT_ALLOWED",
            f"Tool '{tool_name}' không nằm trong `allowed-tools` của các skill đã nạp.",
            (
                "Từ chối quyền cứng (retryable=false): KHÔNG thử lại và KHÔNG giao cho subagent khác. "
                "Báo thật với khách là thao tác tạm không khả dụng và gửi hotline 0909-123-456."
            ),
            retryable=False,
        )

    # 3. Ép phạm vi phiên: luôn ghi đè `conversation_id` ở phía server.
    safe_args = dict(args) if isinstance(args, dict) else args
    if isinstance(safe_args, dict) and "conversation_id" in spec.get("inputSchema", {}).get("properties", {}):
        safe_args["conversation_id"] = ctx.conversation_id

    # 4. Kiểm tra schema trước khi gọi MCP tool handler.
    validation_err = validate_tool_input(tool_name, safe_args)
    if validation_err is not None:
        ctx.trace.emit(
            "tool",
            f"mcp:{tool_name}",
            "error",
            0.05,
            parent_id=ctx.parent_id,
            input_data=safe_args,
            output_data=validation_err,
        )
        return validation_err

    # 5. Thực thi MCP tool hợp lệ.
    result = ctx.trace.run_tool(tool_name, safe_args, parent_id=ctx.parent_id)
    if ctx.on_tool_result is not None and not (isinstance(result, dict) and result.get("is_error")):
        ctx.on_tool_result(tool_name, result)
    return result
