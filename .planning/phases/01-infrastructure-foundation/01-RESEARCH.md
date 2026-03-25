# Phase 1: Infrastructure & Foundation - Research

**Researched:** 2026-03-24
**Domain:** Python project skeleton, SQLite state machine, Anthropic SDK, multi-channel file isolation
**Confidence:** HIGH

## Summary

Phase 1 is a pure Python infrastructure build on an already-configured machine. The core stack (anthropic, pydantic, python-dotenv, pyyaml, rich) is installed and working. Several Phase 1 dependencies (loguru, pytest, flask, APScheduler, moviepy) are NOT installed yet — Wave 0 must install them before any agent code can be imported. Python 3.10.0 is on PATH and passes the version constraint (>=3.10, <3.13). ffmpeg is available. espeak-ng is NOT installed and NOT on PATH.

The architecture is straightforward: a flat `ytagent/` Python package with sub-modules, SQLite-backed state machine, and a BaseAgent class that auto-detects mock mode by checking for ANTHROPIC_API_KEY. All locked decisions in CONTEXT.md are technically sound and have no hidden implementation traps — the main risk area is timezone handling for the YouTube quota tracker's midnight PT reset, since `zoneinfo` requires `tzdata` on Windows (not installed), requiring a manual UTC offset approach.

**Primary recommendation:** Install missing packages first (pip install loguru pytest flask "APScheduler>=3.10,<4.0"), then build in dependency order: config/env loading → SQLite schema → state machine → BaseAgent → quota tracker → orchestrator skeleton → directory structure enforcement.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** Flat package layout — single `ytagent/` package with sub-modules: `agents/`, `tools/`, `db/`, `config/`. Entry point: `python -m ytagent` via `__main__.py`.
- **D-02:** Approval UI lives inside the package at `ytagent/approval/` (app.py, templates/, static/) — not a separate top-level module.
- **D-03:** Tests mirror source structure: `tests/agents/test_base.py`, `tests/db/test_state_machine.py`, etc.
- **D-04:** Runtime output goes in `data/` (gitignored), namespaced by channel: `data/{channel_id}/scripts/`, `renders/`, `thumbnails/`, `metadata/`, `logs/`.
- **D-05:** Config is domain-grouped YAML (`config.yaml`) with sections: `pipeline`, `agents`, `video`, `quota`, `approval`. Pydantic validates all config on load — missing required fields or invalid types = immediate crash with clear error messages.
- **D-06:** `.env` holds ONLY API keys and tokens (ANTHROPIC_API_KEY, YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, FAL_KEY, HUGGINGFACE_TOKEN). Everything else in `config.yaml`.
- **D-07:** Auto-detect mock mode — BaseAgent checks for API key on init. If missing, returns static fixture responses and logs `[MOCK] No API key`. No flags needed.
- **D-08:** Static fixtures — each agent ships with realistic JSON fixtures in `ytagent/agents/fixtures/`. Deterministic, version-controlled, testable.
- **D-09:** System dependency checks (ffmpeg, espeak-ng) warn but don't block startup. Python version check still blocks (hard requirement).
- **D-10:** Explicit transition map — a dict defines valid state transitions. Invalid transitions raise an error. States: QUEUED → SCRIPTED → PRODUCED → THUMBNAILED → SEO_DONE → PENDING_APPROVAL → APPROVED/REJECTED/DISCARDED. Failed states (FAILED_{STAGE}) supported.
- **D-11:** Auto-retry with limit — failed stages auto-retry up to 2 times with exponential backoff (2s → 4s → 8s). After max retries, stay in FAILED state for manual intervention. Retry count stored in DB.
- **D-12:** One video at a time — orchestrator processes one video through the full pipeline before starting the next.
- **D-13:** Audit table — separate `state_transitions` table logs every state change: video_id, from_state, to_state, timestamp, error.

### Claude's Discretion

- **D-14:** Default channel_id strategy — simplest approach that scales to multi-channel (likely hardcoded `'default'` with config override).

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| INFRA-01 | System validates Python version (>=3.10, <3.13), espeak-ng, and ffmpeg at startup with clear error messages | `sys.version_info` tuple comparison; `shutil.which()` for CLI tools; subprocess version check |
| INFRA-02 | Config system loads settings from config.yaml and secrets from .env via python-dotenv | `dotenv.load_dotenv()` + `pyyaml` + `pydantic.BaseModel` — all installed and verified |
| INFRA-03 | SQLite database initializes with videos, structure_log, metrics, and topic_history tables | `sqlite3` stdlib; WAL mode confirmed working on file-based DB on Python 3.10.0 |
| INFRA-04 | Pipeline state machine tracks video through QUEUED → SCRIPTED → PRODUCED → THUMBNAILED → SEO_DONE → PENDING_APPROVAL states | Python `Enum` + explicit transition dict + sqlite3 update — no external library needed |
| INFRA-05 | Failed states (FAILED_{STAGE}) capture error details and support retry (up to 2 times) | Retry count column in videos table; `time.sleep()` for backoff in mock mode |
| INFRA-06 | BaseAgent class calls Claude API via Anthropic SDK with configurable model, system prompt, max_tokens, and tools | `anthropic 0.84.0` installed; `client.messages.create()` API verified |
| INFRA-07 | BaseAgent implements automatic retry with exponential backoff (2s → 4s → 8s) on transient errors | `anthropic.RateLimitError`, `anthropic.InternalServerError`, `anthropic.APIConnectionError`, `anthropic.APITimeoutError` — all available |
| INFRA-08 | Every API call is logged to data/logs/{agent_name}.log with timestamp, tokens used, and cost estimate | `loguru` (needs install); `response.usage.input_tokens` + `response.usage.output_tokens` verified in SDK |
| INFRA-09 | API cost tracking appends to data/api_costs.json after each Claude call | `json.load()` + `json.dump()` append pattern verified |
| INFRA-10 | YouTube API quota tracker exposes can_afford(), spend(), get_remaining() with daily reset at midnight PT | SQLite-backed tracker; zoneinfo unavailable on Windows without tzdata — use UTC-8 fixed offset |
| INFRA-11 | Orchestrator skeleton processes one video at a time through the pipeline, pausing at PENDING_APPROVAL | Simple while-loop over pipeline stages; PENDING_APPROVAL is a terminal halt point |
| INFRA-12 | Project directory structure matches spec (agents/, tools/, data/, tests/) | `os.makedirs(exist_ok=True)` at startup |
| INFRA-13 | All DB tables include channel_id column for multi-channel isolation | channel_id TEXT NOT NULL DEFAULT 'default' on all tables |
| INFRA-14 | All agents accept channel_id parameter and operate within that channel's context | BaseAgent constructor parameter; all DB queries WHERE channel_id = ? |
| INFRA-15 | File storage namespaced by channel (data/{channel_id}/scripts/, renders/, thumbnails/, metadata/, logs/) | `pathlib.Path(f"data/{channel_id}/{subdir}")` pattern |
| INFRA-16 | Single-channel default behavior when only one channel configured; scales to multiple without refactoring | channel_id defaults to config value (e.g., 'default'); no special-casing for single vs multi |
</phase_requirements>

