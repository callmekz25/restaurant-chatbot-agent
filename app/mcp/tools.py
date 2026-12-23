"""Local MCP tool handlers cho Chatbot Đặt Bàn, Đặt Món Trước, Thực đơn & Thông tin quán.

Mỗi tool là một hàm `_tool_<tên>(args) -> dict` tự đăng ký trong `_HANDLERS`;
`call_mcp_tool` chỉ kiểm tra dữ liệu đầu vào, điều phối và bắt lỗi chung.
"""
from __future__ import annotations

from collections.abc import Callable
from typing import Any

from app.mcp.schemas import TOOL_MAP, error_payload, validate_tool_input
from app.repositories import conversation_repo as repo
from app.services.rag_service import get_rag_service

ToolResult = dict[str, Any]

HOTLINE = "0909-123-456"
DEPOSIT_NOTE = "Đoàn >= 8 khách hoặc Phòng VIP: cần đặt cọc 30% (tối thiểu 500.000đ)."
NO_DEPOSIT_NOTE = "Nhóm 1–7 khách không phải VIP: KHÔNG cần đặt cọc."


def _ok(**data: Any) -> ToolResult:
    return {"is_error": False, **data}


def _deposit_note(deposit_required: bool) -> str:
    return DEPOSIT_NOTE if deposit_required else NO_DEPOSIT_NOTE


def _own_reservation(args: dict[str, Any]) -> tuple[dict[str, Any] | None, ToolResult | None]:
    """Trả `(đơn, None)` nếu đơn thuộc phiên hiện tại, ngược lại `(None, NOT_FOUND)`.

    Đơn của phiên khác trả cùng lỗi với mã không tồn tại để tránh lộ thông tin và dò mã.
    """
    res_id = str(args["reservation_id"])
    item = repo.get_reservation(res_id)
    if item is None or item["conversation_id"] != args["conversation_id"]:
        return None, error_payload(
            "NOT_FOUND",
            f"Không tìm thấy đơn đặt bàn '{res_id}' trong phiên này.",
            "Kiểm tra lại mã RES-XXXXXX hoặc dùng list_reservations. Đơn ở phiên khác cần liên hệ hotline.",
            retryable=False,
        )
    return item, None


def _require_active_and_confirmed(args: dict[str, Any], verb: str) -> tuple[dict[str, Any] | None, ToolResult | None]:
    """Điều kiện chung của hủy và sửa: khách đã xác nhận, đúng chủ đơn và đang ở trạng thái `confirmed`."""
    if args.get("confirm") is not True:
        return None, error_payload(
            "CONFIRMATION_REQUIRED",
            f"Khách chưa xác nhận {verb} đơn.",
            "Tóm tắt cho khách, hỏi xác nhận rồi gọi lại với confirm=true.",
            invalid_fields={"confirm": "Phải là true sau khi khách đồng ý rõ ràng."},
        )
    item, err = _own_reservation(args)
    if err:
        return None, err
    if item["status"] != "confirmed":
        return None, error_payload(
            "INVALID_STATE",
            f"Đơn '{item['reservation_id']}' đang ở trạng thái '{item['status']}', không thể {verb}.",
            "Thông báo trạng thái hiện tại cho khách và đề nghị tạo đơn mới nếu cần.",
            retryable=False,
        )
    return item, None


def _enrich_preorders(preorders: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int, set[str]]:
    """Khớp từng món đặt trước với thực đơn để gắn đơn giá, tạm tính và chất gây dị ứng."""
    rag = get_rag_service()
    enriched: list[dict[str, Any]] = []
    total_vnd = 0
    allergens: set[str] = set()
    for p in preorders:
        qty, name, note = int(p["quantity"]), str(p["item_name"]), str(p.get("note", ""))
        matched = rag.match_menu_item(name)
        if matched is None:
            enriched.append(
                {
                    "item_id": None,
                    "item_name": name,
                    "quantity": qty,
                    "unit_price_vnd": 0,
                    "subtotal_vnd": 0,
                    "allergens": [],
                    "note": f"{note} (chưa có trong thực đơn, nhân viên sẽ xác nhận)".strip(),
                }
            )
            continue
        price = int(matched.get("price_vnd", 0))
        total_vnd += price * qty
        allergens.update(matched.get("allergens", []))
        enriched.append(
            {
                "item_id": matched["item_id"],
                "item_name": matched["name"],
                "quantity": qty,
                "unit_price_vnd": price,
                "subtotal_vnd": price * qty,
                "allergens": matched.get("allergens", []),
                "note": note,
            }
        )
    return enriched, total_vnd, allergens


# ── Tool handlers ────────────────────────────────────────────────────────────


def _tool_search_restaurant_info(args: dict[str, Any]) -> ToolResult:
    rag = get_rag_service()
    query = str(args["query"])
    docs = rag.search_info(query, top_k=int(args.get("top_k", 3)))
    if not docs:
        return error_payload(
            "NOT_FOUND",
            f"Không tìm thấy thông tin quán khớp với '{query}'.",
            "Thử từ khóa như 'bãi đậu ô tô', 'khu yên tĩnh', 'đặt cọc', 'giờ mở cửa', 'nhà hàng bán gì'.",
        )
    return _ok(backend=rag.backend_name, count=len(docs), results=docs)


