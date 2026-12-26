"""Schema công cụ MCP, kiểm tra đầu vào chặt chẽ và thông báo lỗi phục hồi cho trợ lý đặt bàn nhà hàng."""
from __future__ import annotations

import re
from typing import Any

BOOKABLE_AREAS = ["quiet", "garden", "vip"]
VALID_AREAS = [*BOOKABLE_AREAS, "any"]

_CONVERSATION_ID = {
    "type": "string",
    "pattern": r"^[a-zA-Z0-9_-]{4,64}$",
    "description": "Mã phiên hội thoại hiện tại; hệ thống tự ép ở phía server để giới hạn phạm vi phiên.",
}
_RESERVATION_ID = {
    "type": "string",
    "pattern": r"^RES-[A-Z0-9]{6,12}$",
    "description": "Mã đơn đặt bàn định dạng RES-XXXXXX, ví dụ 'RES-A1B2C3'.",
}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_restaurant_info",
        "skill": "policy-grounding",
        "description": (
            "Tra cứu thông tin nhà hàng trong dữ liệu RAG/SQLite: tổng quan, tóm tắt thực đơn, "
            "bãi đậu ô tô/xe máy, khu vực ngồi (quiet, garden, vip), giờ mở cửa, địa chỉ, "
            "chính sách đặt cọc đoàn từ 8 khách và quy định hủy/đổi bàn."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["query"],
            "properties": {
                "query": {
                    "type": "string",
                    "minLength": 2,
                    "maxLength": 300,
                    "description": "Từ khóa thông tin nhà hàng cần tra cứu, ví dụ 'bãi đậu ô tô' hoặc 'đặt cọc đoàn đông'.",
                },
                "top_k": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 5,
                    "default": 3,
                    "description": "Số kết quả tối đa trả về (từ 1 đến 5).",
                },
            },
        },
    },
    {
        "name": "search_menu",
        "skill": "dietary-menu-advisor",
        "description": (
            "Tra cứu thực đơn nhà hàng gồm giá tiền, khẩu phần, thành phần định lượng, "
            "món chay, độ cay và các tùy chọn điều chỉnh."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["query"],
            "properties": {
                "query": {
                    "type": "string",
                    "minLength": 2,
                    "maxLength": 300,
                    "description": "Tên món ăn hoặc từ khóa lọc thực đơn.",
                },
                "top_k": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 6,
                    "default": 4,
                    "description": "Số món tối đa trả về (từ 1 đến 6).",
                },
            },
        },
    },
    {
        "name": "check_table_availability",
        "skill": "reservation-guard",
        "description": (
            "Kiểm tra bàn trống trong SQLite theo ngày giờ, số khách và khu vực ngồi "
            "('quiet', 'garden', 'vip' hoặc 'any')."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["date_time", "party_size", "area"],
            "properties": {
                "date_time": {
                    "type": "string",
                    "minLength": 3,
                    "maxLength": 80,
                    "description": "Thời gian đặt bàn định dạng YYYY-MM-DD HH:mm (24h), ví dụ '2026-12-26 19:00'.",
                },
                "party_size": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 30,
                    "description": "Số lượng khách (từ 1 đến 30).",
                },
                "area": {
                    "type": "string",
                    "enum": VALID_AREAS,
                    "description": "Khu vực ngồi mong muốn.",
                },
            },
        },
    },
    {
        "name": "estimate_booking_cost",
        "skill": "reservation-guard",
        "description": (
            "Tính toán chính xác tạm tính món đặt trước, phụ thu phòng VIP (300.000đ, miễn từ 3.000.000đ), "
            "tổng tạm tính, cờ deposit_required và số tiền đặt cọc 30% (tối thiểu 500.000đ). "
            "Gọi trước khi hỏi khách xác nhận đặt bàn để tránh tự nhẩm sai."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["party_size", "area"],
            "properties": {
                "party_size": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 30,
                    "description": "Số lượng khách (từ 1 đến 30).",
                },
                "area": {
                    "type": "string",
                    "enum": BOOKABLE_AREAS,
                    "description": "Khu vực đặt bàn.",
                },
                "preorders": {
                    "type": "array",
                    "maxItems": 15,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["item_name", "quantity"],
                        "properties": {
                            "item_name": {"type": "string", "minLength": 2, "maxLength": 100},
                            "quantity": {"type": "integer", "minimum": 1, "maximum": 20},
                            "note": {"type": "string", "maxLength": 160},
                        },
                    },
                    "description": "Danh sách món đặt trước (không bắt buộc).",
                },
            },
        },
    },
    {
        "name": "create_reservation",
        "skill": "reservation-guard",
        "description": (
            "Tạo đơn đặt bàn mới kèm món đặt trước tùy chọn trong SQLite. "
            "Tự tính tạm tính, kiểm tra món tồn tại và bật deposit_required khi từ 8 khách hoặc chọn phòng 'vip'."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["conversation_id", "date_time", "party_size", "area", "customer_name", "phone_number"],
            "properties": {
                "conversation_id": _CONVERSATION_ID,
                "date_time": {
                    "type": "string",
                    "minLength": 3,
                    "maxLength": 80,
                    "description": "Thời gian đặt bàn định dạng YYYY-MM-DD HH:mm (24h), ví dụ '2026-12-26 19:00'.",
                },
                "party_size": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 30,
                    "description": "Số lượng khách (từ 1 đến 30).",
                },
                "area": {
                    "type": "string",
                    "enum": BOOKABLE_AREAS,
                    "description": "Khu vực đặt bàn.",
                },
                "customer_name": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 80,
                    "description": "Tên khách hàng.",
                },
                "phone_number": {
                    "type": "string",
                    "pattern": r"^[0-9+\-\s]{8,20}$",
                    "description": "Số điện thoại liên hệ của khách, ví dụ '0909123456'.",
                },
                "preorders": {
                    "type": "array",
                    "maxItems": 15,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["item_name", "quantity"],
                        "properties": {
                            "item_name": {"type": "string", "minLength": 2, "maxLength": 100},
                            "quantity": {"type": "integer", "minimum": 1, "maximum": 20},
                            "note": {"type": "string", "maxLength": 160},
                        },
                    },
                    "description": "Danh sách món đặt trước (không bắt buộc).",
                },
            },
        },
    },
    {
        "name": "get_reservation",
        "skill": "reservation-guard",
        "description": "Tra cứu đơn đặt bàn trong SQLite theo reservation_id thuộc phiên hội thoại hiện tại.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["conversation_id", "reservation_id"],
            "properties": {
                "conversation_id": _CONVERSATION_ID,
                "reservation_id": _RESERVATION_ID,
            },
        },
    },
    {
        "name": "list_reservations",
        "skill": "reservation-guard",
        "description": (
            "Liệt kê các đơn đặt bàn thuộc phiên hiện tại (mới nhất trước) kèm trạng thái "
            "`confirmed` hoặc `cancelled`. Dùng khi khách quên mã đơn."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["conversation_id"],
            "properties": {
                "conversation_id": _CONVERSATION_ID,
            },
        },
    },
    {
        "name": "cancel_reservation",
        "skill": "reservation-guard",
        "description": (
            "Hủy một đơn đang ở trạng thái `confirmed`. Chỉ gọi sau khi khách xác nhận rõ ràng "
            "với `confirm=true`. Trả về chính sách hoàn hoặc bảo lưu tiền cọc."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["conversation_id", "reservation_id", "confirm"],
            "properties": {
                "conversation_id": _CONVERSATION_ID,
                "reservation_id": _RESERVATION_ID,
                "confirm": {
                    "type": "boolean",
                    "description": "Bắt buộc bằng true sau khi khách đã xác nhận đồng ý hủy đơn.",
                },
                "reason": {
                    "type": "string",
                    "maxLength": 200,
                    "description": "Lý do hủy đơn do khách cung cấp (không bắt buộc).",
                },
            },
        },
    },
    {
        "name": "get_conversation_history",
        "skill": "policy-grounding",
        "description": "Đọc các tin nhắn gần đây của phiên hội thoại hiện tại lưu trong SQLite.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["conversation_id"],
            "properties": {
                "conversation_id": _CONVERSATION_ID,
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 20,
                    "default": 6,
                },
            },
        },
    },
]