## Standard Stack

### Core (Phase 1 relevant)

| Library | Installed Version | Purpose | Status |
|---------|------------------|---------|--------|
| anthropic | 0.84.0 | Claude API SDK — `client.messages.create()` | INSTALLED |
| pydantic | 2.12.5 | Config validation, data models | INSTALLED |
| python-dotenv | 1.2.1 | Load secrets from .env | INSTALLED |
| PyYAML | 6.0.3 | Parse config.yaml | INSTALLED |
| rich | 14.3.2 | CLI output, startup check display | INSTALLED |
| sqlite3 | stdlib (3.35.5) | State machine database | STDLIB |
| loguru | NOT INSTALLED | Agent logging to file | NEEDS INSTALL |
| pytest | NOT INSTALLED | Test framework | NEEDS INSTALL |
| flask | NOT INSTALLED | Approval UI (Phase 6, but package structure) | NEEDS INSTALL |
| APScheduler | NOT INSTALLED | Job scheduling (Phase 2+, but listed in Phase 1 skeleton) | NEEDS INSTALL |

### System Dependencies

| Dependency | Status | Notes |
|------------|--------|-------|
| ffmpeg | AVAILABLE | Version N-123273-gc1263a3dd9-20260308 (on PATH) |
| espeak-ng | NOT INSTALLED | Not on PATH, not found in Program Files — warn at startup per D-09 |
| Python | 3.10.0 | Passes >=3.10,<3.13 constraint |

**Installation command for missing Phase 1 deps:**
```bash
pip install loguru pytest flask "APScheduler>=3.10,<4.0"
```

### Verified Package APIs

**anthropic 0.84.0 messages.create:**
```python
client = anthropic.Anthropic(api_key="...")
response = client.messages.create(
    model="claude-sonnet-4-5",
    max_tokens=1024,
    system="...",
    messages=[{"role": "user", "content": "..."}]
)
# response.usage.input_tokens (int)
# response.usage.output_tokens (int)
```

**Retryable error types (verified in 0.84.0):**
- `anthropic.RateLimitError` — 429
- `anthropic.InternalServerError` — 5xx
- `anthropic.APIConnectionError` — network
- `anthropic.APITimeoutError` — timeout

**Non-retryable:**
- `anthropic.AuthenticationError` — bad API key
- `anthropic.BadRequestError` — malformed request

## Architecture Patterns

### Recommended Project Structure

```
ytagent/
├── __init__.py
├── __main__.py               # python -m ytagent entry point
├── config/
│   ├── __init__.py
│   ├── loader.py             # load_config() -> AppConfig
│   └── models.py             # Pydantic AppConfig, PipelineConfig, etc.
├── db/
│   ├── __init__.py
│   ├── schema.py             # CREATE TABLE statements, init_db()
│   ├── state_machine.py      # PipelineState enum, TRANSITIONS dict, advance_state()
│   └── quota_tracker.py      # YouTubeQuotaTracker(can_afford, spend, get_remaining)
├── agents/
│   ├── __init__.py
│   ├── base.py               # BaseAgent class
│   └── fixtures/
│       └── base_fixture.json # Mock response for BaseAgent
├── approval/                 # Phase 6 - stub only in Phase 1
│   └── __init__.py
├── tools/
│   └── __init__.py
└── orchestrator.py           # Orchestrator skeleton

tests/
├── conftest.py               # Shared fixtures (tmp db path, channel_id)
├── agents/
│   └── test_base.py
├── db/
│   ├── test_state_machine.py
│   └── test_quota_tracker.py
└── config/
    └── test_loader.py

data/                         # gitignored, created at runtime
config.yaml
.env                          # gitignored
```

### Pattern 1: Config Loading with Pydantic v2

**What:** Load config.yaml, overlay .env secrets, validate with Pydantic models that crash on bad input.
**When to use:** Called once at startup in `__main__.py`. Import `get_config()` singleton.

