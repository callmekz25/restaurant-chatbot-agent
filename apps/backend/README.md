# Restaurant Booking & Pre-Order Bot — Backend

FastAPI backend powering conversational restaurant info lookup, menu advisory, table availability checks, cost/deposit estimation, reservation management, long-term user memory, multi-agent progressive-disclosure orchestration, and a local JSON-RPC 2.0 MCP server.

## Architecture

- **Framework & storage:** FastAPI, Pydantic v2, and SQLite (WAL mode, `restaurant_bot.db`). Tables auto-initialize and seed the **18** menu items from `data/menu.json` via `INSERT OR IGNORE` on startup (`init_db()`).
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
  - `menu-advisor` (`reasoning_effort: high`): handles menu items, portions, ingredients, vegetarian options, and spice levels via `dietary-menu-advisor`.
  - `reservation-advisor` (`reasoning_effort: high`): handles availability, cost/deposit estimation, booking, lookup, and cancellation via `reservation-guard`.
  - Automatically compacts older turns into `conversations.summary` once estimated tokens exceed `CONTEXT_COMPACT_TRIGGER_TOKENS`, keeping the latest `CONTEXT_KEEP_RECENT_MESSAGES` verbatim.
- **Skills (`../../skills/`):** Progressive-disclosure `SKILL.md` bundles with `owner`, `version`, `deprecated_at`, changelog, and bounded retry loops. Subagents load skills via `load_skill` to unlock declared `allowed-tools`.
- **MCP server (`../../mcp_server/`):** Pure-Python JSON-RPC 2.0 server over `stdio` (`initialize`, `notifications/initialized`, `tools/list`, `tools/call`) exposing **11 tools** (`8 read / 2 write / 1 memory`: `search_restaurant_info`, `search_menu`, `check_table_availability`, `estimate_booking_cost`, `create_reservation`, `get_reservation`, `list_reservations`, `cancel_reservation`, `get_conversation_history`, `get_user_memory`, `save_user_memory`).
  - Strict schemas (`strict: true`, `additionalProperties: false`, nullable optional fields, no `default`); `search_menu.top_k` supports `1..4` (default `4`).
  - Unified error contract via `error_payload()` (`is_error`, `error_code`, `message`, `invalid_fields`, `recovery_hint`, `retryable`).
  - Server-side `permission` metadata (`read` / `write` / `memory`) via `TOOL_PERMISSION_MAP` (never sent to the LLM API).
- **Permissions & safety:**
  - `app/services/tool_gate.py` enforces least-privilege allowlists, pins `conversation_id` and `owner_id`/`source` server-side, sets `allow_write=(agent_name == "reservation-advisor")`, separates `"memory"` permission from `allow_write`, and evaluates explicit **`allow` / `ask` / `deny`** decisions (`create_reservation` and `cancel_reservation` without `confirm=true` trigger `ask` with `CONFIRMATION_REQUIRED`).
  - `app/services/response_evaluator.py` checks final orchestrator replies for internal/secret leaks, emojis, and ungrounded reservation IDs (up to `2` repair rounds, plus `sanitize_reply()`).
  - `app/services/trace_service.py` applies `redact_secrets()` recursively to trace `input` and `output` before persisting or streaming (masks `api_key`, `authorization`, `cookie`, `token`, `secret`, `password`, `rb_owner_id`, `Bearer ...`, `sk-...`, `AIza...`).
  - `app/repositories/reservation_repo.py` uses `BEGIN IMMEDIATE` transactions when assigning `table_id` to prevent double-booking.
- **RAG (`app/services/rag_service.py` & `embedding_service.py`):** Retrieves restaurant policy (`../../policy/restaurant-policy.md`) via BM25 (`sqlite+bm25`) and menu data (`data/menu.json`, SQLite `menu_items` / `menu_embeddings`) via Hybrid RRF (`sqlite+hybrid-rrf`, fusing Gemini `gemini-embedding-001` cosine similarity and Okapi BM25) with automatic BM25 fallback when `GEMINI_API_KEY` is unset or errors.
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
│   │   ├── memory_repo.py       # Long-term user_memories upsert & credential guard
│   │   ├── menu_repo.py         # Menu items & embedding cache
│   │   └── reservation_repo.py  # Tables, availability & atomic bookings
│   ├── schemas/
│   │   └── chat.py              # Pydantic v2 DTOs
│   ├── services/
│   │   ├── chat_service.py      # Multi-agent loop, compaction & effort routing
│   │   ├── context_compaction.py # Tool compaction & batch-safe stale pruning
│   │   ├── embedding_service.py # Gemini embedding client
│   │   ├── llm_service.py       # OpenAI-compatible client (bounded retries)
│   │   ├── plan_state.py        # Typed PlanStep checkpoint & resume state
│   │   ├── rag_service.py       # Policy (BM25) & menu (vector/BM25) retrieval
│   │   ├── response_evaluator.py # Final reply checks, repair & sanitize_reply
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
| `LLM_MAX_RETRIES` | `2` | Bounded explicit retries on 429/5xx/timeout (SDK `max_retries=0`) |
| `GEMINI_API_KEY` | *(empty)* | Optional API key for embeddings (falls back to BM25 if unset) |
| `GEMINI_EMBEDDING_MODEL` | `gemini-embedding-001` | Embedding model name |
| `CONTEXT_COMPACT_TRIGGER_TOKENS` | `12000` | Estimated token threshold to trigger history compaction |
| `CONTEXT_KEEP_RECENT_MESSAGES` | `6` | Recent messages kept verbatim during compaction |
| `AGENT_TOKEN_BUDGET_PER_RUN` | `80000` | Per-run token budget cap |
| `AGENT_WALL_CLOCK_SEC` | `240` | Per-run wall-clock timeout (seconds) |
| `AGENT_MAX_SAME_ERROR_RETRIES` | `3` | No-progress identical error retry cap |
| `AGENT_MAX_CONCURRENCY` | `2` | Parallel read-only subagent/tool concurrency cap |
| `AGENT_WORKER_TIMEOUT_SEC` | `90` | Per-worker timeout for parallel subagents (seconds) |
| `AGENT_WORKER_SUMMARY_MAX_CHARS` | `1200` | Compact summary cap returned from worker to orchestrator |
| `LLM_PRICE_PER_1M_INPUT_USD` | `0.27` | Reference input token price (USD / 1M) for trace cost display |
| `LLM_PRICE_PER_1M_OUTPUT_USD` | `1.10` | Reference output token price (USD / 1M) for trace cost display |
| `AGENT_KILL_SWITCH` | `false` | Emergency switch (`true` pauses AI turns immediately with `SERVICE_PAUSED`) |
| `MAX_AGENT_TURNS` | `5` | Orchestrator turn cap |
| `MAX_SUBAGENT_TURNS` | `5` | Subagent turn cap |

## Run backend locally

From `apps/backend/`:

```bash
python3 -m venv ../../.venv
../../.venv/bin/pip install -r requirements.txt
../../.venv/bin/uvicorn app.main:app --reload --port 8000
```

Health check: `http://127.0.0.1:8000/health`