TOOL_MAP: dict[str, dict[str, Any]] = {t["name"]: t for t in TOOL_DEFINITIONS}


def error_payload(
    error_code: str,
    message: str,
    recovery_hint: str,
    invalid_fields: dict[str, str] | None = None,
    retryable: bool = True,
) -> dict[str, Any]:
    return {
        "is_error": True,
        "error_code": error_code,
        "message": message,
        "invalid_fields": invalid_fields or {},
        "recovery_hint": recovery_hint,
        "retryable": retryable,
    }


def _validate_value(val: Any, schema: dict[str, Any], path: str, invalid: dict[str, str]) -> None:
    expected = schema.get("type")
    if expected == "string":
        if not isinstance(val, str):
            invalid[path] = "Phải là chuỗi ký tự."
            return
        if "minLength" in schema and len(val.strip()) < schema["minLength"]:
            invalid[path] = f"Độ dài tối thiểu là {schema['minLength']} ký tự."
        if "maxLength" in schema and len(val) > schema["maxLength"]:
            invalid[path] = f"Độ dài tối đa là {schema['maxLength']} ký tự."
        if "enum" in schema and val not in schema["enum"]:
            invalid[path] = f"Giá trị phải thuộc {schema['enum']}."
        if "pattern" in schema and not re.match(schema["pattern"], val):
            invalid[path] = f"Không khớp định dạng `{schema['pattern']}`."
    elif expected == "integer":
        if not isinstance(val, int) or isinstance(val, bool):
            invalid[path] = "Phải là số nguyên."
            return
        if "minimum" in schema and val < schema["minimum"]:
            invalid[path] = f"Giá trị {val} nhỏ hơn mức tối thiểu {schema['minimum']}."
        if "maximum" in schema and val > schema["maximum"]:
            invalid[path] = f"Giá trị {val} vượt quá mức tối đa {schema['maximum']}."
    elif expected == "array":
        if not isinstance(val, list):
            invalid[path] = "Phải là danh sách."
            return
        if "maxItems" in schema and len(val) > schema["maxItems"]:
            invalid[path] = f"Danh sách vượt quá số phần tử tối đa {schema['maxItems']}."
        item_schema = schema.get("items")
        if item_schema:
            for idx, item in enumerate(val):
                _validate_value(item, item_schema, f"{path}[{idx}]", invalid)
    elif expected == "object":
        if not isinstance(val, dict):
            invalid[path] = "Phải là JSON object."
            return
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for k in val:
                if k not in props:
                    invalid[f"{path}.{k}"] = "Trường lạ không được schema cho phép."
        for rk in schema.get("required", []):
            if rk not in val or val[rk] is None:
                invalid[f"{path}.{rk}"] = "Thiếu trường bắt buộc."
        for k, v in val.items():
            if k in props and v is not None:
                _validate_value(v, props[k], f"{path}.{k}", invalid)