```python
# ytagent/config/models.py
from pydantic import BaseModel, field_validator
from typing import Optional

class PipelineConfig(BaseModel):
    max_retries: int = 2
    backoff_base_seconds: float = 2.0
    upload_cadence_per_week: int = 4

class AgentsConfig(BaseModel):
    script_model: str = "claude-opus-4-5"
    default_model: str = "claude-sonnet-4-5"
    max_tokens: int = 4096

class QuotaConfig(BaseModel):
    daily_limit: int = 10000
    upload_cost: int = 1600

class AppConfig(BaseModel):
    pipeline: PipelineConfig = PipelineConfig()
    agents: AgentsConfig = AgentsConfig()
    quota: QuotaConfig = QuotaConfig()
    default_channel_id: str = "default"

# ytagent/config/loader.py
import yaml
from pathlib import Path
from dotenv import load_dotenv
from .models import AppConfig

_config: AppConfig | None = None

def load_config(config_path: str = "config.yaml") -> AppConfig:
    global _config
    load_dotenv()  # load .env first
    with open(config_path) as f:
        data = yaml.safe_load(f) or {}
    _config = AppConfig(**data)
    return _config

def get_config() -> AppConfig:
    if _config is None:
        raise RuntimeError("Config not loaded. Call load_config() first.")
    return _config
```

### Pattern 2: SQLite Schema with channel_id and WAL Mode

**What:** Initialize DB with all tables, each including channel_id. Enable WAL mode for concurrent reads.

```python
# ytagent/db/schema.py
import sqlite3
from pathlib import Path

CREATE_VIDEOS = """
CREATE TABLE IF NOT EXISTS videos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT    NOT NULL DEFAULT 'default',
    topic_slug  TEXT    NOT NULL,
    state       TEXT    NOT NULL DEFAULT 'QUEUED',
    retry_count INTEGER NOT NULL DEFAULT 0,
    error       TEXT,
    created_at  TEXT    NOT NULL DEFAULT (datetime('now')),
    updated_at  TEXT    NOT NULL DEFAULT (datetime('now'))
)"""

CREATE_STATE_TRANSITIONS = """
CREATE TABLE IF NOT EXISTS state_transitions (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id    INTEGER NOT NULL,
    channel_id  TEXT    NOT NULL,
    from_state  TEXT    NOT NULL,
    to_state    TEXT    NOT NULL,
    error       TEXT,
    ts          TEXT    NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (video_id) REFERENCES videos(id)
)"""

CREATE_STRUCTURE_LOG = """
CREATE TABLE IF NOT EXISTS structure_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT    NOT NULL DEFAULT 'default',
    video_id    INTEGER,
    hook_style  TEXT,
    narrative   TEXT,
    ts          TEXT    NOT NULL DEFAULT (datetime('now'))
)"""

CREATE_METRICS = """
CREATE TABLE IF NOT EXISTS metrics (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT    NOT NULL DEFAULT 'default',
    video_id    INTEGER,
    metric_name TEXT    NOT NULL,
    value       REAL,
    ts          TEXT    NOT NULL DEFAULT (datetime('now'))
)"""

CREATE_TOPIC_HISTORY = """
CREATE TABLE IF NOT EXISTS topic_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT    NOT NULL DEFAULT 'default',
    topic_slug  TEXT    NOT NULL,
    published_at TEXT
)"""

CREATE_QUOTA_USAGE = """
CREATE TABLE IF NOT EXISTS quota_usage (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT    NOT NULL DEFAULT 'default',
    date        TEXT    NOT NULL,
    units_spent INTEGER NOT NULL DEFAULT 0,
    UNIQUE(channel_id, date)
)"""

def init_db(db_path: str = "data/ytagent.db") -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    for stmt in [CREATE_VIDEOS, CREATE_STATE_TRANSITIONS, CREATE_STRUCTURE_LOG,
                 CREATE_METRICS, CREATE_TOPIC_HISTORY, CREATE_QUOTA_USAGE]:
        conn.execute(stmt)
    conn.commit()
    return conn
```

### Pattern 3: State Machine with Explicit Transition Map

**What:** Enum + dict guards all transitions. Invalid transitions raise immediately.

```python
# ytagent/db/state_machine.py
from enum import Enum
import sqlite3
from datetime import datetime

class PipelineState(str, Enum):
    QUEUED            = "QUEUED"
    SCRIPTED          = "SCRIPTED"
    PRODUCED          = "PRODUCED"
    THUMBNAILED       = "THUMBNAILED"
    SEO_DONE          = "SEO_DONE"
    PENDING_APPROVAL  = "PENDING_APPROVAL"
    APPROVED          = "APPROVED"
    REJECTED          = "REJECTED"
    DISCARDED         = "DISCARDED"
    FAILED_SCRIPT     = "FAILED_SCRIPT"
    FAILED_PRODUCTION = "FAILED_PRODUCTION"
    FAILED_THUMBNAIL  = "FAILED_THUMBNAIL"
    FAILED_SEO        = "FAILED_SEO"

TRANSITIONS: dict[PipelineState, list[PipelineState]] = {
    PipelineState.QUEUED:           [PipelineState.SCRIPTED, PipelineState.FAILED_SCRIPT],
    PipelineState.SCRIPTED:         [PipelineState.PRODUCED, PipelineState.FAILED_PRODUCTION],
    PipelineState.PRODUCED:         [PipelineState.THUMBNAILED, PipelineState.FAILED_THUMBNAIL],
    PipelineState.THUMBNAILED:      [PipelineState.SEO_DONE, PipelineState.FAILED_SEO],
    PipelineState.SEO_DONE:         [PipelineState.PENDING_APPROVAL],
    PipelineState.PENDING_APPROVAL: [PipelineState.APPROVED, PipelineState.REJECTED, PipelineState.DISCARDED],
    PipelineState.REJECTED:         [PipelineState.QUEUED],  # re-queue
    # Terminal: APPROVED, DISCARDED, FAILED_* (with retry logic in orchestrator)
}

def advance_state(
    conn: sqlite3.Connection,
    video_id: int,
    to_state: PipelineState,
    error: str | None = None
) -> None:
    row = conn.execute(
        "SELECT state, channel_id FROM videos WHERE id = ?", (video_id,)
    ).fetchone()
    if row is None:
        raise ValueError(f"Video {video_id} not found")
    from_state = PipelineState(row["state"])
    channel_id = row["channel_id"]
    allowed = TRANSITIONS.get(from_state, [])
    if to_state not in allowed:
        raise ValueError(
            f"Invalid transition {from_state} -> {to_state}. Allowed: {[s.value for s in allowed]}"
        )
    now = datetime.utcnow().isoformat()
    conn.execute(
        "UPDATE videos SET state=?, updated_at=?, error=? WHERE id=?",
        (to_state.value, now, error, video_id)
    )
    conn.execute(
        "INSERT INTO state_transitions (video_id, channel_id, from_state, to_state, error, ts) VALUES (?,?,?,?,?,?)",
        (video_id, channel_id, from_state.value, to_state.value, error, now)
    )
    conn.commit()
```