def _tool_search_menu(args: dict[str, Any]) -> ToolResult:
    rag = get_rag_service()
    query = str(args["query"])
    items = rag.search_menu(query, top_k=int(args.get("top_k", 4)))
    if not items:
        return error_payload(
            "NOT_FOUND",
            f"Không tìm thấy món ăn khớp với '{query}'.",
            "Thử tên món như 'lẩu thái', 'lẩu nấm chay', 'gỏi cuốn', 'cá lóc nướng'.",
        )
    return _ok(backend=rag.backend_name, count=len(items), items=items)


def _tool_check_table_availability(args: dict[str, Any]) -> ToolResult:
    return _ok(**repo.check_availability(str(args["date_time"]), int(args["party_size"]), str(args["area"])))


def _tool_create_reservation(args: dict[str, Any]) -> ToolResult:
    preorders, total_vnd, allergens = _enrich_preorders(args.get("preorders") or [])
    saved = repo.create_reservation(
        conversation_id=str(args["conversation_id"]),
        customer_name=str(args.get("customer_name") or "Khách hàng"),
        date_time=str(args["date_time"]),
        party_size=int(args["party_size"]),
        area=str(args["area"]),
        preorders=preorders,
        estimated_total_vnd=total_vnd,
    )
    return _ok(
        reservation=saved,
        allergens_warning=sorted(allergens),
        deposit_policy_note=_deposit_note(saved["deposit_required"]),
    )


def _tool_get_reservation(args: dict[str, Any]) -> ToolResult:
    item, err = _own_reservation(args)
    return err or _ok(reservation=item)


def _tool_list_reservations(args: dict[str, Any]) -> ToolResult:
    items = repo.list_reservations(str(args["conversation_id"]))
    return _ok(count=len(items), reservations=items)


def _tool_cancel_reservation(args: dict[str, Any]) -> ToolResult:
    item, err = _require_active_and_confirmed(args, "hủy")
    if err:
        return err
    cancelled = repo.cancel_reservation(item["reservation_id"], str(args.get("reason") or ""))
    refund_note = (
        f"Hủy trước giờ hẹn từ 4 tiếng: hoàn hoặc bảo lưu 100% tiền cọc. "
        f"Hủy muộn hơn: nhân viên sẽ hỗ trợ qua hotline {HOTLINE}."
        if item["deposit_required"]
        else "Đơn không có đặt cọc nên không phát sinh hoàn tiền."
    )
    return _ok(reservation=cancelled, refund_policy_note=refund_note)


def _tool_update_reservation(args: dict[str, Any]) -> ToolResult:
    item, err = _require_active_and_confirmed(args, "sửa")
    if err:
        return err
    changes = {k: args[k] for k in ("date_time", "party_size", "area") if args.get(k) is not None}
    if not changes:
        return error_payload(
            "INVALID_INPUT",
            "Không có trường nào để thay đổi.",
            "Truyền ít nhất một trong date_time, party_size, area.",
            invalid_fields={"date_time": "Cần ít nhất một trường thay đổi."},
        )
    new = {**{k: item[k] for k in ("date_time", "party_size", "area")}, **changes}
    if new["date_time"] != item["date_time"] or new["area"] != item["area"]:
        if not repo.check_availability(**new)["available"]:
            return error_payload(
                "NO_AVAILABILITY",
                f"Không còn bàn khu '{new['area']}' lúc '{new['date_time']}'.",
                "Gọi check_table_availability với area='any' hoặc đề xuất khung giờ khác.",
                retryable=False,
            )
    updated = repo.update_reservation(item["reservation_id"], **changes)
    return _ok(
        reservation=updated,
        previous={k: item[k] for k in ("date_time", "party_size", "area", "deposit_required")},
        deposit_policy_note=_deposit_note(updated["deposit_required"]),
    )


def _tool_get_conversation_history(args: dict[str, Any]) -> ToolResult:
    conv_id = str(args["conversation_id"])
    if not repo.conversation_exists(conv_id):
        return error_payload(
            "NOT_FOUND",
            f"Không tìm thấy conversation_id '{conv_id}'.",
            "Dùng conversation_id của phiên hiện tại.",
        )
    msgs = repo.get_messages(conv_id, limit=int(args.get("limit", 6)))
    return _ok(
        conversation_id=conv_id,
        count=len(msgs),
        messages=[{"role": m["role"], "content": m["content"][:800]} for m in msgs],
    )


_HANDLERS: dict[str, Callable[[dict[str, Any]], ToolResult]] = {
    name.removeprefix("_tool_"): fn for name, fn in globals().items() if name.startswith("_tool_")
}


def call_mcp_tool(tool_name: str, args: dict[str, Any]) -> ToolResult:
    validation_err = validate_tool_input(tool_name, args)
    if validation_err is not None:
        return validation_err

    handler = _HANDLERS.get(tool_name)
    if handler is None:
        return error_payload(
            "INTERNAL_ERROR",
            f"Tool '{tool_name}' chưa có handler.",
            f"Chỉ gọi các tool hợp lệ: {', '.join(TOOL_MAP)}.",
            retryable=False,
        )
    try:
        return handler(args)
    except Exception as exc:
        return error_payload(
            "INTERNAL_ERROR",
            f"Lỗi khi thực thi tool '{tool_name}': {type(exc).__name__}: {exc}",
            "Kiểm tra tham số hoặc thử lại.",
            retryable=True,
        )
