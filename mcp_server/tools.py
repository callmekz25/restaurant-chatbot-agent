"""Local MCP tool handlers cho Chatbot Đặt Bàn, Đặt Món Trước, Thực đơn & Thông tin quán.

Mỗi tool là một hàm `_tool_<tên>(args) -> dict` tự đăng ký trong `_HANDLERS`;
`call_mcp_tool` chỉ kiểm tra dữ liệu đầu vào, điều phối và bắt lỗi chung.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
from typing import Any

from mcp_server.schemas import TOOL_MAP, TOOL_PERMISSION_MAP, error_payload, validate_tool_input
from app.repositories import conversation_repo, memory_repo, reservation_repo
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
    """Trả `(đơn, None)` nếu đơn thuộc phiên hiện tại hoặc cùng `owner_id`, ngược lại `(None, NOT_FOUND)`.

    Đơn của người dùng khác trả cùng lỗi với mã không tồn tại để tránh lộ thông tin và dò mã.
    """
    res_id = str(args["reservation_id"])
    conv_id = str(args["conversation_id"])
    item = reservation_repo.get_reservation(res_id)
    same_conv = item is not None and item["conversation_id"] == conv_id
    conv_owner = (conversation_repo.get_conversation_owner(conv_id) or "").strip() if item is not None and not same_conv else ""
    res_owner = (reservation_repo.get_reservation_owner(res_id) or "").strip() if conv_owner else ""
    same_owner = bool(conv_owner) and conv_owner == res_owner
    if item is None or (not same_conv and not same_owner):
        return None, error_payload(
            "NOT_FOUND",
            f"Không tìm thấy đơn đặt bàn '{res_id}'.",
            f"Trả lời ngắn gọn 1–2 câu: không tìm thấy đơn đặt bàn với mã '{res_id}', mời khách kiểm tra lại mã đơn, cung cấp SĐT đã đặt (để tra bằng list_reservations với phone_number), hoặc liên hệ hotline {HOTLINE}. Không nhắc 'chưa hủy đơn', 'dữ liệu không thay đổi', 'phiên hội thoại' hay định dạng/regex mã đơn.",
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


def _enrich_preorders(preorders: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """Khớp từng món đặt trước với thực đơn để gắn đơn giá, tạm tính và thành phần."""
    rag = get_rag_service()
    enriched: list[dict[str, Any]] = []
    total_vnd = 0
    for p in preorders:
        qty, name, note = int(p["quantity"]), str(p["item_name"]), str(p.get("note") or "")
        matched = rag.match_menu_item(name)
        if matched is None:
            enriched.append(
                {
                    "item_id": None,
                    "item_name": name,
                    "quantity": qty,
                    "unit_price_vnd": 0,
                    "subtotal_vnd": 0,
                    "ingredients": [],
                    "note": f"{note} (chưa có trong thực đơn, nhân viên sẽ xác nhận)".strip(),
                }
            )
            continue
        price = int(matched.get("price_vnd", 0))
        total_vnd += price * qty
        enriched.append(
            {
                "item_id": matched["item_id"],
                "item_name": matched["name"],
                "quantity": qty,
                "unit_price_vnd": price,
                "subtotal_vnd": price * qty,
                "ingredients": matched.get("ingredients", []),
                "note": note,
            }
        )
    return enriched, total_vnd


# ── Tool handlers ────────────────────────────────────────────────────────────


def _tool_search_restaurant_info(args: dict[str, Any]) -> ToolResult:
    rag = get_rag_service()
    query = str(args["query"])
    top_k = args.get("top_k")
    docs = rag.search_info(query, top_k=int(3 if top_k is None else top_k))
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
    top_k = args.get("top_k")
    items = rag.search_menu(query, top_k=int(4 if top_k is None else top_k))
    if not items:
        return error_payload(
            "NOT_FOUND",
            f"Không tìm thấy món ăn khớp với '{query}'.",
            "Thử tên món như 'lẩu thái', 'lẩu nấm chay', 'gỏi cuốn', 'cá lóc nướng'.",
        )
    return _ok(
        backend=getattr(rag, "last_menu_backend", rag.backend_name),
        count=len(items),
        total_menu_items=len(getattr(rag, "menu_items", items)),
        items=items,
    )


def _check_opening_hours(date_time: str) -> ToolResult | None:
    """Reject booking times outside opening hours (10:00–22:30; last order 21:45) or in the past."""
    try:
        dt = datetime.strptime(date_time.strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        return None
    minutes = dt.hour * 60 + dt.minute
    if minutes < 10 * 60 or minutes > 22 * 60 + 30:
        return error_payload(
            "OUTSIDE_HOURS",
            f"Requested time '{date_time}' is outside opening hours (10:00–22:30; last order 21:45).",
            "Ask the customer to pick a time within 10:00–22:30 (prefer before 21:45).",
        )
    if dt < datetime.now():
        return error_payload(
            "PAST_TIME",
            f"Thời gian đặt bàn '{date_time}' đã qua so với thời điểm hiện tại.",
            "Hỏi khách chọn một ngày giờ trong tương lai thuộc khung 10:00–22:30 (nhận món cuối 21:45).",
        )
    return None


def _tool_check_table_availability(args: dict[str, Any]) -> ToolResult:
    dt = str(args["date_time"])
    if err := _check_opening_hours(dt):
        return err
    return _ok(**reservation_repo.check_availability(dt, int(args["party_size"]), str(args["area"])))


DEPOSIT_RATE = 0.3
DEPOSIT_MIN_VND = 500_000
VIP_SURCHARGE_VND = 300_000
VIP_WAIVER_THRESHOLD_VND = 3_000_000


def _tool_estimate_booking_cost(args: dict[str, Any]) -> ToolResult:
    party_size = int(args["party_size"])
    area = str(args["area"])
    preorders, food_subtotal_vnd = _enrich_preorders(args.get("preorders") or [])
    vip_surcharge_vnd = (
        VIP_SURCHARGE_VND
        if area == "vip" and food_subtotal_vnd < VIP_WAIVER_THRESHOLD_VND
        else 0
    )
    estimated_total_vnd = food_subtotal_vnd + vip_surcharge_vnd
    deposit_required = reservation_repo.deposit_required_for(party_size, area)
    deposit_amount_vnd = (
        max(DEPOSIT_MIN_VND, round(estimated_total_vnd * DEPOSIT_RATE))
        if deposit_required
        else 0
    )
    compact_preorders = [
        {
            "item_name": p.get("item_name"),
            "quantity": p.get("quantity"),
            "unit_price_vnd": p.get("unit_price_vnd", 0),
            "subtotal_vnd": p.get("subtotal_vnd", 0),
            "note": p.get("note") or "",
        }
        for p in preorders
    ]
    payload: dict[str, Any] = {
        "area": area,
        "party_size": party_size,
        "preorders": compact_preorders,
        "food_subtotal_vnd": food_subtotal_vnd,
        "vip_surcharge_vnd": vip_surcharge_vnd,
        "estimated_total_vnd": estimated_total_vnd,
        "deposit_required": deposit_required,
        "deposit_amount_vnd": deposit_amount_vnd,
    }
    raw_name = args.get("customer_name")
    raw_phone = args.get("phone_number")
    if isinstance(raw_name, str) and raw_name.strip():
        payload["customer_name"] = raw_name.strip()
    if isinstance(raw_phone, str) and raw_phone.strip():
        payload["phone_number"] = raw_phone.strip()
    return _ok(**payload)


def _tool_create_reservation(args: dict[str, Any]) -> ToolResult:
    if args.get("confirm") is not True:
        return error_payload(
            "CONFIRMATION_REQUIRED",
            "Khách chưa xác nhận tạo đơn đặt bàn.",
            "Tóm tắt đầy đủ thông tin đặt bàn và cọc/phụ thu VIP (nếu có), hỏi xác nhận rồi gọi lại với confirm=true.",
            invalid_fields={"confirm": "Phải là true sau khi khách đồng ý rõ ràng."},
        )
    if err := _check_opening_hours(str(args["date_time"])):
        return err
    preorders, total_vnd = _enrich_preorders(args.get("preorders") or [])
    saved = reservation_repo.create_reservation(
        conversation_id=str(args["conversation_id"]),
        customer_name=str(args.get("customer_name") or "Khách hàng"),
        phone_number=str(args.get("phone_number") or ""),
        date_time=str(args["date_time"]),
        party_size=int(args["party_size"]),
        area=str(args["area"]),
        preorders=preorders,
        estimated_total_vnd=total_vnd,
    )
    if saved is None:
        return error_payload(
            "NO_TABLES_AVAILABLE",
            f"Khu vực '{args['area']}' lúc {args['date_time']} đã hết bàn trống.",
            "Gọi check_table_availability với area='any' hoặc gợi ý khung giờ khác cho khách.",
        )
    return _ok(
        reservation=saved,
        deposit_policy_note=_deposit_note(saved["deposit_required"]),
    )


def _tool_get_reservation(args: dict[str, Any]) -> ToolResult:
    item, err = _own_reservation(args)
    return err or _ok(reservation=item)


def _tool_list_reservations(args: dict[str, Any]) -> ToolResult:
    conv_id = str(args["conversation_id"])
    phone = args.get("phone_number")
    owner_id = conversation_repo.get_conversation_owner(conv_id)
    items = reservation_repo.list_reservations(
        conv_id,
        owner_id=owner_id,
        phone_number=str(phone) if phone is not None else None,
    )
    return _ok(count=len(items), reservations=items)


def _tool_cancel_reservation(args: dict[str, Any]) -> ToolResult:
    item, err = _require_active_and_confirmed(args, "hủy")
    if err:
        return err
    cancelled = reservation_repo.cancel_reservation(item["reservation_id"], str(args.get("reason") or ""))
    refund_note = (
        f"Hủy trước giờ hẹn từ 4 tiếng: hoàn hoặc bảo lưu 100% tiền cọc. "
        f"Hủy muộn hơn: nhân viên sẽ hỗ trợ qua hotline {HOTLINE}."
        if item["deposit_required"]
        else "Đơn không có đặt cọc nên không phát sinh hoàn tiền."
    )
    return _ok(reservation=cancelled, refund_policy_note=refund_note)


def _tool_get_conversation_history(args: dict[str, Any]) -> ToolResult:
    conv_id = str(args["conversation_id"])
    if not conversation_repo.conversation_exists(conv_id):
        return error_payload(
            "NOT_FOUND",
            f"Không tìm thấy conversation_id '{conv_id}'.",
            "Dùng conversation_id của phiên hiện tại.",
        )
    limit = args.get("limit")
    msgs = conversation_repo.get_messages(conv_id, limit=int(6 if limit is None else limit))
    return _ok(
        conversation_id=conv_id,
        count=len(msgs),
        messages=[{"role": m["role"], "content": m["content"][:800]} for m in msgs],
    )


def _tool_get_user_memory(args: dict[str, Any]) -> ToolResult:
    owner_id = str(args["owner_id"])
    raw_keys = args.get("keys")
    keys = list(raw_keys) if isinstance(raw_keys, list) else None
    items = memory_repo.get_user_memories(owner_id, keys=keys)
    return _ok(owner_id=owner_id, count=len(items), items=items)


def _tool_save_user_memory(args: dict[str, Any]) -> ToolResult:
    owner_id = str(args["owner_id"])
    key = str(args["key"])
    value = str(args["value"])
    source = str(args.get("source") or "chat")
    try:
        saved = memory_repo.upsert_user_memory(owner_id, key, value, source=source)
    except ValueError as exc:
        raw = str(exc)
        code, _, msg = raw.partition(": ")
        return error_payload(
            code if code in {"INVALID_OWNER", "INVALID_MEMORY_KEY", "INVALID_MEMORY_VALUE", "CREDENTIAL_FORBIDDEN"} else "INVALID_INPUT",
            msg or raw,
            "Chỉ lưu sở thích ăn uống/đặt bàn bền vững bằng khóa cho phép; tuyệt đối không lưu mật khẩu, token, cookie hay API key.",
            retryable=False,
        )
    return _ok(memory=saved)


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
    raw_idem_key = args.get("idempotency_key")
    idem_key = raw_idem_key.strip() if isinstance(raw_idem_key, str) and raw_idem_key.strip() else None
    conv_id = str(args.get("conversation_id") or "")
    use_idempotency = TOOL_PERMISSION_MAP.get(tool_name) == "write" and bool(idem_key) and bool(conv_id)
    if use_idempotency:
        cached = reservation_repo.get_idempotent_response(conv_id, tool_name, idem_key)  # type: ignore[arg-type]
        if cached is not None:
            return {**cached, "idempotent_replay": True}

    try:
        result = handler(args)
    except Exception as exc:
        return error_payload(
            "INTERNAL_ERROR",
            f"Lỗi khi thực thi tool '{tool_name}': {type(exc).__name__}: {exc}",
            "Kiểm tra tham số hoặc thử lại.",
            retryable=True,
        )

    if use_idempotency and not result.get("is_error"):
        reservation_repo.save_idempotent_response(conv_id, tool_name, idem_key, result)  # type: ignore[arg-type]
    return result