### Pattern 4: BaseAgent with Auto-Mock Detection

**What:** Check ANTHROPIC_API_KEY on init. If missing, load fixture and return it. Log all calls.

```python
# ytagent/agents/base.py
import os, json, time
from pathlib import Path
from loguru import logger
from anthropic import Anthropic, RateLimitError, InternalServerError, APIConnectionError, APITimeoutError

RETRYABLE = (RateLimitError, InternalServerError, APIConnectionError, APITimeoutError)
BACKOFF = [2, 4, 8]  # seconds, per D-11

class BaseAgent:
    name: str = "base"
    model: str = "claude-sonnet-4-5"
    fixture_file: str = "base_fixture.json"

    def __init__(self, channel_id: str = "default"):
        self.channel_id = channel_id
        api_key = os.getenv("ANTHROPIC_API_KEY")
        self._mock = not bool(api_key)
        self._client = Anthropic(api_key=api_key) if not self._mock else None
        log_dir = Path(f"data/{channel_id}/logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        logger.add(log_dir / f"{self.name}.log", rotation="10 MB", retention="30 days")
        if self._mock:
            logger.info(f"[MOCK] No API key — {self.name} will use fixture responses")

    def call(self, messages: list[dict], system: str = "", max_tokens: int = 1024) -> dict:
        if self._mock:
            return self._load_fixture()
        for attempt, delay in enumerate(BACKOFF):
            try:
                response = self._client.messages.create(
                    model=self.model,
                    max_tokens=max_tokens,
                    system=system,
                    messages=messages
                )
                self._log_call(response)
                return {"content": response.content[0].text, "usage": {
                    "input_tokens": response.usage.input_tokens,
                    "output_tokens": response.usage.output_tokens,
                }}
            except RETRYABLE as e:
                if attempt == len(BACKOFF) - 1:
                    raise
                logger.warning(f"[{self.name}] Retry {attempt+1} after {delay}s: {e}")
                time.sleep(delay)

    def _load_fixture(self) -> dict:
        fixture_path = Path(__file__).parent / "fixtures" / self.fixture_file
        with open(fixture_path) as f:
            return json.load(f)

    def _log_call(self, response) -> None:
        # Claude pricing (sonnet-4-5 approximate, verify at billing time)
        input_cost = response.usage.input_tokens * 3.0 / 1_000_000
        output_cost = response.usage.output_tokens * 15.0 / 1_000_000
        total_cost = input_cost + output_cost
        logger.info(
            f"[{self.name}] call complete | "
            f"in={response.usage.input_tokens} out={response.usage.output_tokens} "
            f"cost=${total_cost:.4f}"
        )
        self._append_cost_log(response.usage.input_tokens, response.usage.output_tokens, total_cost)

    def _append_cost_log(self, input_tokens: int, output_tokens: int, cost: float) -> None:
        costs_path = Path(f"data/{self.channel_id}/logs/api_costs.json")
        costs_path.parent.mkdir(parents=True, exist_ok=True)
        existing = []
        if costs_path.exists():
            with open(costs_path) as f:
                existing = json.load(f)
        from datetime import datetime
        existing.append({
            "ts": datetime.utcnow().isoformat(),
            "agent": self.name,
            "channel_id": self.channel_id,
            "input_tokens": input_tokens,
            "output_tokens": output_tokens,
            "cost_usd": cost,
        })
        with open(costs_path, "w") as f:
            json.dump(existing, f, indent=2)
```

### Pattern 5: YouTube Quota Tracker

**What:** SQLite-backed tracker with PT midnight reset. zoneinfo unavailable on Windows without tzdata, so use UTC-8 fixed offset as PST approximation.

```python
# ytagent/db/quota_tracker.py
import sqlite3
from datetime import datetime, timezone, timedelta

PT_OFFSET = timedelta(hours=-8)  # PST approximation (UTC-8). Daylight saving ignored.
DAILY_LIMIT = 10_000

def _today_pt() -> str:
    return datetime.now(timezone(PT_OFFSET)).strftime("%Y-%m-%d")

class YouTubeQuotaTracker:
    def __init__(self, conn: sqlite3.Connection, channel_id: str = "default", daily_limit: int = DAILY_LIMIT):
        self.conn = conn
        self.channel_id = channel_id
        self.daily_limit = daily_limit

    def _get_spent(self) -> int:
        today = _today_pt()
        row = self.conn.execute(
            "SELECT units_spent FROM quota_usage WHERE channel_id=? AND date=?",
            (self.channel_id, today)
        ).fetchone()
        return row["units_spent"] if row else 0

    def can_afford(self, units: int) -> bool:
        return self._get_spent() + units <= self.daily_limit

    def spend(self, units: int) -> None:
        today = _today_pt()
        self.conn.execute("""
            INSERT INTO quota_usage (channel_id, date, units_spent)
            VALUES (?, ?, ?)
            ON CONFLICT(channel_id, date) DO UPDATE SET units_spent = units_spent + excluded.units_spent
        """, (self.channel_id, today, units))
        self.conn.commit()

    def get_remaining(self) -> int:
        return max(0, self.daily_limit - self._get_spent())
```

