"""Schema công cụ MCP, kiểm tra đầu vào chặt chẽ và thông báo lỗi phục hồi cho trợ lý đặt bàn nhà hàng."""
from __future__ import annotations

import re
from typing import Any

BOOKABLE_AREAS = ["quiet", "garden", "vip"]
VALID_AREAS = [*BOOKABLE_AREAS, "any"]
MEMORY_KEYS = [
    "dietary_preference",
    "spice_level",
    "avoid_ingredients",
    "preferred_area",
    "preferred_party_size",
    "favorite_items",
    "customer_name",
    "phone_number",
    "gender",
    "dining_notes",
]
_OWNER_ID = {
    "type": "string",
    "pattern": r"^[a-zA-Z0-9_-]{4,64}$",
    "description": "Định danh người dùng (rb_owner_id); hệ thống tự ghim ở phía server để cô lập dữ liệu.",
}

_CONVERSATION_ID = {
    "type": "string",
    "pattern": r"^[a-zA-Z0-9_-]{4,64}$",
    "description": "Mã phiên hội thoại hiện tại; hệ thống tự ép ở phía server để giới hạn phạm vi phiên.",
}
_RESERVATION_ID = {
    "type": "string",
    "minLength": 1,
    "maxLength": 64,
    "pattern": r"^[a-zA-Z0-9_-]{1,64}$",
    "description": "Mã đơn đặt bàn do khách cung cấp (truyền nguyên văn để tra cứu; không tự sửa hay đoán mã).",
}
_IDEMPOTENCY_KEY = {
    "type": ["string", "null"],
    "minLength": 4,
    "maxLength": 80,
    "pattern": r"^[a-zA-Z0-9_.:-]{4,80}$",
    "description": "Khóa chống lặp tác dụng phụ khi retry (không bắt buộc).",
}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_restaurant_info",
        "permission": "read",
        "description": "Tra cứu thông tin và chính sách nhà hàng (giờ mở cửa, địa chỉ, hotline, bãi xe, khu ngồi, đặt cọc, giữ/hủy/đổi bàn).",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["query", "top_k"],
            "properties": {
                "query": {
                    "type": "string",
                    "minLength": 2,
                    "maxLength": 300,
                    "description": "Từ khóa thông tin nhà hàng cần tra cứu, ví dụ 'bãi đậu ô tô' hoặc 'đặt cọc đoàn đông'.",
                },
                "top_k": {
                    "type": ["integer", "null"],
                    "minimum": 1,
                    "maximum": 5,
                    "description": "Số kết quả tối đa trả về (từ 1 đến 5, mặc định 3).",
                },
            },
        },
    },
    {
        "name": "search_menu",
        "permission": "read",
        "description": "Tra cứu thực đơn gồm giá tiền, khẩu phần, thành phần định lượng, món chay, độ cay và tùy chọn điều chỉnh.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["query", "top_k"],
            "properties": {
                "query": {
                    "type": "string",
                    "minLength": 2,
                    "maxLength": 300,
                    "description": "Tên món ăn hoặc từ khóa lọc thực đơn.",
                },
                "top_k": {
                    "type": ["integer", "null"],
                    "minimum": 1,
                    "maximum": 4,
                    "description": "Số món tối đa trả về (từ 1 đến 4, mặc định 4).",
                },
            },
        },
    },
    {
        "name": "check_table_availability",
        "permission": "read",
        "description": "Kiểm tra bàn trống trong SQLite theo ngày giờ (10:00–22:30), số khách và khu vực ngồi.",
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
        "permission": "read",
        "description": "Tính tạm tính món đặt trước, phụ thu VIP (300k, miễn từ 3tr), tổng tiền và số tiền đặt cọc 30% (tối thiểu 500k).",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["party_size", "area", "preorders", "customer_name", "phone_number"],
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
                    "type": ["array", "null"],
                    "maxItems": 15,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["item_name", "quantity", "note"],
                        "properties": {
                            "item_name": {
                                "type": "string",
                                "minLength": 2,
                                "maxLength": 100,
                                "description": "Tên món ăn trong thực đơn (2–100 ký tự).",
                            },
                            "quantity": {
                                "type": "integer",
                                "minimum": 1,
                                "maximum": 20,
                                "description": "Số lượng phần ăn (từ 1 đến 20).",
                            },
                            "note": {
                                "type": ["string", "null"],
                                "maxLength": 160,
                                "description": "Ghi chú chế biến cho món (tối đa 160 ký tự, không bắt buộc).",
                            },
                        },
                    },
                    "description": "Danh sách món đặt trước (không bắt buộc).",
                },
                "customer_name": {
                    "type": ["string", "null"],
                    "minLength": 1,
                    "maxLength": 100,
                    "description": "Tên khách hàng nếu khách đã cung cấp (truyền null nếu chưa có).",
                },
                "phone_number": {
                    "type": ["string", "null"],
                    "minLength": 8,
                    "maxLength": 20,
                    "description": "Số điện thoại khách hàng nếu khách đã cung cấp (truyền null nếu chưa có).",
                },
            },
        },
    },
    {
        "name": "create_reservation",
        "permission": "write",
        "description": "Tạo đơn đặt bàn mới kèm món đặt trước trong SQLite. BẮT BUỘC kiểm tra bàn trống, tính chi phí và có xác nhận của khách.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": [
                "conversation_id",
                "date_time",
                "party_size",
                "area",
                "customer_name",
                "phone_number",
                "preorders",
                "confirm",
                "idempotency_key",
            ],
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
                    "type": ["array", "null"],
                    "maxItems": 15,
                    "items": {
                        "type": "object",
                        "additionalProperties": False,
                        "required": ["item_name", "quantity", "note"],
                        "properties": {
                            "item_name": {
                                "type": "string",
                                "minLength": 2,
                                "maxLength": 100,
                                "description": "Tên món ăn trong thực đơn (2–100 ký tự).",
                            },
                            "quantity": {
                                "type": "integer",
                                "minimum": 1,
                                "maximum": 20,
                                "description": "Số lượng phần ăn (từ 1 đến 20).",
                            },
                            "note": {
                                "type": ["string", "null"],
                                "maxLength": 160,
                                "description": "Ghi chú chế biến cho món (tối đa 160 ký tự, không bắt buộc).",
                            },
                        },
                    },
                    "description": "Danh sách món đặt trước (không bắt buộc).",
                },
                "confirm": {
                    "type": "boolean",
                    "description": "Bắt buộc bằng true sau khi khách đã xác nhận rõ ràng thông tin đặt bàn và đặt cọc (nếu có).",
                },
                "idempotency_key": _IDEMPOTENCY_KEY,
            },
        },
    },
    {
        "name": "get_reservation",
        "permission": "read",
        "description": "Tra cứu chi tiết đơn đặt bàn trong phiên hiện tại theo mã RES-XXXXXX.",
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
        "permission": "read",
        "description": (
            "Liệt kê các đơn đặt bàn của phiên hiện tại (mới nhất trước). "
            "Khi truyền phone_number, hệ thống lọc các đơn khớp SĐT thuộc cùng khách hàng (owner_id)."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["conversation_id", "phone_number"],
            "properties": {
                "conversation_id": _CONVERSATION_ID,
                "phone_number": {
                    "type": ["string", "null"],
                    "minLength": 8,
                    "maxLength": 20,
                    "description": "Số điện thoại khách dùng khi đặt bàn (truyền null nếu chỉ xem đơn trong phiên hiện tại).",
                },
            },
        },
    },
    {
        "name": "cancel_reservation",
        "permission": "write",
        "description": "Hủy đơn đang ở trạng thái confirmed và trả chính sách hoàn/bảo lưu cọc. BẮT BUỘC khách xác nhận với confirm=true.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["conversation_id", "reservation_id", "confirm", "reason", "idempotency_key"],
            "properties": {
                "conversation_id": _CONVERSATION_ID,
                "reservation_id": _RESERVATION_ID,
                "confirm": {
                    "type": "boolean",
                    "description": "Bắt buộc bằng true sau khi khách đã xác nhận đồng ý hủy đơn.",
                },
                "reason": {
                    "type": ["string", "null"],
                    "maxLength": 200,
                    "description": "Lý do hủy đơn do khách cung cấp (không bắt buộc).",
                },
                "idempotency_key": _IDEMPOTENCY_KEY,
            },
        },
    },
    {
        "name": "get_conversation_history",
        "permission": "read",
        "description": "Đọc các tin nhắn gần đây của phiên hội thoại hiện tại lưu trong SQLite.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["conversation_id", "limit"],
            "properties": {
                "conversation_id": _CONVERSATION_ID,
                "limit": {
                    "type": ["integer", "null"],
                    "minimum": 1,
                    "maximum": 20,
                    "description": "Số tin nhắn gần nhất cần lấy (từ 1 đến 20, mặc định 6).",
                },
            },
        },
    },
    {
        "name": "get_user_memory",
        "permission": "read",
        "description": "Đọc sở thích cá nhân hoá dài hạn của khách hàng hiện tại (kèm source và updated_at) xuyên nhiều cuộc chat.",
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["owner_id", "keys"],
            "properties": {
                "owner_id": _OWNER_ID,
                "keys": {
                    "type": ["array", "null"],
                    "items": {"type": "string", "enum": MEMORY_KEYS},
                    "description": "Danh sách khóa cần lọc (truyền null để đọc toàn bộ sở thích của khách).",
                },
            },
        },
    },
    {
        "name": "save_user_memory",
        "permission": "memory",
        "description": (
            "Lưu hoặc cập nhật (ghi đè) sở thích cá nhân hoá dài hạn do khách nói rõ "
            "(cấm lưu mật khẩu, token, cookie, API key hoặc dữ liệu đơn đặt bàn)."
        ),
        "inputSchema": {
            "type": "object",
            "additionalProperties": False,
            "required": ["owner_id", "key", "value", "source"],
            "properties": {
                "owner_id": _OWNER_ID,
                "key": {
                    "type": "string",
                    "enum": MEMORY_KEYS,
                    "description": "Khóa sở thích cố định để đảm bảo ghi đè đúng bản ghi.",
                },
                "value": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 300,
                    "description": "Giá trị sở thích ngắn gọn do khách cung cấp.",
                },
                "source": {
                    "type": ["string", "null"],
                    "maxLength": 100,
                    "description": "Nguồn ghi nhận; hệ thống tự ghim theo conversation hiện tại.",
                },
            },
        },
    },
]

