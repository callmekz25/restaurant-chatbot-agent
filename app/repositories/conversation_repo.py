"""SQLite repository for conversations, messages, execution traces, reservations, and menu items."""
from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any

from app.core.config import MENU_PATH, SQLITE_DB_PATH

AREA_TABLE_CAPACITY = {
    "quiet": 6,   # 6 bàn khu yên tĩnh
    "garden": 10, # 10 bàn sân vườn
    "vip": 3,     # 3 phòng VIP
}


def _connect() -> sqlite3.Connection:
    SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(SQLITE_DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def deposit_required_for(party_size: int, area: str) -> bool:
    """Đoàn từ 8 khách hoặc phòng VIP phải đặt cọc."""
    return party_size >= 8 or area == "vip"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _seed_menu_if_empty(conn: sqlite3.Connection) -> None:
    """Seed bảng `menu_items` một lần từ `data/menu.json` khi bảng đang rỗng."""
    count = conn.execute("SELECT COUNT(*) FROM menu_items").fetchone()[0]
    if count > 0 or not MENU_PATH.exists():
        return
    items = json.loads(MENU_PATH.read_text(encoding="utf-8"))
    conn.executemany(
        """
        INSERT OR IGNORE INTO menu_items (
            item_id, name, category, price_vnd, servings,
            ingredients_json, options_json,
            preorder_recommended, description
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        [
            (
                item["item_id"],
                item["name"],
                item["category"],
                int(item["price_vnd"]),
                item["servings"],
                json.dumps(item.get("ingredients", []), ensure_ascii=False),
                json.dumps(item.get("options", []), ensure_ascii=False),
                int(bool(item.get("preorder_recommended", False))),
                item.get("description", ""),
            )
            for item in items
        ],
    )


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                summary TEXT,
                summary_msg_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        existing_conv = {r["name"] for r in conn.execute("PRAGMA table_info(conversations)").fetchall()}
        if "summary" not in existing_conv:
            conn.execute("ALTER TABLE conversations ADD COLUMN summary TEXT")
        if "summary_msg_count" not in existing_conv:
            conn.execute("ALTER TABLE conversations ADD COLUMN summary_msg_count INTEGER NOT NULL DEFAULT 0")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS messages (
                id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                role TEXT NOT NULL CHECK(role IN ('user', 'assistant')),
                content TEXT NOT NULL,
                trace_json TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reservations (
                reservation_id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                customer_name TEXT NOT NULL,
                date_time TEXT NOT NULL,
                party_size INTEGER NOT NULL,
                area TEXT NOT NULL CHECK(area IN ('quiet', 'garden', 'vip')),
                preorders_json TEXT NOT NULL,
                estimated_total_vnd INTEGER NOT NULL,
                deposit_required INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'confirmed',
                created_at TEXT NOT NULL
            )
            """
        )
        existing = {r["name"] for r in conn.execute("PRAGMA table_info(reservations)").fetchall()}
        for col, ddl in (
            ("phone_number", "TEXT"),
            ("cancel_reason", "TEXT"),
            ("cancelled_at", "TEXT"),
            ("updated_at", "TEXT"),
        ):
            if col not in existing:
                conn.execute(f"ALTER TABLE reservations ADD COLUMN {col} {ddl}")
        existing_menu = {r["name"] for r in conn.execute("PRAGMA table_info(menu_items)").fetchall()}
        if "allergens_json" in existing_menu:
            conn.execute("DROP TABLE menu_items")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS menu_items (
                item_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price_vnd INTEGER NOT NULL,
                servings TEXT NOT NULL,
                ingredients_json TEXT NOT NULL,
                options_json TEXT NOT NULL,
                preorder_recommended INTEGER NOT NULL DEFAULT 0,
                description TEXT NOT NULL
            )
            """
        )
        _seed_menu_if_empty(conn)
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS menu_embeddings (
                item_id TEXT PRIMARY KEY,
                model TEXT NOT NULL,
                embedding_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY(item_id) REFERENCES menu_items(item_id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()


def _row_to_menu_item(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "item_id": row["item_id"],
        "name": row["name"],
        "category": row["category"],
        "price_vnd": int(row["price_vnd"]),
        "servings": row["servings"],
        "ingredients": json.loads(row["ingredients_json"]),
        "options": json.loads(row["options_json"]),
        "preorder_recommended": bool(row["preorder_recommended"]),
        "description": row["description"],
    }


def list_menu_items() -> list[dict[str, Any]]:
    """Đọc toàn bộ thực đơn từ SQLite (nguồn dữ liệu chính của menu)."""
    init_db()
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM menu_items ORDER BY category, name").fetchall()
    return [_row_to_menu_item(r) for r in rows]


def get_menu_items_by_ids(item_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Lấy thông tin món ăn gốc từ SQLite theo danh sách `item_id`."""
    if not item_ids:
        return {}
    init_db()
    placeholders = ",".join("?" for _ in item_ids)
    with _connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM menu_items WHERE item_id IN ({placeholders})",
            item_ids,
        ).fetchall()
    return {row["item_id"]: _row_to_menu_item(row) for row in rows}


