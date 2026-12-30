"""Application settings loaded from environment variables and .env file."""
from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
REPO_ROOT = BACKEND_DIR.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
BASE_DIR = REPO_ROOT
DATA_DIR = BACKEND_DIR / "data"
ENV_PATH = REPO_ROOT / ".env"
POLICY_DIR = REPO_ROOT / "policy"
MENU_PATH = DATA_DIR / "menu.json"
SQLITE_DB_PATH = Path(os.getenv("SQLITE_DB_PATH", str(DATA_DIR / "restaurant_bot.db"))).expanduser()
SQLITE_JOURNAL_MODE = os.getenv("SQLITE_JOURNAL_MODE", "WAL").strip().upper() or "WAL"


def _load_env_file() -> None:
    if not ENV_PATH.exists():
        return
    for raw_line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Settings:
    app_name: str
    app_version: str
    llm_base_url: str
    llm_model: str
    llm_api_key: str
    llm_timeout_sec: int
    llm_max_retries: int
    gemini_api_key: str
    gemini_embedding_model: str
    compact_trigger_tokens: int
    keep_recent_messages: int
    agent_token_budget_per_run: int
    agent_wall_clock_sec: float
    agent_max_same_error_retries: int
    max_agent_turns: int
    max_subagent_turns: int
    agent_max_concurrency: int
    agent_worker_timeout_sec: float
    agent_worker_summary_max_chars: int
    llm_price_per_1m_input_usd: float
    llm_price_per_1m_output_usd: float
    agent_kill_switch: bool

    @property
    def has_api_key(self) -> bool:
        return bool(self.llm_api_key)

    @property
    def has_gemini_api_key(self) -> bool:
        key = self.gemini_api_key.strip()
        return bool(key) and set(key.lower()) != {"x"}


def get_settings() -> Settings:
    _load_env_file()
    return Settings(
        app_name="Restaurant Booking & Pre-Order Bot API",
        app_version="0.3.0",
        llm_base_url=os.getenv("LLM_BASE_URL", "https://api.nhubcode.io.vn/v1").rstrip("/"),
        llm_model=os.getenv("LLM_MODEL", "deepseek-v4.1-flash-1214"),
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_timeout_sec=int(os.getenv("LLM_TIMEOUT_SEC", "180")),
        llm_max_retries=max(0, int(os.getenv("LLM_MAX_RETRIES", "2"))),
        gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
        gemini_embedding_model=os.getenv("GEMINI_EMBEDDING_MODEL", "gemini-embedding-001").strip(),
        compact_trigger_tokens=max(1000, int(os.getenv("CONTEXT_COMPACT_TRIGGER_TOKENS", "12000"))),
        keep_recent_messages=max(2, int(os.getenv("CONTEXT_KEEP_RECENT_MESSAGES", "6"))),
        agent_token_budget_per_run=max(1000, int(os.getenv("AGENT_TOKEN_BUDGET_PER_RUN", "80000"))),
        agent_wall_clock_sec=max(5.0, float(os.getenv("AGENT_WALL_CLOCK_SEC", "240"))),
        agent_max_same_error_retries=max(1, int(os.getenv("AGENT_MAX_SAME_ERROR_RETRIES", "3"))),
        max_agent_turns=max(1, int(os.getenv("MAX_AGENT_TURNS", "5"))),
        max_subagent_turns=max(1, int(os.getenv("MAX_SUBAGENT_TURNS", "5"))),
        agent_max_concurrency=min(8, max(1, int(os.getenv("AGENT_MAX_CONCURRENCY", "2")))),
        agent_worker_timeout_sec=max(0.1, float(os.getenv("AGENT_WORKER_TIMEOUT_SEC", "90"))),
        agent_worker_summary_max_chars=max(100, int(os.getenv("AGENT_WORKER_SUMMARY_MAX_CHARS", "1200"))),
        llm_price_per_1m_input_usd=max(0.0, float(os.getenv("LLM_PRICE_PER_1M_INPUT_USD", "0.27"))),
        llm_price_per_1m_output_usd=max(0.0, float(os.getenv("LLM_PRICE_PER_1M_OUTPUT_USD", "1.10"))),
        agent_kill_switch=os.getenv("AGENT_KILL_SWITCH", "false").strip().lower() in ("1", "true", "yes"),
    )