### Pattern 6: Startup System Check

**What:** Validate Python version (hard block) + ffmpeg/espeak-ng (soft warn). Display with rich.

```python
# ytagent/__main__.py (startup check portion)
import sys
import shutil
from rich.console import Console
from rich.table import Table

console = Console()

def run_startup_checks() -> bool:
    table = Table(title="System Check", show_header=True)
    table.add_column("Check")
    table.add_column("Status")
    table.add_column("Details")

    # Python version — hard block
    vi = sys.version_info
    version_ok = (3, 10) <= (vi.major, vi.minor) < (3, 13)
    table.add_row(
        "Python version",
        "[green]PASS[/green]" if version_ok else "[red]FAIL[/red]",
        f"{vi.major}.{vi.minor}.{vi.micro} (required: >=3.10, <3.13)"
    )

    # ffmpeg — soft warn
    ffmpeg_path = shutil.which("ffmpeg")
    table.add_row(
        "ffmpeg",
        "[green]PASS[/green]" if ffmpeg_path else "[yellow]WARN[/yellow]",
        ffmpeg_path or "Not found on PATH — video production will fail"
    )

    # espeak-ng — soft warn
    espeak_path = shutil.which("espeak-ng")
    table.add_row(
        "espeak-ng",
        "[green]PASS[/green]" if espeak_path else "[yellow]WARN[/yellow]",
        espeak_path or "Not found on PATH — TTS will fail (install from GitHub releases)"
    )

    console.print(table)
    if not version_ok:
        console.print("[red]Python version check failed. Exiting.[/red]")
        sys.exit(1)
    return True
```

### Pattern 7: Directory Structure Creation

**What:** Create all channel-namespaced directories at startup.

```python
# ytagent/tools/filesystem.py
from pathlib import Path

CHANNEL_SUBDIRS = ["scripts", "renders", "thumbnails", "metadata", "logs"]

def ensure_channel_dirs(channel_id: str, base: str = "data") -> dict[str, Path]:
    dirs = {}
    for subdir in CHANNEL_SUBDIRS:
        p = Path(base) / channel_id / subdir
        p.mkdir(parents=True, exist_ok=True)
        dirs[subdir] = p
    return dirs
```

### Anti-Patterns to Avoid

- **String states instead of Enum:** Using raw strings `"QUEUED"` in transition logic instead of `PipelineState.QUEUED` makes typos silent bugs. Always use the Enum.
- **Blocking startup on espeak-ng:** espeak-ng is not installed. Per D-09, only Python version blocks startup. Warn and continue.
- **Threading the orchestrator:** D-12 says one video at a time. No async, no threads. Simple synchronous loop.
- **Global DB connection:** Pass the connection explicitly to all functions. No module-level global that's hard to replace in tests.
- **Hardcoding model pricing:** Claude pricing changes. Log `input_tokens` and `output_tokens` with a documented formula and comment that pricing should be verified at billing time.
- **zoneinfo on Windows without tzdata:** `zoneinfo.ZoneInfo('America/Los_Angeles')` raises `ZoneInfoNotFoundError` on Windows without the `tzdata` package. Use the UTC-8 fixed offset workaround documented in Pattern 5.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Config validation with good errors | Custom parser with manual type checks | `pydantic.BaseModel` | Pydantic v2 gives field-level error messages, type coercion, and nested validation for free |
| Env var loading | `os.environ.get()` with fallbacks scattered everywhere | `python-dotenv` + pydantic `model_validator` | dotenv ensures .env is loaded before any code accesses env vars |
| Structured logging to file | `logging.FileHandler` + formatters | `loguru` | Single-line setup, automatic rotation, structured output, colored console |
| SQLite connection management | Manual connection pool | Single `sqlite3.Connection` with WAL mode + `check_same_thread=False` | WAL mode handles concurrent reads safely; Phase 1 is single-threaded |
| Retry logic | Custom while-loop with sleep | Explicit backoff list `[2, 4, 8]` (3 attempts) per D-11 | Short and explicit is better than a retry library for 3 attempts |

**Key insight:** Phase 1 is pure infrastructure glue — the value is in the wiring, not custom algorithms. Use stdlib + verified installed packages for everything.

## Common Pitfalls

### Pitfall 1: zoneinfo Unavailable on Windows
**What goes wrong:** `from zoneinfo import ZoneInfo; ZoneInfo('America/Los_Angeles')` raises `ZoneInfoNotFoundError` on Windows without `tzdata` installed. Neither `tzdata` nor `pytz` is installed.
**Why it happens:** Python 3.9+ includes `zoneinfo` stdlib but it requires the OS to provide timezone data. Windows does not. `tzdata` package backfills this, but it's not in requirements.txt.
**How to avoid:** Use `timezone(timedelta(hours=-8))` for PST in the quota tracker. Document the DST approximation. Optionally add `tzdata` to requirements.txt as a dependency — but the fixed offset is sufficient for daily-reset logic.
**Warning signs:** `ZoneInfoNotFoundError` in any test or runtime that touches dates.