def validate_tool_input(tool_name: str, args: Any) -> dict[str, Any] | None:
    spec = TOOL_MAP.get(tool_name)
    if spec is None:
        return error_payload(
            "NOT_FOUND",
            f"Tool '{tool_name}' không tồn tại trong MCP server.",
            f"Chỉ gọi các tool hợp lệ: {', '.join(TOOL_MAP.keys())}.",
        )
    if not isinstance(args, dict):
        return error_payload(
            "INVALID_INPUT",
            "Tham số truyền vào tool phải là JSON object.",
            "Truyền tham số dạng JSON object đúng với inputSchema.",
        )

    invalid: dict[str, str] = {}
    _validate_value(args, spec["inputSchema"], "args", invalid)
    if invalid:
        clean_invalid = {k.removeprefix("args."): v for k, v in invalid.items()}
        return error_payload(
            "INVALID_INPUT",
            f"Tham số không hợp lệ cho tool '{tool_name}'.",
            "Sửa đúng các trường trong invalid_fields rồi thử lại.",
            invalid_fields=clean_invalid,
        )
    return None


def _as_openai_tool(tool: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "strict": True,
            "description": tool["description"],
            "parameters": tool["inputSchema"],
        },
    }


def _build_loader_tool(name: str, param: str, options: list[str], kind: str, folder: str, effect: str) -> dict[str, Any]:
    """Meta-tool cho phép LLM nạp hướng dẫn chi tiết từ `<folder>/` khi cần."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "strict": True,
            "description": f"Nạp hướng dẫn đầy đủ của {kind} từ thư mục `{folder}/` khi cần{effect}.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": [param],
                "properties": {
                    param: {
                        "type": "string",
                        "enum": options,
                        "description": f"Tên {kind} cần nạp từ danh sách cho phép.",
                    }
                },
            },
        },
    }


def build_delegate_tool(available_subagents: list[str]) -> dict[str, Any]:
    """Tool duy nhất của orchestrator dùng để giao việc cho subagent chuyên trách."""
    return {
        "type": "function",
        "function": {
            "name": "delegate_agent",
            "strict": True,
            "description": (
                "Giao nhiệm vụ cho một subagent chuyên trách. Subagent tự chạy vòng lặp LLM riêng, "
                "nạp skill thuộc phạm vi của nó, gọi MCP tool và trả về kết quả đã kiểm chứng."
            ),
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["agent_name", "task"],
                "properties": {
                    "agent_name": {
                        "type": "string",
                        "enum": available_subagents,
                        "description": "Tên subagent chuyên trách trong danh sách được cấp.",
                    },
                    "task": {
                        "type": "string",
                        "minLength": 2,
                        "maxLength": 1000,
                        "description": (
                            "Nhiệm vụ cụ thể cho subagent, kèm đầy đủ thông tin khách đã cung cấp "
                            "(ngày giờ, số khách, khu vực, tên, SĐT, mã đơn, món đặt trước, trạng thái xác nhận)."
                        ),
                    },
                },
            },
        },
    }


def to_openai_tools_for_skills(
    available_skills: list[str],
    active_skills: set[str],
    allowed_tools: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Trả về `load_skill` (cho các skill được phép) và các MCP tool đã được mở khóa."""
    tools: list[dict[str, Any]] = []
    if available_skills:
        effect = " và mở khóa các MCP tool thuộc skill đó cho lượt tiếp theo"
        tools.append(_build_loader_tool("load_skill", "skill_name", available_skills, "skill", "skills", effect))
    for t in TOOL_DEFINITIONS:
        if allowed_tools is not None:
            if t["name"] not in allowed_tools:
                continue
        elif t.get("skill") not in active_skills:
            continue
        tools.append(_as_openai_tool(t))
    return tools