def upsert_menu_embedding(item_id: str, model: str, embedding: list[float]) -> None:
    """Lưu vector embedding gắn với `item_id` trong SQLite."""
    init_db()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO menu_embeddings (item_id, model, embedding_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(item_id) DO UPDATE SET
                model = excluded.model,
                embedding_json = excluded.embedding_json,
                updated_at = excluded.updated_at
            """,
            (item_id, model, json.dumps(embedding), _now_iso()),
        )
        conn.commit()


def list_menu_embeddings(model: str) -> list[tuple[str, list[float]]]:
    """Đọc danh sách `(item_id, vector)` đã embed theo `model`."""
    init_db()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT item_id, embedding_json FROM menu_embeddings WHERE model = ?",
            (model,),
        ).fetchall()
    return [(r["item_id"], json.loads(r["embedding_json"])) for r in rows]


def create_conversation(title: str = "Cuộc trò chuyện mới") -> dict[str, Any]:
    conv_id = f"conv_{uuid.uuid4().hex[:10]}"
    now = _now_iso()
    with _connect() as conn:
        conn.execute(
            "INSERT INTO conversations (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
            (conv_id, title[:80], now, now),
        )
        conn.commit()
    return {"id": conv_id, "title": title[:80], "created_at": now, "updated_at": now}


def list_conversations(limit: int = 30) -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT id, title, created_at, updated_at FROM conversations ORDER BY updated_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [dict(r) for r in rows]


def conversation_exists(conv_id: str) -> bool:
    with _connect() as conn:
        row = conn.execute("SELECT 1 FROM conversations WHERE id = ?", (conv_id,)).fetchone()
    return row is not None


def update_conversation_title(conv_id: str, title: str) -> None:
    with _connect() as conn:
        conn.execute("UPDATE conversations SET title = ? WHERE id = ?", (title[:60], conv_id))
        conn.commit()


def append_message(
    conv_id: str,
    role: str,
    content: str,
    trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    msg_id = f"msg_{uuid.uuid4().hex[:10]}"
    now = _now_iso()
    trace_json = json.dumps(trace, ensure_ascii=False) if trace is not None else None
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO messages (id, conversation_id, role, content, trace_json, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (msg_id, conv_id, role, content, trace_json, now),
        )
        conn.execute("UPDATE conversations SET updated_at = ? WHERE id = ?", (now, conv_id))
        conn.commit()
    return {
        "id": msg_id,
        "conversation_id": conv_id,
        "role": role,
        "content": content,
        "trace": trace,
        "created_at": now,
    }


def get_messages(conv_id: str, limit: int = 50) -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            """
            SELECT id, conversation_id, role, content, trace_json, created_at
            FROM messages
            WHERE conversation_id = ?
            ORDER BY created_at ASC
            LIMIT ?
            """,
            (conv_id, limit),
        ).fetchall()
    result: list[dict[str, Any]] = []
    for r in rows:
        item = dict(r)
        raw_trace = item.pop("trace_json", None)
        item["trace"] = json.loads(raw_trace) if raw_trace else None
        result.append(item)
    return result


def check_availability(date_time: str, party_size: int, area: str) -> dict[str, Any]:
    areas = ["quiet", "garden", "vip"] if area == "any" else [area]
    with _connect() as conn:
        options: list[dict[str, Any]] = []
        for a in areas:
            booked = conn.execute(
                "SELECT COUNT(*) FROM reservations WHERE date_time = ? AND area = ? AND status = 'confirmed'",
                (date_time, a),
            ).fetchone()[0]
            cap = AREA_TABLE_CAPACITY.get(a, 5)
            remaining = max(0, cap - booked)
            if remaining > 0:
                options.append({"area": a, "tables_available": remaining, "capacity": cap})
    return {
        "date_time": date_time,
        "party_size": party_size,
        "requested_area": area,
        "available": len(options) > 0,
        "options": options,
        "deposit_required": deposit_required_for(party_size, area),
    }


def create_reservation(
    conversation_id: str,
    customer_name: str,
    date_time: str,
    party_size: int,
    area: str,
    preorders: list[dict[str, Any]],
    estimated_total_vnd: int,
    phone_number: str = "",
) -> dict[str, Any]:
    res_id = f"RES-{uuid.uuid4().hex[:6].upper()}"
    deposit_required = int(deposit_required_for(party_size, area))
    now = _now_iso()
    with _connect() as conn:
        conn.execute(
            """
            INSERT INTO reservations (
                reservation_id, conversation_id, customer_name, phone_number, date_time, party_size,
                area, preorders_json, estimated_total_vnd, deposit_required, status, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'confirmed', ?)
            """,
            (
                res_id,
                conversation_id,
                customer_name,
                phone_number,
                date_time,
                party_size,
                area,
                json.dumps(preorders, ensure_ascii=False),
                estimated_total_vnd,
                deposit_required,
                now,
            ),
        )
        conn.commit()
    return {
        "reservation_id": res_id,
        "conversation_id": conversation_id,
        "customer_name": customer_name,
        "phone_number": phone_number,
        "date_time": date_time,
        "party_size": party_size,
        "area": area,
        "preorders": preorders,
        "estimated_total_vnd": estimated_total_vnd,
        "deposit_required": bool(deposit_required),
        "status": "confirmed",
        "created_at": now,
    }


def _row_to_reservation(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    item["preorders"] = json.loads(item.pop("preorders_json", "[]"))
    item["deposit_required"] = bool(item["deposit_required"])
    return item


def get_reservation(reservation_id: str) -> dict[str, Any] | None:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM reservations WHERE reservation_id = ?", (reservation_id,)).fetchone()
    return _row_to_reservation(row) if row else None


def list_reservations(conversation_id: str) -> list[dict[str, Any]]:
    """Đơn của một phiên trò chuyện, mới nhất trước, gồm cả đơn đã hủy."""
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM reservations WHERE conversation_id = ? ORDER BY created_at DESC",
            (conversation_id,),
        ).fetchall()
    return [_row_to_reservation(r) for r in rows]


def cancel_reservation(reservation_id: str, reason: str = "") -> dict[str, Any] | None:
    """Hủy đơn đang `confirmed`; trả `None` nếu đơn không tồn tại hoặc đã hủy."""
    now = _now_iso()
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE reservations SET status = 'cancelled', cancel_reason = ?, cancelled_at = ?, updated_at = ? "
            "WHERE reservation_id = ? AND status = 'confirmed'",
            (reason[:200], now, now, reservation_id),
        )
        conn.commit()
    return get_reservation(reservation_id) if cur.rowcount else None


def get_conversation_summary(conversation_id: str) -> tuple[str, int]:
    """Return `(summary_text, summarized_message_count)` for `conversation_id`."""
    with _connect() as conn:
        row = conn.execute(
            "SELECT summary, summary_msg_count FROM conversations WHERE id = ?",
            (conversation_id,),
        ).fetchone()
    if row is None:
        return "", 0
    return str(row["summary"] or ""), int(row["summary_msg_count"] or 0)


def save_conversation_summary(conversation_id: str, summary: str, msg_count: int) -> None:
    """Persist compacted summary of the oldest `msg_count` messages."""
    with _connect() as conn:
        conn.execute(
            "UPDATE conversations SET summary = ?, summary_msg_count = ?, updated_at = ? WHERE id = ?",
            (summary.strip(), max(0, int(msg_count)), _now_iso(), conversation_id),
        )