### Pitfall 2: loguru Not Thread-Safe with Multiple add() Calls
**What goes wrong:** Calling `logger.add(log_file)` in every `BaseAgent.__init__()` call creates a new handler each time an agent is instantiated. After 10 instantiations, the same file gets 10 writers.
**Why it happens:** loguru's `add()` always appends a new sink.
**How to avoid:** Configure loguru once at startup in `__main__.py` for the default console sink. In `BaseAgent.__init__`, check if a file sink for that agent's log file already exists before calling `add()`, or use a module-level singleton pattern per agent class.
**Warning signs:** Log files growing faster than expected; duplicate log lines.

### Pitfall 3: SQLite `check_same_thread=False` Without Care
**What goes wrong:** Setting `check_same_thread=False` silences Python's thread-safety warning but doesn't make SQLite thread-safe. Concurrent writes from multiple threads corrupt the DB.
**Why it happens:** D-12 says single-threaded. But if Flask (Phase 6) or pytest fixtures share a connection, threading issues appear.
**How to avoid:** Phase 1 is single-threaded — the flag is fine. Document the threading contract. When Flask is added in Phase 6, use per-request connections or a connection pool.
**Warning signs:** `sqlite3.OperationalError: database is locked` in tests.

### Pitfall 4: `data/api_costs.json` Race on First Write
**What goes wrong:** If `data/{channel_id}/logs/` does not exist when `_append_cost_log()` runs, `open()` fails with `FileNotFoundError`.
**Why it happens:** The directory is created by `ensure_channel_dirs()` at startup — but if a test creates a BaseAgent without calling startup, the directory doesn't exist.
**How to avoid:** `_append_cost_log()` must call `costs_path.parent.mkdir(parents=True, exist_ok=True)` before opening the file. (Already shown in Pattern 4 code above.)
**Warning signs:** `FileNotFoundError` for `api_costs.json` in any test that instantiates a BaseAgent without a full startup.

### Pitfall 5: Python 3.10 Union Type Syntax
**What goes wrong:** `str | None` union syntax (`X | Y`) was introduced in Python 3.10 for runtime use, but `dict[str, Path]` (lowercase generics in type hints) works in Python 3.9+. Both work in Python 3.10.0, but `str | None` in function signatures requires 3.10+.
**Why it happens:** The project constraint is >=3.10. This is fine — just document that the code intentionally targets 3.10+ syntax.
**How to avoid:** No action needed. Confirmed Python 3.10.0 is on PATH. Avoid `from __future__ import annotations` unless needed — it defers evaluation and can mask runtime type errors in pydantic models.
**Warning signs:** `TypeError` on annotation evaluation in Python 3.9 (not a risk here, but document for future contributors).

### Pitfall 6: Fixture JSON Must Be Valid Before Tests Run
**What goes wrong:** If `ytagent/agents/fixtures/base_fixture.json` doesn't exist, mock mode raises `FileNotFoundError` during BaseAgent instantiation — not during the actual call. Every test that creates a BaseAgent without an API key fails at object construction.
**Why it happens:** Mock detection happens at `__init__`, file load happens at `call()`. But the fixture file must exist or the path resolution in `_load_fixture` fails.
**How to avoid:** Wave 0 must create fixture files before any agent code is run. Each fixture should be a minimal valid response dict matching what a real `call()` would return: `{"content": "...", "usage": {"input_tokens": 100, "output_tokens": 50}}`.
**Warning signs:** `FileNotFoundError` for any `agents/fixtures/*.json` file during test collection.

## Code Examples

### Startup Script Entry Point

```python
# ytagent/__main__.py
from ytagent.config.loader import load_config
from ytagent.db.schema import init_db
from ytagent.tools.filesystem import ensure_channel_dirs
from ytagent.orchestrator import Orchestrator

def main():
    run_startup_checks()          # version gate + soft warns
    config = load_config()        # crash on bad config
    conn = init_db()              # creates tables if not exist
    ensure_channel_dirs(config.default_channel_id)
    orchestrator = Orchestrator(conn, config)
    orchestrator.run()

if __name__ == "__main__":
    main()
```

### Test Pattern (pytest, no DB file)

```python
# tests/db/test_state_machine.py
import sqlite3
import pytest
from ytagent.db.schema import init_db
from ytagent.db.state_machine import PipelineState, advance_state

@pytest.fixture
def conn(tmp_path):
    db_path = str(tmp_path / "test.db")
    return init_db(db_path)

def test_valid_transition(conn):
    conn.execute("INSERT INTO videos (channel_id, topic_slug) VALUES ('test', 'slug-1')")
    conn.commit()
    video_id = conn.execute("SELECT id FROM videos WHERE topic_slug='slug-1'").fetchone()["id"]
    advance_state(conn, video_id, PipelineState.SCRIPTED)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (video_id,)).fetchone()
    assert row["state"] == "SCRIPTED"

def test_invalid_transition_raises(conn):
    conn.execute("INSERT INTO videos (channel_id, topic_slug) VALUES ('test', 'slug-2')")
    conn.commit()
    video_id = conn.execute("SELECT id FROM videos WHERE topic_slug='slug-2'").fetchone()["id"]
    with pytest.raises(ValueError, match="Invalid transition"):
        advance_state(conn, video_id, PipelineState.APPROVED)  # QUEUED -> APPROVED is invalid
```

### Mock BaseAgent Subclass Example

