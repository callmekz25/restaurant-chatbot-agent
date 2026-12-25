"""MCP tool schemas, strict input validation, and `is_error` recovery payloads
for the Restaurant Booking & Pre-Order Bot."""
from __future__ import annotations

import re
from typing import Any

BOOKABLE_AREAS = ["quiet", "garden", "vip"]
VALID_AREAS = [*BOOKABLE_AREAS, "any"]

_CONVERSATION_ID = {
    "type": "string",
    "pattern": r"^[a-zA-Z0-9_-]{4,64}$",
    "description": "Current conversation ID; enforced by the harness to restrict access to this session.",
}
_RESERVATION_ID = {
    "type": "string",
    "pattern": r"^RES-[A-Z0-9]{6,12}$",
    "description": "Reservation ID formatted as RES-XXXXXX, e.g., 'RES-A1B2C3'.",
}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "name": "search_restaurant_info",
        "skill": "searching-policies",
        "description": (
            "Search restaurant info in RAG/ChromaDB: overview, menu summary, car/motorbike parking, "
            "seating areas (quiet, garden, vip), opening hours, address, deposit policy for 8+ guests, "
            "and cancellation/change policies."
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
                    "description": "Restaurant info query, e.g. 'parking' or 'group deposit policy'.",
                },
                "top_k": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 5,
                    "default": 3,
                    "description": "Maximum results to return (1 to 5).",
                },
            },
        },
    },
    {
        "name": "search_menu",
        "skill": "searching-menu",
        "description": (
            "Search the restaurant menu in RAG/ChromaDB with prices, servings, ingredients, "
            "dietary info, spice levels, and customization options."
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
                    "description": "Dish name or menu filter query.",
                },
                "top_k": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 6,
                    "default": 4,
                    "description": "Maximum dishes to return (1 to 6).",
                },
            },
        },
    },
    {
        "name": "check_table_availability",
        "skill": "booking-tables",
        "description": (
            "Check table availability in SQLite by date/time, party size, and seating area "
            "('quiet', 'garden', 'vip', or 'any')."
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
                    "description": "Reservation time in YYYY-MM-DD HH:mm (24h) format, e.g. '2026-12-26 19:00'.",
                },
                "party_size": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 30,
                    "description": "Number of guests (1 to 30).",
                },
                "area": {
                    "type": "string",
                    "enum": VALID_AREAS,
                    "description": "Preferred seating area.",
                },
            },
        },
    },
    {
        "name": "create_reservation",
        "skill": "booking-tables",
        "description": (
            "Create a restaurant reservation with optional pre-ordered dishes in SQLite. "
            "Computes subtotal, checks dish availability, and sets deposit_required when party_size >= 8 or area is 'vip'."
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
                    "description": "Reservation time in YYYY-MM-DD HH:mm (24h) format, e.g. '2026-12-26 19:00'.",
                },
                "party_size": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 30,
                    "description": "Number of guests (1 to 30).",
                },
                "area": {
                    "type": "string",
                    "enum": BOOKABLE_AREAS,
                    "description": "Booking seating area.",
                },
                "customer_name": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 80,
                    "description": "Customer full name.",
                },
                "phone_number": {
                    "type": "string",
                    "pattern": r"^[0-9+\-\s]{8,20}$",
                    "description": "Customer contact phone number, e.g. '0909123456'.",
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
                    "description": "Optional list of pre-ordered dishes.",
                },
            },
        },
    },
    {
        "name": "get_reservation",
        "skill": "finding-reservations",
        "description": "Look up a reservation stored in SQLite by reservation_id within the current session.",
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
            "List reservations belonging to the current conversation (newest first) with status "
            "`confirmed` or `cancelled`. Useful when the customer forgot the reservation code."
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
            "Cancel a `confirmed` reservation. Call only after explicit customer confirmation "
            "with `confirm=true`. Returns the deposit refund/retention policy."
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
                    "description": "Must be true after the customer explicitly confirms cancellation.",
                },
                "reason": {
                    "type": "string",
                    "maxLength": 200,
                    "description": "Optional cancellation reason given by the customer.",
                },
            },
        },
    },
    {
        "name": "get_conversation_history",
        "skill": "reading-conversations",
        "description": "Read recent messages from the current conversation stored in SQLite.",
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
            invalid[path] = "Must be a string."
            return
        if "minLength" in schema and len(val.strip()) < schema["minLength"]:
            invalid[path] = f"Minimum length is {schema['minLength']} characters."
        if "maxLength" in schema and len(val) > schema["maxLength"]:
            invalid[path] = f"Maximum length is {schema['maxLength']} characters."
        if "enum" in schema and val not in schema["enum"]:
            invalid[path] = f"Must be one of {schema['enum']}."
        if "pattern" in schema and not re.match(schema["pattern"], val):
            invalid[path] = f"Does not match pattern `{schema['pattern']}`."
    elif expected == "integer":
        if not isinstance(val, int) or isinstance(val, bool):
            invalid[path] = "Must be an integer."
            return
        if "minimum" in schema and val < schema["minimum"]:
            invalid[path] = f"Value {val} is below minimum {schema['minimum']}."
        if "maximum" in schema and val > schema["maximum"]:
            invalid[path] = f"Value {val} exceeds maximum {schema['maximum']}."
    elif expected == "array":
        if not isinstance(val, list):
            invalid[path] = "Must be an array."
            return
        if "maxItems" in schema and len(val) > schema["maxItems"]:
            invalid[path] = f"Array exceeds maximum length of {schema['maxItems']}."
        item_schema = schema.get("items")
        if item_schema:
            for idx, item in enumerate(val):
                _validate_value(item, item_schema, f"{path}[{idx}]", invalid)
    elif expected == "object":
        if not isinstance(val, dict):
            invalid[path] = "Must be a JSON object."
            return
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for k in val:
                if k not in props:
                    invalid[f"{path}.{k}"] = "Unexpected field not allowed by schema."
        for rk in schema.get("required", []):
            if rk not in val or val[rk] is None:
                invalid[f"{path}.{rk}"] = "Required field is missing."
        for k, v in val.items():
            if k in props and v is not None:
                _validate_value(v, props[k], f"{path}.{k}", invalid)


def validate_tool_input(tool_name: str, args: Any) -> dict[str, Any] | None:
    spec = TOOL_MAP.get(tool_name)
    if spec is None:
        return error_payload(
            "NOT_FOUND",
            f"Tool '{tool_name}' does not exist in the local MCP server.",
            f"Call only valid tools: {', '.join(TOOL_MAP.keys())}.",
        )
    if not isinstance(args, dict):
        return error_payload(
            "INVALID_INPUT",
            "Tool input must be a JSON object.",
            "Pass arguments as a JSON object matching inputSchema.",
        )

    invalid: dict[str, str] = {}
    _validate_value(args, spec["inputSchema"], "args", invalid)
    if invalid:
        clean_invalid = {k.removeprefix("args."): v for k, v in invalid.items()}
        return error_payload(
            "INVALID_INPUT",
            f"Invalid arguments for tool '{tool_name}'.",
            "Fix the fields listed in invalid_fields and retry.",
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
    """Meta-tool allowing the LLM to load full instructions for a `kind` from `harness/<folder>/` on demand."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "strict": True,
            "description": f"Load full instructions for a {kind} from `harness/{folder}/` when needed{effect}.",
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": [param],
                "properties": {
                    param: {
                        "type": "string",
                        "enum": options,
                        "description": f"Name of the {kind} to load from the catalog.",
                    }
                },
            },
        },
    }


def build_delegate_tool(available_subagents: list[str]) -> dict[str, Any]:
    """Single orchestrator tool used to delegate work to a specialist subagent with its own LLM loop."""
    return {
        "type": "function",
        "function": {
            "name": "delegate_agent",
            "strict": True,
            "description": (
                "Delegate a task to a specialist subagent. The subagent runs its own LLM loop, "
                "loads skills within its scope, calls MCP tools, and returns verified results."
            ),
            "parameters": {
                "type": "object",
                "additionalProperties": False,
                "required": ["agent_name", "task"],
                "properties": {
                    "agent_name": {
                        "type": "string",
                        "enum": available_subagents,
                        "description": "Name of the specialist subagent from the system prompt catalog.",
                    },
                    "task": {
                        "type": "string",
                        "minLength": 2,
                        "maxLength": 1000,
                        "description": (
                            "Specific task for the subagent including all customer-provided facts "
                            "(date/time, party size, area, name, phone, reservation ID, pre-orders, confirmation state)."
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
    """Return `load_skill` (for allowed skills) and MCP tools unlocked by `active_skills` and `allowed_tools`."""
    tools: list[dict[str, Any]] = []
    if available_skills:
        effect = " and unlock the MCP tools owned by that skill for the next turn"
        tools.append(_build_loader_tool("load_skill", "skill_name", available_skills, "skill", "skills", effect))
    for t in TOOL_DEFINITIONS:
        if t.get("skill") not in active_skills:
            continue
        if allowed_tools is not None and t["name"] not in allowed_tools:
            continue
        tools.append(_as_openai_tool(t))
    return tools