TOOL_MAP: dict[str, dict[str, Any]] = {t["name"]: t for t in TOOL_DEFINITIONS}
TOOL_PERMISSION_MAP: dict[str, str] = {t["name"]: t["permission"] for t in TOOL_DEFINITIONS}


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


def _allows_null(schema: dict[str, Any]) -> bool:
    t = schema.get("type")
    return t == "null" or (isinstance(t, list) and "null" in t)


def _validate_value(val: Any, schema: dict[str, Any], path: str, invalid: dict[str, str]) -> None:
    raw_type = schema.get("type")
    expected = next((t for t in raw_type if t != "null"), None) if isinstance(raw_type, list) else raw_type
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
    elif expected == "boolean":
        if not isinstance(val, bool):
            invalid[path] = "Phải là giá trị boolean (true/false)."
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
            if _allows_null(props.get(rk, {})):
                continue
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
            "description": f"Nạp hướng dẫn {kind} từ thư mục `{folder}/`{effect}.",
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
            "description": "Giao nhiệm vụ cho subagent chuyên trách kèm đầy đủ thông tin khách đã cung cấp và trạng thái xác nhận.",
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


def build_read_skill_resource_tool(
    available_skills: list[str],
    available_paths: list[str] | None = None,
) -> dict[str, Any]:
    """Meta-tool Tầng 3 cho phép subagent đọc file `references/` hoặc `assets/` của skill đã nạp."""
    path_schema: dict[str, Any] = {
        "type": "string",
        "description": "Đường dẫn tương đối bên trong `references/` hoặc `assets/` (vd: references/deposit-and-safety.md).",
    }
    if available_paths:
        path_schema["enum"] = available_paths
    else:
        path_schema["minLength"] = 3
        path_schema["maxLength"] = 200
    return {
        "type": "function",
        "function": {
            "name": "read_skill_resource",
            "strict": True,
            "description": (
                "Đọc tài liệu tham chiếu hoặc mẫu trả lời (Tầng 3) trong `references/` hoặc `assets/` "
                "của một skill đã nạp khi thực sự cần chi tiết hoặc template."
            ),
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["skill_name", "path"],
                "properties": {
                    "skill_name": {
                        "type": "string",
                        "enum": available_skills,
                        "description": "Tên skill đã nạp chứa tài nguyên cần đọc.",
                    },
                    "path": path_schema,
                },
            },
        },
    }


def to_openai_tools_for_skills(
    available_skills: list[str],
    active_skills: set[str],
    allowed_tools: set[str] | None = None,
    available_resources: dict[str, list[str]] | None = None,
) -> list[dict[str, Any]]:
    """Trả về `load_skill`, `read_skill_resource` (khi skill đã nạp có tài nguyên Tầng 3) và các MCP tool đã mở khóa."""
    tools: list[dict[str, Any]] = []
    if available_skills:
        effect = " và mở khóa các MCP tool thuộc skill đó cho lượt tiếp theo"
        tools.append(_build_loader_tool("load_skill", "skill_name", available_skills, "skill", "skills", effect))
    if available_resources and active_skills:
        loaded_with_res = [s for s in available_skills if s in active_skills and available_resources.get(s)]
        if loaded_with_res:
            paths = list(dict.fromkeys(p for s in loaded_with_res for p in available_resources.get(s, [])))
            tools.append(build_read_skill_resource_tool(loaded_with_res, paths))
    for t in TOOL_DEFINITIONS:
        if allowed_tools is None or t["name"] not in allowed_tools:
            continue
        tools.append(_as_openai_tool(t))
    return tools