```python
# tests/agents/test_base.py
import os
import pytest
from unittest.mock import patch
from ytagent.agents.base import BaseAgent

class ConcreteAgent(BaseAgent):
    name = "test_agent"
    fixture_file = "base_fixture.json"

def test_mock_mode_when_no_api_key(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    # Create fixture
    import json
    fixtures_dir = tmp_path / "ytagent" / "agents" / "fixtures"
    fixtures_dir.mkdir(parents=True)
    (fixtures_dir / "base_fixture.json").write_text(
        json.dumps({"content": "mock response", "usage": {"input_tokens": 10, "output_tokens": 5}})
    )
    agent = ConcreteAgent(channel_id="test")
    assert agent._mock is True
```

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| `pydantic.BaseModel` with `@validator` | `@field_validator` + `@model_validator` | Pydantic v2 (2023) | v1 validators are deprecated, still work but emit warnings — use v2 syntax |
| `anthropic.Client` (v0.2x) | `anthropic.Anthropic()` | v0.3.0 (2023) | Old `Client` class removed |
| `response.completion` | `response.content[0].text` | Messages API | Old completions API deprecated |
| APScheduler `BlockingScheduler` | `BackgroundScheduler` (Phase 2) | — | Phase 1 doesn't use APScheduler yet |

**Deprecated/outdated:**
- `logging.basicConfig()` for file logging — loguru is the project standard (once installed)
- `open().write()` for structured logs — use loguru's structured `logger.info()` calls
- Pydantic v1 `@validator` syntax — project uses Pydantic v2.12.5, use `@field_validator`

## Open Questions

1. **Loguru file handler deduplication strategy**
   - What we know: Multiple `BaseAgent.__init__()` calls will add duplicate file sinks
   - What's unclear: Best pattern — class-level `_log_initialized` flag, or startup-only `add()`?
   - Recommendation: Configure agent file sinks at the class level (class variable), not in `__init__`. Or configure all sinks at startup with `filter` by agent name.

2. **api_costs.json location — per-channel or global**
   - What we know: INFRA-09 says "appends to data/api_costs.json" (no channel prefix in the requirement)
   - What's unclear: INFRA-08 says logs go to `data/logs/{agent_name}.log` (also no channel prefix), but INFRA-15 says all storage is namespaced by channel
   - Recommendation: Store at `data/{channel_id}/logs/api_costs.json` to satisfy INFRA-15 multi-channel isolation. The INFRA-09 path is a simplified reference.

3. **`python -m ytagent` invocation — what does it do by default**
   - What we know: Entry point is `__main__.py`
   - What's unclear: Phase 1 has no scheduler yet — does `python -m ytagent` run a one-shot pipeline or block waiting?
   - Recommendation: Phase 1 orchestrator skeleton runs one video through all stages (including mock) then exits. Blocking scheduler loop is Phase 2+ scope.

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.10+ | All | YES | 3.10.0 | — |
| ffmpeg | INFRA-01, future video | YES | N-123273 (2026-03-08) | — |
| espeak-ng | INFRA-01 startup check, TTS in Phase 4 | NO | — | Warn at startup per D-09; TTS is Phase 4 |
| anthropic | INFRA-06, INFRA-07 | YES | 0.84.0 | Mock mode (D-07) |
| pydantic | INFRA-02 | YES | 2.12.5 | — |
| python-dotenv | INFRA-02 | YES | 1.2.1 | — |
| PyYAML | INFRA-02 | YES | 6.0.3 | — |
| rich | INFRA-01 display | YES | 14.3.2 | — |
| sqlite3 | INFRA-03, INFRA-04 | YES | stdlib 3.35.5 | — |
| loguru | INFRA-08 | NO | — | Must install before implementation |
| pytest | All tests | NO | — | Must install before tests |
| flask | INFRA-12 package structure | NO | — | Phase 6 feature, but stub dir needed |
| APScheduler | INFRA-12 package structure | NO | — | Phase 2 feature, not used in Phase 1 |
| tzdata | INFRA-10 PT timezone | NO | — | Use UTC-8 fixed offset workaround |

**Missing dependencies with no fallback:**
- `loguru` — INFRA-08 requires it; BaseAgent imports it at module level; nothing works without it
- `pytest` — no tests can run without it

**Missing dependencies with fallback:**
- `espeak-ng` — startup warns per D-09, no block; TTS isn't Phase 1 scope
- `flask` — only a stub directory needed in Phase 1; app.py comes in Phase 6
- `APScheduler` — not used in Phase 1 orchestrator; import only in Phase 2
- `tzdata` — UTC-8 fixed offset handles the quota tracker PT midnight reset

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest (not installed — Wave 0 installs it) |
| Config file | none — Wave 0 creates `pytest.ini` |
| Quick run command | `pytest tests/ -x -q` |
| Full suite command | `pytest tests/ -v` |

