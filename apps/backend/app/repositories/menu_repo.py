"""SQLite repository for menu items and menu embeddings."""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.repositories.db import connect, init_db, now_iso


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
    """Đọc toàn bộ thực đơn từ SQLite."""
    init_db()
    with connect() as conn:
        rows = conn.execute("SELECT * FROM menu_items ORDER BY category, name").fetchall()
    return [_row_to_menu_item(r) for r in rows]


def get_menu_items_by_ids(item_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Lấy thông tin món ăn gốc từ SQLite theo danh sách `item_id`."""
    if not item_ids:
        return {}
    init_db()
    placeholders = ",".join("?" for _ in item_ids)
    with connect() as conn:
        rows = conn.execute(
            f"SELECT * FROM menu_items WHERE item_id IN ({placeholders})",
            item_ids,
        ).fetchall()
    return {row["item_id"]: _row_to_menu_item(row) for row in rows}


def upsert_menu_embedding(item_id: str, model: str, embedding: list[float]) -> None:
    """Lưu vector embedding gắn với `item_id` trong SQLite."""
    init_db()
    with connect() as conn:
        conn.execute(
            """
            INSERT INTO menu_embeddings (item_id, model, embedding_json, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(item_id) DO UPDATE SET
                model = excluded.model,
                embedding_json = excluded.embedding_json,
                updated_at = excluded.updated_at
            """,
            (item_id, model, json.dumps(embedding), now_iso()),
        )
        conn.commit()


def list_menu_embeddings(model: str) -> list[tuple[str, list[float]]]:
    """Đọc danh sách `(item_id, vector)` đã embed theo `model`."""
    init_db()
    with connect() as conn:
        rows = conn.execute(
            "SELECT item_id, embedding_json FROM menu_embeddings WHERE model = ?",
            (model,),
        ).fetchall()
    return [(r["item_id"], json.loads(r["embedding_json"])) for r in rows]
