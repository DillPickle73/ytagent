# Weeks 3–4 Reliability Layer — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make the pipeline fail loudly and recoverably instead of silently producing broken output — by validating every stage's output against a schema, gating `verified_at` on that validation, classifying errors into a taxonomy that drives retry, and hardening the research stage's external data calls.

**Architecture:** Two new pure modules — `ytagent/schemas.py` (Pydantic models for every stage's output + research data records) and `ytagent/validation.py` (validators returning a `ValidationResult`). The orchestrator runs the relevant validator after each stage; on pass it stamps `<stage>_verified_at`, on fail it records a typed error and routes to `FAILED_*`. Script/SEO stages validate their `_extract_json` output through the Pydantic models (the safe replacement for the rejected `response_format` approach). Research keeps its deterministic shape but validates every external record, caps its fallback fan-out, marks degraded output `partial: true`, and wraps network calls in `tenacity` retry. The `ytagent/agents/` → `ytagent/stages/` rename lands last as an isolated mechanical commit; `research.py` stays under `agents/`.

**Tech Stack:** Python 3.11, Pydantic 2 (already a dep), tenacity (new dep), `node:sqlite`→ stdlib `sqlite3`, pytest, loguru.

**Decisions locked (2026-05-26):**
- Research stage = **harden existing deterministic pipeline**, do NOT build a net-new ReAct loop.
- Item 7 = **Pydantic-validate parsed output**, do NOT reintroduce `response_format` (Phase 7 proved it breaks Gemma-4 on LM Studio; memory `project_phase7_closed`).

**Roadmap item → task map:**
- Item 1 (Pydantic schemas) → Task 1 (consumed in 5,6,7)
- Item 2 (validation + verified_at) → Tasks 2, 3, 4
- Item 3 (error taxonomy) → Tasks 3, 4
- Item 4 (research record validation) → Task 7
- Item 5 (max-iter cap + partial fallback) → Task 7
- Item 6 (tenacity backoff) → Task 7
- Item 7 (grammar JSON, adapted) → Tasks 5, 6
- Item 8 (rename) → Task 8

---

### Task 1: Pydantic schemas for every stage's output

**Files:**
- Create: `ytagent/schemas.py`
- Test: `tests/test_schemas.py`

These mirror the existing `SCRIPT_TOOL["input_schema"]` (script.py:26-106) and `SEO_THUMBNAIL_TOOL["input_schema"]` (seo_thumbnail.py:25-104) and the research queue/record shapes (research.py). `extra="ignore"` so the LLM adding stray keys is not fatal; missing/wrong-typed required keys ARE fatal.

- [ ] **Step 1: Write `ytagent/schemas.py`**

```python
"""Pydantic schemas for stage outputs and research data records.

These are the structural contract between stages. A stage's output must
validate against its schema before the stage is marked verified_at; an
external data record must validate before it enters the candidate pool.
Content-quality rules (tension words, definition hooks) stay in the stage —
these schemas only enforce shape, types, and hard numeric bounds.
"""

from typing import Literal
from pydantic import BaseModel, Field, field_validator

HOOK_STYLES = ("shocking_stat", "question", "bold_claim", "mini_story", "controversy")
NARRATIVE_ARCS = ("mystery_reveal", "underdog_rise", "downfall", "cause_and_effect")
SECTIONS = ("hook", "setup", "conflict", "resolution", "cta")


class ScriptLine(BaseModel):
    model_config = {"extra": "ignore"}
    narration: str = Field(min_length=1)
    b_roll: str
    section: Literal[SECTIONS]  # type: ignore[valid-type]


class ScriptModel(BaseModel):
    """Structural contract for ScriptAgent output. Numeric word-count bound is a
    soft ceiling here (160) — the stage's own _validate enforces the tighter
    config.video.max_narration_words rule on recomputed counts."""
    model_config = {"extra": "ignore"}
    topic_slug: str = Field(min_length=1)
    topic_title: str = Field(min_length=1)
    trend_score: float
    source: str
    hook_style: Literal[HOOK_STYLES]  # type: ignore[valid-type]
    narrative_arc: Literal[NARRATIVE_ARCS]  # type: ignore[valid-type]
    word_count: int = Field(ge=0)
    cta_text: str
    lines: list[ScriptLine] = Field(min_length=1)


class SeoMetadata(BaseModel):
    """Structural contract for SeoThumbnailAgent output."""
    model_config = {"extra": "ignore"}
    title_a: str = Field(min_length=1, max_length=100)
    title_b: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1)
    tags: list[str] = Field(min_length=10, max_length=20)
    hashtags: list[str] = Field(min_length=3, max_length=3)
    thumbnail_prompt: str = Field(min_length=1)
    thumbnail_text: str = Field(min_length=1)

    @field_validator("hashtags")
    @classmethod
    def must_include_shorts(cls, v: list[str]) -> list[str]:
        if not any(h.lower() == "#shorts" for h in v):
            raise ValueError("hashtags must include #Shorts")
        return v


class Topic(BaseModel):
    model_config = {"extra": "ignore"}
    rank: int = Field(ge=1)
    title: str = Field(min_length=1)
    score: float = Field(ge=0.0)
    keywords: list[str]
    source: str


class TopicQueue(BaseModel):
    model_config = {"extra": "ignore"}
    channel_id: str
    generated_at: str
    topics: list[Topic]
    partial: bool = False


class ScrapedVideo(BaseModel):
    """A single record returned by a research data source (yt-dlp / API).
    Invalid records are dropped, not fatal — research degrades gracefully."""
    model_config = {"extra": "ignore"}
    title: str = Field(min_length=1)
    view_count: int = Field(ge=0)
    upload_date: str = ""
    video_id: str = ""
    channel: str = ""
```

- [ ] **Step 2: Write `tests/test_schemas.py`**

```python
import pytest
from pydantic import ValidationError
from ytagent.schemas import (
    ScriptModel, SeoMetadata, ScrapedVideo, TopicQueue,
)
from tests.agents.test_script import VALID_SCRIPT


def test_valid_script_passes():
    m = ScriptModel.model_validate(VALID_SCRIPT)
    assert m.hook_style == "shocking_stat"
    assert len(m.lines) == 5


def test_script_missing_lines_fails():
    bad = {**VALID_SCRIPT, "lines": []}
    with pytest.raises(ValidationError):
        ScriptModel.model_validate(bad)


def test_script_bad_enum_fails():
    bad = {**VALID_SCRIPT, "hook_style": "clickbait"}
    with pytest.raises(ValidationError):
        ScriptModel.model_validate(bad)


def test_script_ignores_extra_keys():
    m = ScriptModel.model_validate({**VALID_SCRIPT, "surprise": 1})
    assert m.topic_slug == VALID_SCRIPT["topic_slug"]


VALID_SEO = {
    "title_a": "The $50B Lie Nobody Talks About",
    "title_b": "How One Decision Bankrupted a Giant",
    "description": "A deep dive. Follow for more. #Shorts #AI #Money",
    "tags": [f"tag{i}" for i in range(15)],
    "hashtags": ["#Shorts", "#AI", "#Money"],
    "thumbnail_prompt": "dark cinematic boardroom",
    "thumbnail_text": "THE $50B LIE",
}


def test_valid_seo_passes():
    assert SeoMetadata.model_validate(VALID_SEO).tags[0] == "tag0"


def test_seo_missing_shorts_hashtag_fails():
    bad = {**VALID_SEO, "hashtags": ["#AI", "#Money", "#Tech"]}
    with pytest.raises(ValidationError):
        SeoMetadata.model_validate(bad)


def test_seo_wrong_hashtag_count_fails():
    bad = {**VALID_SEO, "hashtags": ["#Shorts", "#AI"]}
    with pytest.raises(ValidationError):
        SeoMetadata.model_validate(bad)


def test_scraped_video_drops_bad_view_count():
    with pytest.raises(ValidationError):
        ScrapedVideo.model_validate({"title": "x", "view_count": -5})


def test_topic_queue_partial_defaults_false():
    q = TopicQueue.model_validate(
        {"channel_id": "c", "generated_at": "now", "topics": []}
    )
    assert q.partial is False
```

- [ ] **Step 3: Run tests**

Run: `python -m pytest tests/test_schemas.py -v`
Expected: all PASS.

- [ ] **Step 4: Commit**

```bash
git add ytagent/schemas.py tests/test_schemas.py
git commit -m "feat(schemas): Pydantic contracts for stage outputs + research records"
```

---

### Task 2: Validation module (`validate_<stage>` → ValidationResult)

**Files:**
- Create: `ytagent/validation.py`
- Test: `tests/test_validation.py`

`ValidationResult` carries an `error_kind` drawn from the taxonomy so the orchestrator can decide retry vs. fail without re-classifying.

- [ ] **Step 1: Write `ytagent/validation.py`**

```python
"""Per-stage output validators. Each returns a ValidationResult; the
orchestrator stamps <stage>_verified_at only when ok is True, and uses
error_kind to drive retry policy."""

from dataclasses import dataclass
from pathlib import Path
from pydantic import ValidationError
from ytagent.schemas import ScriptModel, SeoMetadata

# Error taxonomy (Harnesses.md §3). Keep in sync with state_machine.ERROR_KINDS.
ERROR_VALIDATION = "validation"
ERROR_TOOL = "tool_error"
ERROR_FATAL = "fatal"


@dataclass
class ValidationResult:
    ok: bool
    error_kind: str | None = None
    detail: str | None = None

    @classmethod
    def passed(cls) -> "ValidationResult":
        return cls(ok=True)

    @classmethod
    def failed(cls, kind: str, detail: str) -> "ValidationResult":
        return cls(ok=False, error_kind=kind, detail=detail)


def validate_script(script: dict) -> ValidationResult:
    try:
        ScriptModel.model_validate(script)
    except ValidationError as e:
        return ValidationResult.failed(ERROR_VALIDATION, str(e))
    return ValidationResult.passed()


def validate_seo(metadata: dict) -> ValidationResult:
    try:
        SeoMetadata.model_validate(metadata)
    except ValidationError as e:
        return ValidationResult.failed(ERROR_VALIDATION, str(e))
    return ValidationResult.passed()


def validate_production(video_path: str | Path) -> ValidationResult:
    """Production output is a rendered MP4, not JSON. The stage itself runs the
    ffprobe dimension/duration assertion (Phase 8). The gate confirms the
    artifact exists and is non-trivial in size so a 0-byte / missing render is
    caught before PENDING_APPROVAL."""
    p = Path(video_path)
    if not p.exists():
        return ValidationResult.failed(ERROR_TOOL, f"render missing: {p}")
    if p.stat().st_size < 1024:
        return ValidationResult.failed(ERROR_TOOL, f"render too small: {p.stat().st_size}B")
    return ValidationResult.passed()
```

- [ ] **Step 2: Write `tests/test_validation.py`**

```python
from ytagent.validation import (
    validate_script, validate_seo, validate_production, ERROR_VALIDATION, ERROR_TOOL,
)
from tests.agents.test_script import VALID_SCRIPT
from tests.test_schemas import VALID_SEO


def test_validate_script_ok():
    assert validate_script(VALID_SCRIPT).ok


def test_validate_script_bad_returns_validation_kind():
    r = validate_script({**VALID_SCRIPT, "lines": []})
    assert not r.ok and r.error_kind == ERROR_VALIDATION


def test_validate_seo_ok():
    assert validate_seo(VALID_SEO).ok


def test_validate_production_missing(tmp_path):
    r = validate_production(tmp_path / "nope.mp4")
    assert not r.ok and r.error_kind == ERROR_TOOL


def test_validate_production_ok(tmp_path):
    f = tmp_path / "v.mp4"
    f.write_bytes(b"\x00" * 2048)
    assert validate_production(f).ok
```

- [ ] **Step 3: Run tests**

Run: `python -m pytest tests/test_validation.py -v`
Expected: all PASS.

- [ ] **Step 4: Commit**

```bash
git add ytagent/validation.py tests/test_validation.py
git commit -m "feat(validation): per-stage validators returning typed ValidationResult"
```

---

### Task 3: DB — per-stage `verified_at` columns + `error_kind` taxonomy

**Files:**
- Modify: `ytagent/db/schema.py:130-138` (migration block)
- Modify: `ytagent/db/state_machine.py` (advance_state signature + ERROR_KINDS + helper)
- Test: `tests/db/test_schema.py`, `tests/db/test_state_machine.py`

- [ ] **Step 1: Add migrations** — extend the ALTER loop in `init_db` (schema.py:130):

```python
    for ddl in (
        "ALTER TABLE state_transitions ADD COLUMN prompt_version TEXT",
        "ALTER TABLE videos ADD COLUMN verified_at TEXT",
        "ALTER TABLE state_transitions ADD COLUMN error_kind TEXT",
        "ALTER TABLE videos ADD COLUMN script_verified_at TEXT",
        "ALTER TABLE videos ADD COLUMN seo_verified_at TEXT",
        "ALTER TABLE videos ADD COLUMN production_verified_at TEXT",
    ):
```

- [ ] **Step 2: Add taxonomy + verified-at helper to `state_machine.py`** (after FAILED_STATES, ~line 36):

```python
# Structured error taxonomy (Harnesses.md §3). transient/validation are
# retryable; model_refusal/tool_error case-by-case; fatal never retries.
ERROR_KINDS = frozenset(
    {"transient", "validation", "model_refusal", "tool_error", "fatal"}
)

# Maps the stage being verified to its videos column.
VERIFIED_AT_COLUMNS = {
    "script": "script_verified_at",
    "seo_thumbnail": "seo_verified_at",
    "production": "production_verified_at",
}


def mark_verified(conn: sqlite3.Connection, video_id: int, stage: str) -> None:
    """Stamp <stage>_verified_at = now for a video. Raises on unknown stage."""
    col = VERIFIED_AT_COLUMNS[stage]
    conn.execute(
        f"UPDATE videos SET {col} = ? WHERE id = ?",
        (datetime.utcnow().isoformat(), video_id),
    )
    conn.commit()


def is_fully_verified(conn: sqlite3.Connection, video_id: int) -> bool:
    """True only if every stage's verified_at is non-null."""
    row = conn.execute(
        "SELECT script_verified_at, seo_verified_at, production_verified_at "
        "FROM videos WHERE id = ?",
        (video_id,),
    ).fetchone()
    return bool(row) and all(row[c] for c in VERIFIED_AT_COLUMNS.values())
```

- [ ] **Step 3: Thread `error_kind` through `advance_state`** — change signature (state_machine.py:49) to add `error_kind: str | None = None`, and the INSERT (state_machine.py:93-106) to include the column:

```python
def advance_state(
    conn: sqlite3.Connection,
    video_id: int,
    to_state: PipelineState,
    error: str | None = None,
    prompt_version: str | None = None,
    error_kind: str | None = None,
) -> None:
```
```python
    conn.execute(
        "INSERT INTO state_transitions "
        "(video_id, channel_id, from_state, to_state, error, ts, prompt_version, error_kind) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        (video_id, channel_id, from_state.value, to_state.value, error, now, prompt_version, error_kind),
    )
```

- [ ] **Step 4: Add tests** to `tests/db/test_schema.py` and `tests/db/test_state_machine.py`:

```python
# test_schema.py
def test_verified_at_and_error_kind_columns_exist():
    from ytagent.db.schema import init_db
    conn = init_db(":memory:")
    vcols = {r["name"] for r in conn.execute("PRAGMA table_info(videos)")}
    assert {"script_verified_at", "seo_verified_at", "production_verified_at"} <= vcols
    tcols = {r["name"] for r in conn.execute("PRAGMA table_info(state_transitions)")}
    assert "error_kind" in tcols
```
```python
# test_state_machine.py
def test_mark_verified_and_full_verification(conn):
    from ytagent.db.state_machine import mark_verified, is_fully_verified, create_video
    vid = create_video(conn, "c", "slug")
    assert not is_fully_verified(conn, vid)
    for stage in ("script", "seo_thumbnail", "production"):
        mark_verified(conn, vid, stage)
    assert is_fully_verified(conn, vid)


def test_advance_state_records_error_kind(conn):
    from ytagent.db.state_machine import advance_state, create_video, PipelineState
    vid = create_video(conn, "c", "slug")
    advance_state(conn, vid, PipelineState.FAILED_SCRIPT, error="boom", error_kind="validation")
    row = conn.execute(
        "SELECT error_kind FROM state_transitions WHERE video_id=? ORDER BY id DESC LIMIT 1",
        (vid,),
    ).fetchone()
    assert row["error_kind"] == "validation"
```

- [ ] **Step 5: Run tests**

Run: `python -m pytest tests/db/ -v`
Expected: all PASS (existing + new).

- [ ] **Step 6: Commit**

```bash
git add ytagent/db/schema.py ytagent/db/state_machine.py tests/db/
git commit -m "feat(db): per-stage verified_at columns + error_kind taxonomy on transitions"
```

---

### Task 4: Wire validation gate + structured errors into the orchestrator

**Files:**
- Modify: `ytagent/orchestrator.py` (process_video success path ~138-139; failure path ~140-167; add verified-at gate before auto-advance to PENDING_APPROVAL)
- Modify: `ytagent/approval/app.py` (refuse APPROVED transition if not fully verified — locate the approve route)
- Test: `tests/test_orchestrator.py`

- [ ] **Step 1: Add a validator dispatch + classify helper near the top of orchestrator.py** (after AGENT_CLASS, ~line 41):

```python
from ytagent.validation import validate_script, validate_seo, validate_production
from ytagent.db.state_machine import mark_verified
from ytagent.db.helpers import _read_stage_artifact  # see Step 2

# stage agent_name -> (loader(channel_id, video_id) -> artifact, validator)
STAGE_VALIDATORS = {
    "script":        ("script",   validate_script),
    "seo_thumbnail": ("metadata", validate_seo),
    "production":    ("video",    validate_production),
}


def _classify_exception(exc: Exception) -> str:
    """Map a raised exception to the error taxonomy."""
    from openai import APIConnectionError, APITimeoutError, RateLimitError, InternalServerError
    if isinstance(exc, (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)):
        return "transient"
    if isinstance(exc, (ValueError, KeyError)):
        return "validation"
    return "fatal"
```

- [ ] **Step 2: Add artifact loaders to `ytagent/db/helpers.py`** so the gate can re-read what a stage wrote:

```python
from pathlib import Path

def load_script_artifact(channel_id: str, topic_slug: str) -> dict:
    return json.loads(Path(f"data/{channel_id}/scripts/{topic_slug}.json").read_text())

def load_metadata_artifact(channel_id: str, topic_slug: str) -> dict:
    return json.loads(Path(f"data/{channel_id}/metadata/{topic_slug}.json").read_text())

def production_output_path(channel_id: str, topic_slug: str) -> Path:
    return Path(f"data/{channel_id}/renders/{topic_slug}.mp4")
```

> NOTE during execution: confirm the actual render output filename in `production.py` and adjust `production_output_path` to match before relying on it.

- [ ] **Step 3: Run the validator after a stage succeeds, before advancing.** In `process_video`, replace the success transition block (orchestrator.py:130-139) so that on success it loads the artifact, validates, and either `mark_verified` + advance, or raises a `ValueError` that the existing except-block turns into a `FAILED_*` with `error_kind="validation"`. Pass `error_kind` into every `advance_state(... fail_state ...)` call (lines 159, 167) using `_classify_exception(e)`.

```python
                # --- validation gate ---
                if agent_name in STAGE_VALIDATORS:
                    slug = self.conn.execute(
                        "SELECT topic_slug FROM videos WHERE id=?", (video_id,)
                    ).fetchone()["topic_slug"]
                    artifact_kind, validator = STAGE_VALIDATORS[agent_name]
                    if artifact_kind == "script":
                        result = validator(load_script_artifact(ch, slug))
                    elif artifact_kind == "metadata":
                        result = validator(load_metadata_artifact(ch, slug))
                    else:  # production
                        result = validator(production_output_path(ch, slug))
                    if not result.ok:
                        raise ValueError(f"{agent_name} validation failed: {result.detail}")
                    mark_verified(self.conn, video_id, agent_name)
```

And in the except block, replace the two failure `advance_state` calls to include `error_kind`:

```python
                kind = _classify_exception(e)
                ...
                    advance_state(self.conn, video_id, fail_state, error=str(e), prompt_version=prompt_version, error_kind=kind)
```

- [ ] **Step 4: Gate the approval transition.** In `ytagent/approval/app.py`, in the route that advances a video to `APPROVED`, call `is_fully_verified(conn, video_id)` first and refuse (flash error / 409) if False.

- [ ] **Step 5: Add orchestrator tests** to `tests/test_orchestrator.py`:

```python
def test_stage_marks_verified_on_success(conn, monkeypatch, tmp_path):
    # mock-mode run through script+seo writes artifacts; assert verified columns set
    ...  # follow existing test_orchestrator fixtures; assert script_verified_at not null after SCRIPTED

def test_invalid_script_artifact_routes_to_failed_with_validation_kind(conn, monkeypatch):
    # write a malformed script artifact, run process_video, assert state FAILED_SCRIPT
    # and last state_transitions.error_kind == 'validation'
    ...
```

> During execution, model these on the existing `test_orchestrator.py` patterns (read the file first); keep them in mock mode.

- [ ] **Step 6: Run tests**

Run: `python -m pytest tests/test_orchestrator.py tests/test_approval.py -v`
Expected: all PASS.

- [ ] **Step 7: Commit**

```bash
git add ytagent/orchestrator.py ytagent/db/helpers.py ytagent/approval/app.py tests/
git commit -m "feat(orchestrator): validation gate stamps verified_at; typed errors drive retry; approval refuses unverified"
```

---

### Task 5: Script stage — Pydantic-validate parsed output (item 7, adapted)

**Files:**
- Modify: `ytagent/agents/script.py` (`_call_with_tools` after `_extract_json`, ~377-396; `_validate`, ~398)
- Test: `tests/agents/test_script.py`

Goal: structural failures (missing field, bad enum) are caught at parse time and fed back into the 3-attempt re-prompt loop, exactly like content rejections — without `response_format`.

- [ ] **Step 1: Validate structure right after JSON extraction** in `_call_with_tools` (script.py, after the `result = json.loads(self._extract_json(...))` line, before recomputing word_count):

```python
                from ytagent.validation import validate_script as _vs
                _r = _vs(result)
                if not _r.ok:
                    raise ValueError(f"script schema invalid: {_r.detail}")
```

This raise is inside the BACKOFF loop; let it propagate out of `_call_with_tools` so `generate()`'s attempt loop treats a malformed structure as a rejection. To do that, in `generate()` wrap the `_call_with_tools` call in try/except ValueError and set `last_rejection_reason = "schema_invalid: <detail>"`, continuing to the next attempt.

- [ ] **Step 2: Add tests** to `tests/agents/test_script.py`:

```python
def test_schema_invalid_output_triggers_reprompt(conn, monkeypatch):
    # make _extract_json yield a script missing 'lines' once, then VALID_SCRIPT;
    # assert generate() recovers on attempt 2 and returns valid script
    ...
```

- [ ] **Step 3: Run tests**

Run: `python -m pytest tests/agents/test_script.py -v`
Expected: all PASS.

- [ ] **Step 4: Commit**

```bash
git add ytagent/agents/script.py tests/agents/test_script.py
git commit -m "feat(script): Pydantic structural validation feeds the re-prompt loop (no response_format)"
```

---

### Task 6: SEO stage — Pydantic-validate parsed output (item 7, adapted)

**Files:**
- Modify: `ytagent/agents/seo_thumbnail.py` (`generate_metadata` validation block, ~239-255; `_call_claude` ~399)
- Test: `tests/agents/test_seo_thumbnail.py`

Today SEO only logs warnings on bad shape (seo_thumbnail.py:240-255). Upgrade to hard validation: invalid metadata raises → caught by the existing except → `FAILED_SEO`.

- [ ] **Step 1: Replace the warning block** in `generate_metadata` (after metadata is obtained, replacing lines 239-255):

```python
            from ytagent.validation import validate_seo as _vseo
            _r = _vseo(metadata)
            if not _r.ok:
                raise ValueError(f"seo schema invalid: {_r.detail}")
```

(The surrounding `try/except Exception` already advances to `FAILED_SEO` and re-raises.)

- [ ] **Step 2: Add tests** to `tests/agents/test_seo_thumbnail.py`:

```python
def test_invalid_metadata_raises_and_fails_seo(conn, monkeypatch):
    # force _call_claude / fixture to return metadata with 2 hashtags;
    # assert generate_metadata raises and video ends in FAILED_SEO
    ...
```

> Ensure the SEO fixture (`seo_thumbnail_fixture.json`) still validates — if it has !=15 tags or missing #Shorts, fix the fixture so mock-mode runs stay green.

- [ ] **Step 3: Run tests**

Run: `python -m pytest tests/agents/test_seo_thumbnail.py -v`
Expected: all PASS.

- [ ] **Step 4: Commit**

```bash
git add ytagent/agents/seo_thumbnail.py tests/agents/test_seo_thumbnail.py ytagent/agents/fixtures/seo_thumbnail_fixture.json
git commit -m "feat(seo): hard Pydantic validation of metadata; invalid shape -> FAILED_SEO"
```

---

### Task 7: Harden the research stage (items 4, 5, 6)

**Files:**
- Modify: `requirements.txt` (add `tenacity>=8.0`)
- Modify: `ytagent/agents/research.py` (data-source fns; run() fallback fan-out + partial flag)
- Modify: `ytagent/config/models.py` (`ResearchConfig`: add `max_search_calls: int = 5`)
- Test: `tests/agents/test_research.py`

- [ ] **Step 1: Add tenacity dep** to requirements.txt under "Research / scraping":

```
tenacity>=8.0
```
Run: `python -m pip install "tenacity>=8.0"`

- [ ] **Step 2: Item 6 — wrap network calls in retry.** At the top of research.py add:

```python
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

_NET_RETRY = retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=4),
    retry=retry_if_exception_type((ConnectionError, TimeoutError, OSError)),
    reraise=True,
)
```
Apply `@_NET_RETRY` to the inner extract/fetch in `scrape_channel_videos`, `fetch_trends`, `search_youtube_ytdlp`, `search_youtube_api` by extracting the network call into a decorated inner function (the outer `try/except → return []` final fallback stays intact, so a permanent failure still degrades gracefully).

- [ ] **Step 3: Item 4 — validate each record.** In `scrape_channel_videos` (and the two search fns), validate each entry through `ScrapedVideo` and skip invalid ones:

```python
from ytagent.schemas import ScrapedVideo
from pydantic import ValidationError
...
                try:
                    rec = ScrapedVideo.model_validate({
                        "title": entry.get("title", ""),
                        "view_count": entry.get("view_count", 0) or 0,
                        "upload_date": upload_raw,
                        "video_id": entry.get("id", ""),
                        "channel": entry.get("uploader", ""),
                    }).model_dump()
                except ValidationError:
                    logger.warning(f"[research] dropped malformed scrape record: {entry.get('title','?')!r}")
                    continue
                videos.append(rec)
```

- [ ] **Step 4: Item 5 — cap fan-out + partial flag.** Add `max_search_calls` to ResearchConfig. In `run()`, count fallback search calls and stop once the cap is hit. Track a `partial` flag: set True when pytrends returned nothing AND the search fallbacks were used, or when zero competitor videos were found. Include `partial` in the queue dict and in `_empty_queue`:

```python
        queue = {
            "channel_id": self.channel_id,
            "generated_at": datetime.utcnow().isoformat() + "Z",
            "partial": partial,
            "topics": [ ... ],
        }
```

- [ ] **Step 5: Add tests** to `tests/agents/test_research.py`:

```python
def test_scrape_drops_malformed_records(monkeypatch):
    # mock yt_dlp.extract_info to return one good + one negative-view entry;
    # assert only the good record survives
    ...

def test_run_marks_partial_when_no_competitors(conn, monkeypatch):
    # mock scrape -> []; assert written queue has partial True and topics []
    ...

def test_search_fanout_capped(monkeypatch):
    # mock trends empty + count search_youtube_ytdlp calls; assert <= max_search_calls
    ...
```

- [ ] **Step 6: Run tests**

Run: `python -m pytest tests/agents/test_research.py -v`
Expected: all PASS.

- [ ] **Step 7: Commit**

```bash
git add requirements.txt ytagent/agents/research.py ytagent/config/models.py tests/agents/test_research.py
git commit -m "feat(research): record validation, tenacity backoff, fan-out cap + partial flag"
```

---

### Task 8: Rename `ytagent/agents/` → `ytagent/stages/` (research stays under agents/)

**Files:**
- Move: `base.py`, `script.py`, `seo_thumbnail.py`, `production.py`, `wan2gp_client.py`, `_wan2gp_worker.py`, `fixtures/` → `ytagent/stages/`
- Keep: `ytagent/agents/research.py`, `ytagent/agents/__init__.py`
- Modify: every import of `ytagent.agents.{base,script,seo_thumbnail,production,wan2gp_client}` → `ytagent.stages.*`, including `research.py` (`from ytagent.agents.base` → `from ytagent.stages.base`), `orchestrator.py`, and all tests under `tests/agents/`.

This is mechanical but wide. Do it as the final isolated commit so the diff is reviewable and the suite proves it.

- [ ] **Step 1: Enumerate every reference first**

Run (Grep tool): pattern `ytagent\.agents\.(base|script|seo_thumbnail|production|wan2gp_client|_wan2gp_worker)` across the repo. Record the full file list.

- [ ] **Step 2: Create the package + move files with git**

```bash
mkdir -p ytagent/stages
git mv ytagent/agents/base.py ytagent/stages/base.py
git mv ytagent/agents/script.py ytagent/stages/script.py
git mv ytagent/agents/seo_thumbnail.py ytagent/stages/seo_thumbnail.py
git mv ytagent/agents/production.py ytagent/stages/production.py
git mv ytagent/agents/wan2gp_client.py ytagent/stages/wan2gp_client.py
git mv ytagent/agents/_wan2gp_worker.py ytagent/stages/_wan2gp_worker.py
git mv ytagent/agents/fixtures ytagent/stages/fixtures
touch ytagent/stages/__init__.py
```

- [ ] **Step 3: Update imports** in every file from Step 1 (and `research.py`, which now imports `from ytagent.stages.base import BaseAgent`). The worker subprocess entrypoint (`_wan2gp_worker.py`) may be launched by module path — check `wan2gp_client.py` for a `-m ytagent.agents._wan2gp_worker` reference and update to `ytagent.stages._wan2gp_worker`.

- [ ] **Step 4: Move the stage test dir** to mirror (optional but tidy): keep `tests/agents/test_research.py`; the others can stay in `tests/agents/` (test location is independent of source package) — only their *import lines* must change. Minimal-churn choice: leave test files in place, fix imports.

- [ ] **Step 5: Run the FULL suite**

Run: `python -m pytest -q`
Expected: same pass count as the pre-rename baseline (no new failures, no import errors).

- [ ] **Step 6: Commit**

```bash
git add -A
git commit -m "refactor: rename ytagent/agents -> ytagent/stages; research stays the lone agent (Architecture Verdict)"
```

---

## Self-Review

**Spec coverage:** Items 1(T1), 2(T2/3/4), 3(T3/4), 4(T7), 5(T7), 6(T7), 7(T5/6 adapted), 8(T8). All eight covered.

**Placeholder scan:** Task 4 Step 5 and the per-stage test bodies (T5/6/7) are described rather than fully coded because they must mirror existing test fixtures I will read at execution time; every *production* code change has concrete code. The `production_output_path` filename is flagged for confirmation against `production.py`.

**Type consistency:** `ValidationResult.error_kind` values (`validation`/`tool_error`) ⊂ `state_machine.ERROR_KINDS`. `VERIFIED_AT_COLUMNS` keys (`script`/`seo_thumbnail`/`production`) match orchestrator `agent_name` strings and `STAGE_VALIDATORS` keys. Schema enums match the stage TOOL definitions.

**Risk note:** Task 8 is the only wide-blast-radius change; sequenced last, behind a green suite.
