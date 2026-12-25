"""Centralized permission gate for all LLM tool calls (`delegate_agent`, `load_skill`, and MCP tools).

Every tool call produced by the orchestrator or any subagent must pass through
`authorize_and_execute()` before any handler runs:
  1. Role & permission check (orchestrator allowlist, subagent skill scope, `allowed-tools`).
  2. Session scope enforcement (server-side override of `conversation_id`).
  3. Input schema validation (`validate_tool_input`).
  4. Audited execution via handler / `ExecutionTracer`.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from app.mcp.schemas import TOOL_MAP, error_payload, validate_tool_input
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
    """Authorize a tool call from an LLM and execute it only if every policy check passes."""
    # 1. Orchestrator gate: only `delegate_agent` is permitted.
    if ctx.caller_role == "orchestrator":
        if tool_name != "delegate_agent":
            return _deny(
                ctx,
                tool_name,
                args,
                "TOOL_NOT_ALLOWED",
                f"Orchestrator cannot call '{tool_name}' directly.",
                "Use only `delegate_agent(agent_name, task)` to delegate work to a specialist subagent.",
                retryable=False,
            )
        if not isinstance(args, dict):
            return _deny(
                ctx,
                tool_name,
                args,
                "INVALID_INPUT",
                "Arguments for `delegate_agent` must be a JSON object.",
                "Pass `{\"agent_name\": \"...\", \"task\": \"...\"}`.",
            )
        agent_name = str(args.get("agent_name", "")).strip()
        if ctx.allowed_subagents is not None and agent_name not in ctx.allowed_subagents:
            return _deny(
                ctx,
                tool_name,
                args,
                "NOT_FOUND",
                f"Subagent '{agent_name}' is not permitted or does not exist.",
                f"Choose one of: {', '.join(sorted(ctx.allowed_subagents))}.",
            )
        task = str(args.get("task", "")).strip() or "Handle the customer's current request."
        if delegate_handler is None:
            return _deny(
                ctx,
                tool_name,
                args,
                "GATE_MISCONFIGURED",
                "No delegate handler registered in the tool gate.",
                "Report a system configuration error.",
                retryable=False,
            )
        return delegate_handler(agent_name, task)

    # 2. Subagent gate: `load_skill` or unlocked domain MCP tools only.
    if tool_name == "load_skill":
        if load_skill_handler is None:
            return _deny(
                ctx,
                tool_name,
                args,
                "GATE_MISCONFIGURED",
                "No load_skill handler registered in the tool gate.",
                "Report a system configuration error.",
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
            f"Tool '{tool_name}' does not exist in the local MCP registry.",
            "Call only registered tools unlocked by your loaded skills.",
        )

    loaded_skills = ctx.loaded_skills or {}
    required_skill = str(spec.get("skill", ""))
    if required_skill and required_skill not in loaded_skills:
        return _deny(
            ctx,
            tool_name,
            args,
            "SKILL_NOT_LOADED",
            f"Tool '{tool_name}' belongs to skill '{required_skill}', which has not been loaded yet.",
            f"Call load_skill(skill_name='{required_skill}') first, then retry '{tool_name}'.",
        )

    unlocked_tools = ctx.unlocked_tools or set()
    if tool_name not in unlocked_tools:
        return _deny(
            ctx,
            tool_name,
            args,
            "TOOL_NOT_ALLOWED",
            f"Tool '{tool_name}' is not permitted by `allowed-tools` in the loaded skills.",
            (
                "Hard permission denial (retryable=false): do NOT retry and do NOT delegate to other subagents. "
                "Report honestly to the customer that this action is currently unavailable and share hotline 0909-123-456."
            ),
            retryable=False,
        )

    # 3. Session scope enforcement: always override `conversation_id` server-side.
    safe_args = dict(args) if isinstance(args, dict) else args
    if isinstance(safe_args, dict) and "conversation_id" in spec.get("inputSchema", {}).get("properties", {}):
        safe_args["conversation_id"] = ctx.conversation_id

    # 4. Schema validation before invoking the MCP tool handler.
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

    # 5. Execute authorized MCP tool.
    return ctx.trace.run_tool(tool_name, safe_args, parent_id=ctx.parent_id)
