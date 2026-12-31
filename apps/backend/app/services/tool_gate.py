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

from app.repositories.conversation_repo import get_conversation_owner
from app.services.trace_service import ExecutionTracer
from mcp_server.schemas import TOOL_MAP, TOOL_PERMISSION_MAP, error_payload, validate_tool_input

MEMORY_TOOL_AGENTS: frozenset[str] = frozenset({"menu-advisor", "reservation-advisor"})
MEMORY_TOOLS: frozenset[str] = frozenset({"get_user_memory", "save_user_memory"})


@dataclass
class GateContext:
    caller_role: Literal["orchestrator", "subagent"]
    caller_name: str
    conversation_id: str
    trace: ExecutionTracer
    parent_id: str | None = None
    owner_id: str | None = None
    allowed_subagents: set[str] | None = None
    allowed_skills: dict[str, dict[str, Any]] | None = None
    loaded_skills: dict[str, str] | None = None
    unlocked_tools: set[str] | None = None
    allow_write: bool = True
    on_tool_result: Callable[[str, Any], None] | None = None


Decision = Literal["allow", "ask", "deny"]


@dataclass(frozen=True)
class PermissionDecision:
    decision: Decision
    code: str = "ALLOWED"
    message: str = ""
    recovery_hint: str = ""
    retryable: bool = True


def check_permission(ctx: GateContext, tool_name: str, args: Any) -> PermissionDecision:
    """Evaluate `allow` / `ask` / `deny` for a schema-validated MCP tool using `TOOL_PERMISSION_MAP`."""
    perm = TOOL_PERMISSION_MAP.get(tool_name)
    if perm not in {"read", "write", "memory"}:
        return PermissionDecision(
            decision="deny",
            code="TOOL_NOT_ALLOWED",
            message=f"Tool '{tool_name}' chưa khai báo quyền hợp lệ trong TOOL_PERMISSION_MAP.",
            recovery_hint="Báo khách thao tác tạm không khả dụng và gửi hotline 0909-123-456.",
            retryable=False,
        )
    if perm == "memory":
        if ctx.caller_name not in MEMORY_TOOL_AGENTS:
            return PermissionDecision(
                decision="deny",
                code="PERMISSION_DENIED",
                message=f"Agent '{ctx.caller_name}' không được phép cập nhật bộ nhớ cá nhân hoá '{tool_name}'.",
                recovery_hint="Chỉ `menu-advisor` và `reservation-advisor` được cập nhật sở thích khách hàng.",
                retryable=False,
            )
        return PermissionDecision(decision="allow")
    if perm == "write":
        if not ctx.allow_write:
            return PermissionDecision(
                decision="deny",
                code="PERMISSION_DENIED",
                message=f"Agent '{ctx.caller_name}' chỉ có quyền đọc, không được gọi tool ghi '{tool_name}'.",
                recovery_hint=(
                    "Từ chối quyền cứng (retryable=false): KHÔNG thử lại và KHÔNG giao cho subagent khác. "
                    "Báo thật với khách là thao tác tạm không khả dụng và gửi hotline 0909-123-456."
                ),
                retryable=False,
            )
        if tool_name in ("create_reservation", "cancel_reservation") and (
            not isinstance(args, dict) or args.get("confirm") is not True
        ):
            verb = "tạo đơn đặt bàn" if tool_name == "create_reservation" else "hủy đơn"
            hint = (
                "Tóm tắt đầy đủ thông tin đặt bàn (ngày giờ, số khách, khu vực, món đặt trước, cọc/phụ thu VIP nếu có), "
                "hỏi khách xác nhận rồi gọi lại với confirm=true."
                if tool_name == "create_reservation"
                else "Tóm tắt thông tin đơn cùng chính sách hoàn/bảo lưu cọc, hỏi xác nhận rồi gọi lại với confirm=true."
            )
            return PermissionDecision(
                decision="ask",
                code="CONFIRMATION_REQUIRED",
                message=f"Khách chưa xác nhận {verb}.",
                recovery_hint=hint,
                retryable=True,
            )
    return PermissionDecision(decision="allow")


