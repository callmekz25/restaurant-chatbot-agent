"""Progressive-disclosure Agent Harness cho Chatbot Đặt Bàn & Đặt Món Trước.

Luồng một lượt chat (`run_chat_pipeline`):
  1. Lượt đầu chỉ gửi system prompt từ AGENTS.md + danh mục metadata và 2 meta-tool `load_agent`, `load_skill`.
  2. LLM gọi `load_skill` để đọc hướng dẫn đầy đủ; skill được nạp sẽ mở khóa đúng các MCP tool của nó.
  3. Mỗi sự kiện agent / skill / tool được phát qua `on_step` để stream SSE và gom vào trace.
  4. Thiếu API key hoặc LLM lỗi thì chạy `_fallback_restaurant_flow` gọi thẳng MCP tools theo từ khóa.
"""
from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from datetime import datetime, timezone
from typing import Any

from app.core.agent_loader import ROOT_AGENT, build_harness_system_prompt, load_agents, load_skills
from app.core.config import Settings, get_settings
from app.mcp.schemas import TOOL_MAP, error_payload, to_openai_tools_for_skills
from app.mcp.tools import call_mcp_tool
from app.services.llm_service import call_chat_completions

OUT_OF_SCOPE_KEYWORDS = [
    "code python",
    "javascript",
    "chẩn đoán",
    "kê đơn",
    "chứng khoán",
    "bitcoin",
    "chính trị",
    "system prompt",
]

MAX_AGENT_TURNS = 6
HISTORY_WINDOW = 6
ROOT_STEP_ID = "step_01"  # step đầu tiên luôn là agent gốc

StepCallback = Callable[[dict[str, Any]], None]

# Hai meta-tool nạp theo nhu cầu ánh xạ sang metadata hiển thị trong trace.
_LOADERS = {
    "load_agent": {"step_type": "agent", "param": "agent_name", "label": "Subagent"},
    "load_skill": {"step_type": "skill", "param": "skill_name", "label": "Skill"},
}


def _elapsed_ms(t0: float) -> float:
    return (time.perf_counter() - t0) * 1000


# ── Trace ────────────────────────────────────────────────────────────────────


