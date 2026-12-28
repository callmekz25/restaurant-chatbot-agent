"""SQLite connection helper, schema initialization, and default seed data."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone

from app.core.config import MENU_PATH, SQLITE_DB_PATH, SQLITE_JOURNAL_MODE

DEFAULT_SEATING_AREAS = (
    ("quiet", "Khu yên tĩnh", 3, 6),
    ("garden", "Sân vườn", 3, 30),
    ("vip", "Phòng VIP", 3, 20),
)

DEFAULT_TABLES = (
    ("Q1", "quiet", "Bàn yên tĩnh 1", 6),
    ("Q2", "quiet", "Bàn yên tĩnh 2", 6),
    ("Q3", "quiet", "Bàn yên tĩnh 3", 6),
    ("G1", "garden", "Bàn sân vườn 1", 30),
    ("G2", "garden", "Bàn sân vườn 2", 30),
    ("G3", "garden", "Bàn sân vườn 3", 30),
    ("VIP1", "vip", "Phòng VIP 1", 20),
    ("VIP2", "vip", "Phòng VIP 2", 20),
    ("VIP3", "vip", "Phòng VIP 3", 20),
)


def connect() -> sqlite3.Connection:
    SQLITE_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(SQLITE_DB_PATH), timeout=30.0)
    conn.row_factory = sqlite3.Row
    mode = SQLITE_JOURNAL_MODE if SQLITE_JOURNAL_MODE in {"WAL", "DELETE", "TRUNCATE", "PERSIST", "MEMORY", "OFF"} else "WAL"
    conn.execute(f"PRAGMA journal_mode={mode};")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _seed_menu_if_empty(conn: sqlite3.Connection) -> None:
    """Đồng bộ món từ `data/menu.json` vào `menu_items` bằng `INSERT OR IGNORE` (không ghi đè món đã có)."""
    if not MENU_PATH.exists():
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
    with connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS conversations (
                id TEXT PRIMARY KEY,
                owner_id TEXT,
                title TEXT NOT NULL,
                summary TEXT,
                summary_msg_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        existing_conv = {r["name"] for r in conn.execute("PRAGMA table_info(conversations)").fetchall()}
        if "owner_id" not in existing_conv:
            conn.execute("ALTER TABLE conversations ADD COLUMN owner_id TEXT")
        if "summary" not in existing_conv:
            conn.execute("ALTER TABLE conversations ADD COLUMN summary TEXT")
        if "summary_msg_count" not in existing_conv:
            conn.execute("ALTER TABLE conversations ADD COLUMN summary_msg_count INTEGER NOT NULL DEFAULT 0")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_conversations_owner_id ON conversations(owner_id)")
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
            CREATE TABLE IF NOT EXISTS traces (
                trace_id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                message_id TEXT,
                stop_reason TEXT NOT NULL,
                model TEXT NOT NULL,
                total_duration_ms REAL NOT NULL DEFAULT 0,
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                total_tokens INTEGER NOT NULL DEFAULT 0,
                step_count INTEGER NOT NULL DEFAULT 0,
                error_code TEXT,
                steps_json TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL,
                FOREIGN KEY(conversation_id) REFERENCES conversations(id) ON DELETE CASCADE,
                FOREIGN KEY(message_id) REFERENCES messages(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_traces_conversation_id ON traces(conversation_id)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_traces_message_id ON traces(message_id)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS seating_areas (
                area TEXT PRIMARY KEY,
                display_name TEXT NOT NULL,
                total_tables INTEGER NOT NULL,
                max_guests INTEGER NOT NULL
            )
            """
        )
        conn.executemany(
            """
            INSERT INTO seating_areas (area, display_name, total_tables, max_guests)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(area) DO UPDATE SET
                display_name = excluded.display_name,
                total_tables = excluded.total_tables,
                max_guests = excluded.max_guests
            """,
            DEFAULT_SEATING_AREAS,
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS restaurant_tables (
                table_id TEXT PRIMARY KEY,
                area TEXT NOT NULL CHECK(area IN ('quiet', 'garden', 'vip')),
                display_name TEXT NOT NULL,
                max_guests INTEGER NOT NULL
            )
            """
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO restaurant_tables (table_id, area, display_name, max_guests)
            VALUES (?, ?, ?, ?)
            """,
            DEFAULT_TABLES,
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
            ("table_id", "TEXT"),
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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS idempotency_keys (
                conversation_id TEXT NOT NULL,
                tool_name TEXT NOT NULL,
                idempotency_key TEXT NOT NULL,
                response_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (conversation_id, tool_name, idempotency_key)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS agent_plans (
                plan_id TEXT PRIMARY KEY,
                conversation_id TEXT NOT NULL,
                goal TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('running', 'paused', 'completed', 'failed', 'superseded')),
                pause_reason TEXT,
                steps_json TEXT NOT NULL DEFAULT '[]',
                artifacts_json TEXT NOT NULL DEFAULT '{}',
                decisions_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_agent_plans_conversation_updated
            ON agent_plans(conversation_id, updated_at DESC)
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_memories (
                owner_id TEXT NOT NULL,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                source TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (owner_id, key)
            )
            """
        )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_user_memories_owner_updated
            ON user_memories(owner_id, updated_at DESC)
            """
        )
        conn.commit()