def _deny(
    ctx: GateContext,
    tool_name: str,
    args: Any,
    error_code: str,
    message: str,
    recovery_hint: str,
    *,
    decision: Decision = "deny",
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
            "decision": decision,
            "permission": TOOL_PERMISSION_MAP.get(tool_name),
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
    read_skill_resource_handler: Callable[[Any], dict[str, Any]] | None = None,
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

    # 2. Cổng subagent: chỉ cho phép `load_skill`, `read_skill_resource` (sau khi nạp skill) hoặc MCP tool đã mở khóa.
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

    if tool_name == "read_skill_resource":
        if not isinstance(args, dict):
            return _deny(
                ctx,
                tool_name,
                args,
                "INVALID_INPUT",
                "Tham số của `read_skill_resource` phải là JSON object.",
                "Truyền dạng `{\"skill_name\": \"...\", \"path\": \"references/...\"}`.",
            )
        skill_name = str(args.get("skill_name", "")).strip()
        rel_path = str(args.get("path", "")).strip()
        if not skill_name or not rel_path:
            return _deny(
                ctx,
                tool_name,
                args,
                "INVALID_INPUT",
                "Thiếu `skill_name` hoặc `path` khi gọi `read_skill_resource`.",
                "Truyền đầy đủ `skill_name` (skill đã nạp) và `path` trong `references/` hoặc `assets/`.",
            )
        if ctx.allowed_skills is not None and skill_name not in ctx.allowed_skills:
            return _deny(
                ctx,
                tool_name,
                args,
                "TOOL_NOT_ALLOWED",
                f"Subagent '{ctx.caller_name}' không có quyền đọc tài nguyên của skill '{skill_name}'.",
                f"Chỉ đọc tài nguyên thuộc các skill được cấp: {', '.join(sorted(ctx.allowed_skills)) or 'không có'}.",
                retryable=False,
            )
        loaded_skills = ctx.loaded_skills or {}
        if skill_name not in loaded_skills:
            return _deny(
                ctx,
                tool_name,
                args,
                "SKILL_NOT_LOADED",
                f"Chưa nạp skill '{skill_name}' trước khi đọc tài nguyên '{rel_path}'.",
                f"Hãy gọi load_skill(skill_name=\"{skill_name}\") trước rồi mới đọc tài nguyên.",
            )
        if read_skill_resource_handler is None:
            return _deny(
                ctx,
                tool_name,
                args,
                "GATE_MISCONFIGURED",
                "Chưa đăng ký read_skill_resource handler trong tool gate.",
                "Báo lỗi cấu hình hệ thống.",
                retryable=False,
            )
        return read_skill_resource_handler(args)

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

    unlocked_tools = ctx.unlocked_tools or set()
    loaded_skills = ctx.loaded_skills or {}
    is_preunlocked_memory = tool_name in MEMORY_TOOLS and tool_name in unlocked_tools
    if not loaded_skills and not is_preunlocked_memory:
        hint_skills = ", ".join(sorted(ctx.allowed_skills)) if ctx.allowed_skills else ""
        recovery = (
            f"Hãy gọi load_skill trước (chọn trong: {hint_skills}) rồi thử lại."
            if hint_skills
            else "Hãy gọi load_skill trước để mở khóa tool rồi thử lại."
        )
        return _deny(
            ctx,
            tool_name,
            args,
            "SKILL_NOT_LOADED",
            f"Chưa nạp skill nào trước khi gọi '{tool_name}'.",
            recovery,
        )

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

    # 3. Ép phạm vi phiên & người dùng: luôn ghi đè `conversation_id`, `owner_id`, `source` ở phía server.
    safe_args = dict(args) if isinstance(args, dict) else args
    props = spec.get("inputSchema", {}).get("properties", {})
    if isinstance(safe_args, dict) and "conversation_id" in props:
        safe_args["conversation_id"] = ctx.conversation_id
    if isinstance(safe_args, dict) and "owner_id" in props:
        resolved_owner = (ctx.owner_id or get_conversation_owner(ctx.conversation_id) or ctx.conversation_id).strip()
        safe_args["owner_id"] = resolved_owner
    if isinstance(safe_args, dict) and tool_name == "save_user_memory":
        safe_args["source"] = f"conversation:{ctx.conversation_id}"

    # 4. Kiểm tra schema trước khi kiểm tra quyền đọc/ghi và thực thi handler.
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

    # 5. Kiểm tra quyền read/write (allow / ask / deny) theo TOOL_PERMISSION_MAP.
    perm_result = check_permission(ctx, tool_name, safe_args)
    if perm_result.decision != "allow":
        return _deny(
            ctx,
            tool_name,
            safe_args,
            perm_result.code,
            perm_result.message,
            perm_result.recovery_hint,
            decision=perm_result.decision,
            retryable=perm_result.retryable,
        )

    # 6. Thực thi MCP tool hợp lệ.
    result = ctx.trace.run_tool(tool_name, safe_args, parent_id=ctx.parent_id)
    if ctx.on_tool_result is not None and not (isinstance(result, dict) and result.get("is_error")):
        ctx.on_tool_result(tool_name, result)
    return result
