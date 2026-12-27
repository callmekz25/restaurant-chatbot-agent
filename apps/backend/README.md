# Restaurant Booking & Pre-Order Bot — Backend

FastAPI backend powering conversational restaurant info lookup, menu/allergy advisory, table availability checks, cost/deposit estimation, reservation management, multi-agent progressive-disclosure orchestration, and a local JSON-RPC 2.0 MCP server.

## Architecture

- **Framework & storage:** FastAPI, Pydantic v2, and SQLite (WAL mode, `restaurant_bot.db`). Tables auto-initialize and seed from `data/menu.json` on startup (`init_db()`).
- **API endpoints:**
  - Health: `GET /health`
  - Conversations & traces:
    - `GET /api/v1/conversations`
    - `POST /api/v1/conversations`
    - `GET /api/v1/conversations/{conversation_id}/messages` (returns full history + aggregated `conversation_trace`)
    - `GET /api/v1/conversations/{conversation_id}/trace`
  - Chat: `POST /api/v1/chat`, `POST /api/v1/chat/stream` (Server-Sent Events)
- **Anonymous browser sessions (`app/core/session_cookie.py`):** Issues an `HttpOnly` cookie (`rb_owner_id`, 32-char hex UUID, `SameSite=lax`, `max_age=1y`) to isolate conversations per browser without a login flow. Clearing the cookie resets visible history.
- **Multi-agent runtime (`agents/` & `app/services/chat_service.py`):**
  - `orchestrator` (`reasoning_effort: high`): classifies intent and only exposes `delegate_agent`.
  - `restaurant-info-advisor` (`reasoning_effort: medium`): answers restaurant info and policies via `policy-grounding`.
  - `menu-advisor` (`reasoning_effort: high`): handles menu items, portions, ingredients, vegetarian options, spice levels, and allergies via `dietary-menu-advisor`.
  - `reservation-advisor` (`reasoning_effort: high`): handles availability, cost/deposit estimation, booking, lookup, and cancellation via `reservation-guard`.
  - Automatically compacts older turns into `conversations.summary` once estimated tokens exceed `CONTEXT_COMPACT_TRIGGER_TOKENS`, keeping the latest `CONTEXT_KEEP_RECENT_MESSAGES` verbatim.
- **Skills (`../../skills/`):** Progressive-disclosure `SKILL.md` bundles with `owner`, `version`, `deprecated_at`, changelog, and bounded retry loops. Subagents load skills via `load_skill` to unlock declared `allowed-tools`.
- **MCP server (`../../mcp_server/`):** Pure-Python JSON-RPC 2.0 server over `stdio` (`initialize`, `notifications/initialized`, `tools/list`, `tools/call`) exposing 9 tools (`search_restaurant_info`, `search_menu`, `check_table_availability`, `estimate_booking_cost`, `create_reservation`, `get_reservation`, `list_reservations`, `cancel_reservation`, `get_conversation_history`).
  - Strict schemas (`strict: true`, `additionalProperties: false`, nullable optional fields, no `default`).
  - Unified error contract via `error_payload()` (`is_error`, `error_code`, `message`, `invalid_fields`, `recovery_hint`, `retryable`).
  - Server-side `permission` metadata (`read` / `write`) via `TOOL_PERMISSION_MAP` (never sent to the LLM API).
- **Permissions & safety:**
  - `app/services/tool_gate.py` enforces least-privilege allowlists, pins `conversation_id` server-side, sets `allow_write=(agent_name == "reservation-advisor")`, and evaluates explicit **`allow` / `ask` / `deny`** decisions (`cancel_reservation` without `confirm=true` triggers `ask` with `CONFIRMATION_REQUIRED`).
  - `app/services/trace_service.py` applies `redact_secrets()` recursively to trace `input` and `output` before persisting or streaming (masks `api_key`, `authorization`, `cookie`, `token`, `secret`, `password`, `rb_owner_id`, `Bearer ...`, `sk-...`, `AIza...`).
  - `app/repositories/reservation_repo.py` uses `BEGIN IMMEDIATE` transactions when assigning `table_id` to prevent double-booking.
- **RAG (`app/services/rag_service.py` & `embedding_service.py`):** Retrieves restaurant policy (`../../policy/restaurant-policy.md`) and menu data (`data/menu.json`, SQLite `menu_items` / `menu_embeddings`) with Gemini embeddings (`gemini-embedding-001`) and automatic keyword fallback when `GEMINI_API_KEY` is unset.
- **Verified UI artifacts (`app/services/turn_artifacts.py`):** Builds `reservation_card` (including `table_id` for both pending and confirmed bookings) strictly from real MCP tool outputs.

## Backend layout

```text
apps/backend/
├── app/
│   ├── api/v1/
│   │   ├── chat.py              # JSON & SSE chat endpoints
│   │   ├── conversations.py     # Conversation list, messages & aggregated trace
│   │   └── health.py            # /health endpoint
│   ├── core/
│   │   ├── agent_loader.py      # Agent, skill & template loader
│   │   ├── config.py            # Environment settings
│   │   └── session_cookie.py    # Anonymous HttpOnly rb_owner_id cookie
│   ├── repositories/
│   │   ├── db.py                # SQLite WAL connection, schema & menu seeding
│   │   ├── conversation_repo.py # Conversations, messages, summaries & traces
│   │   ├── menu_repo.py         # Menu items & embedding cache
│   │   └── reservation_repo.py  # Tables, availability & atomic bookings
│   ├── schemas/
│   │   └── chat.py              # Pydantic v2 DTOs
│   ├── services/
│   │   ├── chat_service.py      # Multi-agent loop, compaction & effort routing
│   │   ├── embedding_service.py # Gemini embedding client
│   │   ├── llm_service.py       # OpenAI-compatible chat completions client
│   │   ├── rag_service.py       # Policy & menu retrieval
│   │   ├── tool_gate.py         # Centralized allow / ask / deny authorization gate
│   │   ├── trace_service.py     # Execution tracer & secret redaction
│   │   └── turn_artifacts.py    # Post-tool verified reservation card builder
│   └── main.py                  # FastAPI entrypoint
├── data/
│   ├── menu.json
│   └── restaurant_bot.db
└── requirements.txt
```

## Configuration

Copy `../../.env.example` to `../../.env` at the repository root and configure:

| Variable | Default | Description |
|---|---|---|
| `LLM_BASE_URL` | `https://api.nhubcode.io.vn/v1` | OpenAI-compatible API base URL |
| `LLM_MODEL` | `deepseek-v4.1-flash-1214` | Model name for orchestrator and subagents |
| `LLM_API_KEY` | *(empty)* | LLM provider API key (required for chat) |
| `LLM_TIMEOUT_SEC` | `180` | Request timeout per LLM call (seconds) |
| `GEMINI_API_KEY` | *(empty)* | Optional API key for embeddings (falls back to keyword search if unset) |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` | Embedding model name |
| `CONTEXT_COMPACT_TRIGGER_TOKENS` | `24000` | Estimated token threshold to trigger history compaction |
| `CONTEXT_KEEP_RECENT_MESSAGES` | `6` | Recent messages kept verbatim during compaction |

## Run backend locally

From `apps/backend/`:

```bash
python3 -m venv ../../.venv
../../.venv/bin/pip install -r requirements.txt
../../.venv/bin/uvicorn app.main:app --reload --port 8000
```

Health check: `http://127.0.0.1:8000/health`