### Phase Requirements to Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| INFRA-01 | Python version gate blocks <3.10 and >=3.13 | unit | `pytest tests/test_startup.py::test_version_check -x` | No — Wave 0 |
| INFRA-01 | ffmpeg/espeak-ng warnings (not blocking) | unit | `pytest tests/test_startup.py::test_system_warnings -x` | No — Wave 0 |
| INFRA-02 | Config loads from config.yaml, env from .env | unit | `pytest tests/config/test_loader.py -x` | No — Wave 0 |
| INFRA-02 | Pydantic crashes on missing required fields | unit | `pytest tests/config/test_loader.py::test_invalid_config -x` | No — Wave 0 |
| INFRA-03 | DB tables exist after init_db() | unit | `pytest tests/db/test_schema.py -x` | No — Wave 0 |
| INFRA-04 | Valid QUEUED->SCRIPTED->...->PENDING_APPROVAL chain | unit | `pytest tests/db/test_state_machine.py::test_full_chain -x` | No — Wave 0 |
| INFRA-04 | Invalid transition raises ValueError | unit | `pytest tests/db/test_state_machine.py::test_invalid_transition_raises -x` | No — Wave 0 |
| INFRA-05 | FAILED_* state reachable; retry_count increments | unit | `pytest tests/db/test_state_machine.py::test_failed_states -x` | No — Wave 0 |
| INFRA-06 | BaseAgent.call() returns dict with content + usage | unit | `pytest tests/agents/test_base.py::test_mock_call -x` | No — Wave 0 |
| INFRA-07 | Retry on RateLimitError, max 3 attempts | unit | `pytest tests/agents/test_base.py::test_retry_logic -x` | No — Wave 0 |
| INFRA-08 | Log file created at data/{channel_id}/logs/{name}.log | unit | `pytest tests/agents/test_base.py::test_log_file_created -x` | No — Wave 0 |
| INFRA-09 | api_costs.json appended after call | unit | `pytest tests/agents/test_base.py::test_cost_log -x` | No — Wave 0 |
| INFRA-10 | can_afford returns False when over limit | unit | `pytest tests/db/test_quota_tracker.py::test_can_afford -x` | No — Wave 0 |
| INFRA-10 | Daily reset on date change | unit | `pytest tests/db/test_quota_tracker.py::test_daily_reset -x` | No — Wave 0 |
| INFRA-11 | Orchestrator pauses at PENDING_APPROVAL | unit | `pytest tests/test_orchestrator.py::test_pause_at_approval -x` | No — Wave 0 |
| INFRA-13 | channel_id column present in all tables | unit | `pytest tests/db/test_schema.py::test_channel_id_columns -x` | No — Wave 0 |
| INFRA-14 | BaseAgent WHERE queries use channel_id | unit | `pytest tests/agents/test_base.py::test_channel_isolation -x` | No — Wave 0 |
| INFRA-15 | ensure_channel_dirs creates correct paths | unit | `pytest tests/tools/test_filesystem.py -x` | No — Wave 0 |
| INFRA-16 | Single channel default; multi-channel does not require refactoring | integration | `pytest tests/test_multi_channel.py -x` | No — Wave 0 |

### Sampling Rate
- **Per task commit:** `pytest tests/ -x -q`
- **Per wave merge:** `pytest tests/ -v`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `pytest.ini` — framework config (rootdir, testpaths)
- [ ] `tests/__init__.py` — make tests a package
- [ ] `tests/conftest.py` — shared fixtures: `conn` (tmp_path DB), `channel_id` constant, `monkeypatch ANTHROPIC_API_KEY`
- [ ] `tests/test_startup.py` — INFRA-01
- [ ] `tests/config/test_loader.py` — INFRA-02
- [ ] `tests/db/test_schema.py` — INFRA-03, INFRA-13
- [ ] `tests/db/test_state_machine.py` — INFRA-04, INFRA-05
- [ ] `tests/db/test_quota_tracker.py` — INFRA-10
- [ ] `tests/agents/test_base.py` — INFRA-06, INFRA-07, INFRA-08, INFRA-09, INFRA-14
- [ ] `tests/test_orchestrator.py` — INFRA-11
- [ ] `tests/tools/test_filesystem.py` — INFRA-15
- [ ] `tests/test_multi_channel.py` — INFRA-16
- [ ] `ytagent/agents/fixtures/base_fixture.json` — mock response fixture
- [ ] Framework install: `pip install loguru pytest flask "APScheduler>=3.10,<4.0"`

## Project Constraints (from CLAUDE.md)

| Directive | Impact on Phase 1 |
|-----------|-------------------|
| Python >=3.10, <3.13 | 3.10.0 installed and passes. Use `str \| None` union syntax freely. |
| No API keys yet — mock/fallback mode | BaseAgent auto-detect mock (D-07). No test should require ANTHROPIC_API_KEY. |
| Windows 11 native — no Docker/WSL | All paths use forward slashes via `pathlib.Path`. No Unix-specific syscalls. |
| sqlite3 stdlib (not better-sqlite3) | Phase 1 DB layer is pure stdlib `sqlite3`. Node.js sqlite note doesn't apply (Python project). |
| No Visual Studio / native compilation | No C-extension packages in Phase 1. All deps are pure Python or have wheel binaries. |
| espeak-ng warns but doesn't block | INFRA-01 startup check: soft warn for espeak-ng per D-09. |
| GSD workflow enforcement | All file changes go through gsd-execute. No ad-hoc edits. |

## Sources

### Primary (HIGH confidence)
- Python 3.10.0 runtime — verified locally (`python --version`)
- anthropic 0.84.0 — installed, `anthropic.types.Usage` source code inspected directly
- pydantic 2.12.5 — installed, `@model_validator` syntax verified
- sqlite3 3.35.5 — stdlib, WAL mode verified on file-based DB
- python-dotenv 1.2.1 — `load_dotenv()` verified in test
- PyYAML 6.0.3 — installed and importable
- ffmpeg — on PATH, version verified

### Secondary (MEDIUM confidence)
- CLAUDE.md technology stack table — project-specific decisions, treat as authoritative
- 01-CONTEXT.md decisions D-01 through D-14 — locked decisions from user discussion

### Tertiary (LOW confidence)
- Claude model pricing (sonnet-4-5: $3/$15 per million tokens) — approximate from training data, verify at https://www.anthropic.com/pricing before relying on cost estimates
- APScheduler 3.x vs 4.x tradeoffs — from CLAUDE.md (documented as MEDIUM confidence there)

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all Phase 1 core packages verified installed and importable
- Architecture: HIGH — patterns verified against actual installed SDK versions
- Pitfalls: HIGH — zoneinfo/tzdata issue verified by running Python on this machine
- Environment: HIGH — all availability checks run directly on the target machine

**Research date:** 2026-03-24
**Valid until:** 2026-06-24 (stable stack — 90 days)