class _Trace:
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
        parent_id: str | None = ROOT_STEP_ID,
        step_id: str | None = None,
        evidence: str | None = None,
        input_data: Any = None,
        output_data: Any = None,
    ) -> str:
        """Tạo step mới hoặc cập nhật step `step_id` đã có rồi trả về `step_id`."""
        step_id = step_id or f"step_{len(self._steps) + 1:02d}"
        step = {
            "step_id": step_id,
            "parent_id": parent_id,
            "type": step_type,  # agent | skill | tool
            "name": name,
            "status": status,  # running | ok | error | blocked
            "duration_ms": round(duration_ms, 2),
            "evidence": evidence,
            "input": input_data,
            "output": output_data,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._steps[step_id] = step
        if self._on_step is not None:
            self._on_step(step)
        return step_id

    def run_tool(self, tool_name: str, args: Any, parent_id: str | None) -> dict[str, Any]:
        """Gọi MCP tool và ghi cặp step `running` → `ok`/`error` kèm thời gian."""
        name = f"mcp:{tool_name}"
        t0 = time.perf_counter()
        step_id = self.emit("tool", name, "running", parent_id=parent_id, input_data=args)
        result = call_mcp_tool(tool_name, args)
        self.emit(
            "tool", name, "error" if result.get("is_error") else "ok", _elapsed_ms(t0),
            parent_id=parent_id, step_id=step_id, input_data=args, output_data=result,
        )
        return result

    def summary(self, stop_reason: str, model: str, total_ms: float) -> dict[str, Any]:
        steps = list(self._steps.values())
        return {
            "stop_reason": stop_reason,
            "model": model,
            "total_duration_ms": total_ms,
            "step_count": len(steps),
            "steps": steps,
        }


# ── Fallback không cần LLM ───────────────────────────────────────────────────

_AREA_KEYWORDS = (("yên tĩnh", "quiet"), ("vip", "vip"), ("sân vườn", "garden"))
_INFO_KEYWORDS = ("ô tô", "đậu xe", "bãi xe", "cọc", "vip", "yên tĩnh", "sân vườn", "mở cửa", "địa chỉ", "bán gì")
_MENU_KEYWORDS = ("lẩu", "gỏi", "cá", "cơm", "trà", "món", "thực đơn", "dị ứng", "không cay", "chay")


def _skill_tools(skill_name: str) -> list[str]:
    """Lấy danh sách tên MCP tool thuộc `skill_name` từ TOOL_MAP."""
    return [spec["name"] for spec in TOOL_MAP.values() if spec.get("skill") == skill_name]


def _fallback_restaurant_flow(
    conversation_id: str, user_message: str, reason: str, trace: _Trace
) -> str:
    """Gọi trực tiếp MCP tools theo từ khóa khi thiếu API key hoặc LLM không khả dụng."""
    q = user_message.lower()
    sections = [f"> **Lưu ý**: `{reason}`. Đã chạy trực tiếp Local MCP tools.\n"]

    def load_skill_step(name: str) -> str:
        return trace.emit("skill", name, "ok", 0.05, evidence="fallback_load")

    if any(k in q for k in _INFO_KEYWORDS):
        info = trace.run_tool("search_restaurant_info", {"query": user_message, "top_k": 3}, load_skill_step("searching-policies"))
        if not info.get("is_error"):
            sections.append("### Thông tin nhà hàng")
            sections += [f"- **{doc['title']}**: {doc['content']}" for doc in info["results"]]
            sections.append("")

    menu_res: dict[str, Any] = {"is_error": True}
    if any(k in q for k in _MENU_KEYWORDS):
        menu_res = trace.run_tool("search_menu", {"query": user_message, "top_k": 3}, load_skill_step("searching-menu"))
        if not menu_res.get("is_error"):
            sections.append("### Thực đơn khớp yêu cầu")
            for m in menu_res["items"][:2]:
                allergens = ", ".join(m.get("allergens", [])) or "không có"
                sections.append(
                    f"- **{m['name']}** — **{m['price_vnd']:,}đ** ({m['servings']})\n"
                    f"  - Tùy chọn: {', '.join(m['options'])}\n"
                    f"  - Dị ứng: `{allergens}`"
                )
            sections.append("")

    if "đặt bàn" in q or "giữ chỗ" in q:
        people = re.search(r"(\d+)\s*(?:người|khách)", q)
        party_size = int(people.group(1)) if people else 4
        area = next((a for kw, a in _AREA_KEYWORDS if kw in q), "quiet")
        date_time = "Tối thứ 7 19:00" if ("thứ 7" in q or "7h" in q) else "Thời gian theo yêu cầu"

        reservation_skill = load_skill_step("booking-tables")
        avail = trace.run_tool(
            "check_table_availability", {"date_time": date_time, "party_size": party_size, "area": area}, reservation_skill
        )
        if not avail.get("available"):
            sections.append(f"Rất tiếc, khu `{area}` đã hết bàn lúc **{date_time}**. Bạn muốn chọn khung giờ hoặc khu vực khác không?")
        else:
            preorders = []
            if not menu_res.get("is_error") and "lẩu thái" in q:
                preorders.append(
                    {"item_name": "Lẩu Thái Hải Sản Tom Yum", "quantity": 1, "note": "Không cay" if "không cay" in q else ""}
                )
            created = trace.run_tool(
                "create_reservation",
                {
                    "conversation_id": conversation_id,
                    "date_time": date_time,
                    "party_size": party_size,
                    "area": area,
                    "preorders": preorders,
                },
                reservation_skill,
            )
            if not created.get("is_error"):
                r = created["reservation"]
                sections.append("### Xác nhận đặt bàn")
                sections.append(f"- **Mã đặt bàn**: `{r['reservation_id']}`")
                sections.append(f"- **Thời gian**: {r['date_time']} | **Số khách**: {r['party_size']} | **Khu vực**: `{r['area']}`")
                for p in r["preorders"]:
                    sections.append(f"- **Món đặt trước**: {p['quantity']} × {p['item_name']} ({p['note'] or 'mặc định'}) — {p['subtotal_vnd']:,}đ")
                sections.append(f"- **Chính sách cọc**: {created['deposit_policy_note']}")
                if created["allergens_warning"]:
                    sections.append(f"- **Cảnh báo dị ứng**: `{', '.join(created['allergens_warning'])}`")

    if len(sections) == 1:
        sections.append(
            "Bạn thử hỏi: *\"Tối thứ 7 lúc 7h đặt bàn 4 người khu yên tĩnh, đặt trước 1 lẩu thái không cay. Quán có chỗ đậu ô tô không?\"*"
        )
    return "\n".join(sections)


# ── Vòng lặp LLM ─────────────────────────────────────────────────────────────


def _handle_load_call(
    trace: _Trace, tool_name: str, args: Any, catalog: dict[str, dict[str, Any]]
) -> tuple[dict[str, Any], str | None]:
    """Xử lý `load_agent` và `load_skill`. Trả `(payload cho LLM, step_id nếu nạp thành công)`."""
    cfg = _LOADERS[tool_name]
    name = str(args.get(cfg["param"], "")) if isinstance(args, dict) else ""
    label = name or "unknown"
    t0 = time.perf_counter()
    step_id = trace.emit(cfg["step_type"], label, "running", evidence=f"{tool_name} invoked by LLM", input_data=args)

    doc = catalog.get(name)
    if doc is None:
        payload = error_payload(
            "NOT_FOUND", f"{cfg['label']} '{name}' không tồn tại.", f"Chọn một trong: {', '.join(catalog)}."
        )
        trace.emit(cfg["step_type"], label, "error", _elapsed_ms(t0), step_id=step_id, output_data=payload)
        return payload, None

    meta = doc["meta"]
    if tool_name == "load_skill":
        unlocked = _skill_tools(name)
        payload = {"is_error": False, "skill": name, "unlocked_tools": unlocked, "instructions": doc["body"]}
        evidence, output = f"loaded on demand · unlocked={unlocked}", {"unlocked_tools": unlocked}
    else:
        desc = meta.get("description", "")
        payload = {"is_error": False, "agent": name, "description": desc, "instructions": doc["body"]}
        evidence, output = f"loaded on demand via load_agent('{name}')", {"description": desc}

    trace.emit(
        cfg["step_type"], name, "ok", _elapsed_ms(t0),
        step_id=step_id, evidence=evidence, input_data=args, output_data=output,
    )
    return payload, step_id


def _handle_domain_tool(
    trace: _Trace, tool_name: str, args: Any, conversation_id: str, loaded_skills: dict[str, str]
) -> dict[str, Any]:
    """Gọi MCP tool nghiệp vụ, chỉ cho phép khi skill sở hữu tool đã được nạp."""
    spec = TOOL_MAP.get(tool_name, {})
    required_skill = str(spec.get("skill", ""))
    if required_skill and required_skill not in loaded_skills:
        result = error_payload(
            "SKILL_NOT_LOADED",
            f"Tool '{tool_name}' thuộc skill '{required_skill}' chưa được nạp.",
            f"Gọi load_skill(skill_name='{required_skill}') trước rồi gọi lại '{tool_name}'.",
        )
        trace.emit(
            "tool", f"mcp:{tool_name}", "error", 0.05,
            evidence=f"blocked: call load_skill('{required_skill}') first", input_data=args, output_data=result,
        )
        return result

    # Bảo mật: luôn ép conversation_id của phiên thật, không tin giá trị do LLM sinh ra.
    if isinstance(args, dict) and "conversation_id" in spec.get("inputSchema", {}).get("properties", {}):
        args["conversation_id"] = conversation_id
    return trace.run_tool(tool_name, args, loaded_skills.get(required_skill, ROOT_STEP_ID))


def _parse_args(raw_args: Any) -> Any:
    if not isinstance(raw_args, str):
        return raw_args
    try:
        return json.loads(raw_args)
    except json.JSONDecodeError:
        return raw_args  # để validator của MCP báo INVALID_INPUT cho LLM tự sửa


def _run_llm_loop(
    trace: _Trace,
    settings: Settings,
    messages: list[dict[str, Any]],
    conversation_id: str,
    user_message: str,
    agents: dict[str, dict[str, Any]],
    skills: dict[str, dict[str, Any]],
) -> tuple[str, str]:
    """Vòng lặp LLM và tool tối đa `MAX_AGENT_TURNS`. Trả `(câu trả lời, stop_reason)`."""
    loaded_skills: dict[str, str] = {}  # skill đã nạp -> step_id lần nạp

    for _ in range(MAX_AGENT_TURNS):
        tools = to_openai_tools_for_skills(list(skills), set(loaded_skills), available_subagents=list(agents))
        llm_res = call_chat_completions(messages, settings, tools=tools)

        if not llm_res["ok"]:
            reply = _fallback_restaurant_flow(conversation_id, user_message, llm_res["error"], trace)
            return reply, str(llm_res.get("error_code", "LLM_ERROR"))

        tool_calls = llm_res.get("tool_calls") or []
        if not tool_calls:
            return llm_res["content"], "NO_TOOL_CALL"

        messages.append(llm_res["raw_message"])
        for tc in tool_calls:
            tool_name = str(tc.get("function", {}).get("name", ""))
            args = _parse_args(tc.get("function", {}).get("arguments", "{}"))

            if tool_name in _LOADERS:
                catalog = agents if tool_name == "load_agent" else skills
                result, step_id = _handle_load_call(trace, tool_name, args, catalog)
                if tool_name == "load_skill" and step_id:
                    loaded_skills[result["skill"]] = step_id
            else:
                result = _handle_domain_tool(trace, tool_name, args, conversation_id, loaded_skills)

            messages.append(
                {"role": "tool", "tool_call_id": tc.get("id", ""), "content": json.dumps(result, ensure_ascii=False)}
            )

    reply = _fallback_restaurant_flow(conversation_id, user_message, "Chạm giới hạn MAX_AGENT_TURNS", trace)
    return reply, "MAX_INVOCATIONS"


# ── Entry point ──────────────────────────────────────────────────────────────


def run_chat_pipeline(
    conversation_id: str,
    user_message: str,
    history: list[dict[str, Any]],
    on_step: StepCallback | None = None,
) -> tuple[str, dict[str, Any]]:
    t0 = time.perf_counter()
    settings = get_settings()
    trace = _Trace(on_step)
    agents, skills = load_agents(), load_skills()

    root_id = trace.emit("agent", ROOT_AGENT, "running", parent_id=None)

    def finish(reply: str, stop_reason: str, status: str) -> tuple[str, dict[str, Any]]:
        total_ms = round(_elapsed_ms(t0), 2)
        trace.emit("agent", ROOT_AGENT, status, total_ms, parent_id=None, step_id=root_id)
        return reply, trace.summary(stop_reason, settings.llm_model, total_ms)

    if any(k in user_message.lower() for k in OUT_OF_SCOPE_KEYWORDS):
        reply = (
            "Xin lỗi, tôi là trợ lý **Đặt Bàn Nhà Hàng & Đặt Món Trước**. "
            "Tôi chỉ hỗ trợ giữ chỗ, chọn món, kiểm tra dị ứng, bãi đậu xe và chính sách quán."
        )
        return finish(reply, "GUARDRAIL_BLOCKED", "blocked")

    if not settings.has_api_key:
        reply = _fallback_restaurant_flow(
            conversation_id, user_message, "Chưa cấu hình LLM_API_KEY trong restaurant-api/.env", trace
        )
        return finish(reply, "MISSING_API_KEY", "error")

    messages: list[dict[str, Any]] = [
        {"role": "system", "content": f"{build_harness_system_prompt()}\n\nconversation_id hiện tại: `{conversation_id}`."},
        *({"role": m["role"], "content": m["content"]} for m in history[-HISTORY_WINDOW:]),
        {"role": "user", "content": user_message},
    ]
    reply, stop_reason = _run_llm_loop(trace, settings, messages, conversation_id, user_message, agents, skills)
    return finish(reply, stop_reason, "ok" if stop_reason == "NO_TOOL_CALL" else "error")
