"""MCP tool schemas, validator đầu vào chặt chẽ và hợp đồng lỗi is_error tự sửa
cho Chatbot Đặt Bàn Nhà Hàng & Đặt Món Trước."""
from __future__ import annotations

import re
from typing import Any

BOOKABLE_AREAS = ["quiet", "garden", "vip"]
VALID_AREAS = [*BOOKABLE_AREAS, "any"]

_CONVERSATION_ID = {
    "type": "string",
    "pattern": r"^[a-zA-Z0-9_-]{4,64}$",
    "description": "ID cuộc hội thoại hiện tại; harness tự gán và giới hạn truy cập trong phiên này.",
}
_RESERVATION_ID = {
    "type": "string",
    "pattern": r"^RES-[A-Z0-9]{6,12}$",
    "description": "Mã đặt bàn dạng RES-XXXXXX, ví dụ 'RES-A1B2C3'.",
}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_restaurant_info",
        "skill": "searching-policies",
        "description": (
            "Tìm kiếm thông tin nhà hàng trong RAG/ChromaDB: giới thiệu quán, thực đơn tổng quan, "
            "bãi đậu ô tô và xe máy, khu vực ngồi gồm quiet, garden, vip, giờ mở cửa, địa chỉ, "
            "chính sách đặt cọc đoàn đông từ 8 khách và chính sách hủy/đổi bàn."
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
                    "description": "Câu truy vấn thông tin quán, ví dụ 'bãi đậu ô tô', 'đặt cọc đoàn đông'.",
                },
                "top_k": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 5,
                    "default": 3,
                    "description": "Số kết quả tối đa từ 1 đến 5.",
                },
            },
        },
    },
    {
        "name": "search_menu",
        "skill": "searching-menu",
        "description": (
            "Tìm kiếm thực đơn nhà hàng trong RAG/ChromaDB kèm giá, khẩu phần, "
            "thành phần nguyên liệu, chất gây dị ứng và tùy chọn độ cay hoặc ghi chú."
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
                    "description": "Tên món ăn hoặc tiêu chí lọc thực đơn.",
                },
                "top_k": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 6,
                    "default": 4,
                    "description": "Số món tối đa trả về từ 1 đến 6.",
                },
            },
        },
    },
    {
        "name": "check_table_availability",
        "skill": "booking-tables",
        "description": (
            "Kiểm tra bàn trống trong SQLite theo thời gian, số khách và khu vực "
            "'quiet', 'garden', 'vip' hoặc 'any'."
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
                    "description": "Thời gian đặt bàn theo định dạng YYYY-MM-DD HH:mm (24h), ví dụ '2026-12-26 19:00'.",
                },
                "party_size": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 30,
                    "description": "Số lượng khách từ 1 đến 30.",
                },
                "area": {
                    "type": "string",
                    "enum": VALID_AREAS,
                    "description": "Khu vực chỗ ngồi mong muốn.",
                },
            },
        },
    },
    {
        "name": "create_reservation",
        "skill": "booking-tables",
        "description": (
            "Tạo đơn đặt bàn nhà hàng kèm danh sách món đặt trước trong SQLite. "
            "Tự động tính tạm tính, kiểm tra chất gây dị ứng và gắn cờ deposit_required nếu đoàn từ 8 khách hoặc chọn phòng VIP."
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
                    "description": "Thời gian hẹn theo định dạng YYYY-MM-DD HH:mm (24h), ví dụ '2026-12-26 19:00'.",
                },
                "party_size": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 30,
                    "description": "Số khách từ 1 đến 30.",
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
                    "description": "Tên người đặt bàn.",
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
                    "description": "Danh sách món đặt trước, tùy chọn.",
                },
            },
        },
    },
    {
        "name": "get_reservation",
        "skill": "finding-reservations",
        "description": "Tra cứu thông tin đơn đặt bàn đã lưu trong SQLite theo reservation_id trong phiên hiện tại.",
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
        "skill": "finding-reservations",
        "description": (
            "Liệt kê các đơn đặt bàn của cuộc hội thoại hiện tại, mới nhất trước, kèm trạng thái "
            "`confirmed` hoặc `cancelled`. Dùng khi khách quên mã đặt bàn."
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
        "skill": "canceling-reservations",
        "description": (
            "Hủy một đơn đặt bàn đang `confirmed`. CHỈ gọi sau khi khách đã xác nhận rõ ràng "
            "với `confirm=true`. Trả về chính sách hoàn hoặc bảo lưu cọc."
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
                    "description": "Phải là true sau khi khách đã đồng ý hủy.",
                },
                "reason": {
                    "type": "string",
                    "maxLength": 200,
                    "description": "Lý do hủy khách nêu, tùy chọn.",
                },
            },
        },
    },
    {
        "name": "get_conversation_history",
        "skill": "reading-conversations",
        "description": "Đọc lịch sử tin nhắn gần nhất của cuộc hội thoại hiện tại từ SQLite.",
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
            invalid[path] = "Phải là chuỗi."
            return
        if "minLength" in schema and len(val.strip()) < schema["minLength"]:
            invalid[path] = f"Tối thiểu {schema['minLength']} ký tự."
        if "maxLength" in schema and len(val) > schema["maxLength"]:
            invalid[path] = f"Tối đa {schema['maxLength']} ký tự."
        if "enum" in schema and val not in schema["enum"]:
            invalid[path] = f"Phải thuộc {schema['enum']}."
        if "pattern" in schema and not re.match(schema["pattern"], val):
            invalid[path] = f"Không khớp pattern `{schema['pattern']}`."
    elif expected == "integer":
        if not isinstance(val, int) or isinstance(val, bool):
            invalid[path] = "Phải là số nguyên."
            return
        if "minimum" in schema and val < schema["minimum"]:
            invalid[path] = f"Giá trị {val} nhỏ hơn tối thiểu {schema['minimum']}."
        if "maximum" in schema and val > schema["maximum"]:
            invalid[path] = f"Giá trị {val} vượt quá tối đa {schema['maximum']}."
    elif expected == "array":
        if not isinstance(val, list):
            invalid[path] = "Phải là mảng."
            return
        if "maxItems" in schema and len(val) > schema["maxItems"]:
            invalid[path] = f"Số phần tử vượt quá tối đa {schema['maxItems']}."
        item_schema = schema.get("items")
        if item_schema:
            for idx, item in enumerate(val):
                _validate_value(item, item_schema, f"{path}[{idx}]", invalid)
    elif expected == "object":
        if not isinstance(val, dict):
            invalid[path] = "Phải là object JSON."
            return
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for k in val:
                if k not in props:
                    invalid[f"{path}.{k}"] = "Trường không được phép theo schema."
        for rk in schema.get("required", []):
            if rk not in val or val[rk] is None:
                invalid[f"{path}.{rk}"] = "Trường bắt buộc nhưng đang thiếu."
        for k, v in val.items():
            if k in props and v is not None:
                _validate_value(v, props[k], f"{path}.{k}", invalid)


def validate_tool_input(tool_name: str, args: Any) -> dict[str, Any] | None:
    spec = TOOL_MAP.get(tool_name)
    if spec is None:
        return error_payload(
            "NOT_FOUND",
            f"Tool '{tool_name}' không tồn tại trong Local MCP server.",
            f"Chỉ gọi các tool hợp lệ: {', '.join(TOOL_MAP.keys())}.",
        )
    if not isinstance(args, dict):
        return error_payload(
            "INVALID_INPUT",
            "Input của tool phải là một JSON object.",
            "Truyền tham số dạng object JSON khớp inputSchema.",
        )

    invalid: dict[str, str] = {}
    _validate_value(args, spec["inputSchema"], "args", invalid)
    if invalid:
        clean_invalid = {k.removeprefix("args."): v for k, v in invalid.items()}
        return error_payload(
            "INVALID_INPUT",
            f"Tham số gọi tool '{tool_name}' không hợp lệ.",
            "Sửa các trường trong invalid_fields rồi gọi lại.",
            invalid_fields=clean_invalid,
        )
    return None


def _as_openai_tool(tool: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "function",
        "function": {"name": tool["name"], "description": tool["description"], "parameters": tool["inputSchema"]},
    }


def _build_loader_tool(name: str, param: str, options: list[str], kind: str, folder: str, effect: str) -> dict[str, Any]:
    """Meta-tool để LLM nạp hướng dẫn của `kind` từ `harness/<folder>/` theo nhu cầu."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": f"Nạp hướng dẫn đầy đủ của một {kind} từ `harness/{folder}/` khi cần thiết{effect}.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": [param],
                "properties": {
                    param: {
                        "type": "string",
                        "enum": options,
                        "description": f"Tên {kind} cần nạp theo danh mục trong system prompt.",
                    }
                },
            },
        },
    }


def build_delegate_tool(available_subagents: list[str]) -> dict[str, Any]:
    """Tool duy nhất của orchestrator để giao việc cho một subagent có vòng lặp LLM riêng."""
    return {
        "type": "function",
        "function": {
            "name": "delegate_agent",
            "description": (
                "Giao một nhiệm vụ cho subagent chuyên trách. Subagent sẽ tự chạy vòng lặp LLM riêng, "
                "tự nạp các skill thuộc phạm vi của nó, gọi MCP tool và trả về kết quả đã kiểm chứng."
            ),
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["agent_name", "task"],
                "properties": {
                    "agent_name": {
                        "type": "string",
                        "enum": available_subagents,
                        "description": "Tên subagent chuyên trách theo danh mục trong system prompt.",
                    },
                    "task": {
                        "type": "string",
                        "minLength": 2,
                        "maxLength": 1000,
                        "description": (
                            "Nhiệm vụ cụ thể giao cho subagent kèm đầy đủ thông tin khách đã nêu "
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
) -> list[dict[str, Any]]:
    """Trả `load_skill` (cho các skill được phép của subagent) và các MCP tool đã mở khóa bởi `active_skills`."""
    tools: list[dict[str, Any]] = []
    if available_skills:
        effect = " và tự động mở khóa các MCP tools thuộc skill đó cho lượt tiếp theo"
        tools.append(_build_loader_tool("load_skill", "skill_name", available_skills, "skill", "skills", effect))
    tools.extend(_as_openai_tool(t) for t in TOOL_DEFINITIONS if t.get("skill") in active_skills)
    return tools
