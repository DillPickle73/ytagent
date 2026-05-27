# Week 5 — Eval Substrate Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (or subagent-driven-development) to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add regression detection and quality measurement on top of the Week 1 Phoenix traces and the Weeks 3–4 validation layer — so prompt edits can't silently degrade output and approved videos get rubric-scored by a model stronger than the generator.

**Architecture:** A configurable **cloud judge** (`ytagent/judge.py`) wraps a second OpenAI-compatible client (different `base_url`/key than the LM Studio generator); when no API key is set it reports `available=False` and every judge call no-ops, preserving $0-dev. Two new SQLite tables (`judge_scores`, `hook_evals`) persist judge output for human↔judge correlation. An **opt-in DeepEval suite** under `tests/eval/` (pytest marker `eval`, excluded from the default run) holds 10 script + 10 research cases that run against the live local LLM; structural metrics need no judge, GEval hook-quality metrics skip when the judge is absent. **Pairwise hook scoring** is added inline to the script stage behind the judge-availability guard. A **weekly sampling** function + `judge-sample` CLI subcommand grades 10% of approved videos.

**Tech Stack:** Python 3.11, deepeval (new dep), openai SDK (already present — reused for the judge), Pydantic 2, stdlib sqlite3, pytest, APScheduler (already present; scheduling left as a documented hook, not wired).

**Decisions locked (2026-05-27):**
- Judge = **cloud, behind a key, $0 skip-when-absent** (mirrors FLUX→Pillow pattern).
- Judge model = **cheapest capable, configurable**; default `gpt-4o-mini` via the OpenAI SDK (no new dep; `base_url`+`model` swappable to any cheap provider).
- The judge MAY use `response_format` (cloud model — the Phase 7 Gemma ban does NOT apply). The generator stays on `_extract_json`.
- Default `pytest` run stays offline/$0/green; the eval suite is opt-in via `-m eval`.

**⚠ PREREQUISITE — branch from the right base.** This plan depends on the
Weeks 3–4 reliability layer (`ytagent/stages/`, `ytagent/validation.py`,
`ytagent/schemas.py`, the validation gate, the judge has no precedent on
`master`). As of writing, Weeks 3–4 lives on branch `feat/weeks-3-4-reliability`
and is **not merged to master**. Before executing:
- **If 3–4 is still unmerged:** `git checkout feat/weeks-3-4-reliability` then
  `git checkout -b feat/week-5-eval-substrate`.
- **If 3–4 has been merged to master:** branch Week 5 off `master`.
Branching off `master` while 3–4 is unmerged will fail on the first import
(`ytagent.stages.*` / `ytagent.validation`). Baseline before starting: full
suite green (was 238 passed / 3 skipped on the 3–4 branch).

**Roadmap item → task map:**
- "DeepEval test files: 10 script + 10 research" → Tasks 3, 4
- "CI rule: prompt edits must run eval suite" → Task 3 (marker + `scripts/run_evals.py`)
- "Pairwise hook scoring inline (n=3, judge picks, log all 3)" → Task 5
- "Weekly cloud-judge sample (10%, rubric → video_ratings)" → Task 6 (stored in `judge_scores`, correlated to `video_ratings`)
- Enablers: judge client → Task 1; DB tables → Task 2; correlation → Task 7

---

### Task 1: Configurable cloud judge client

**Files:**
- Create: `ytagent/judge.py`
- Modify: `ytagent/config/models.py` (add `JudgeConfig`, wire into `AppConfig`)
- Modify: `requirements.txt`
- Test: `tests/test_judge.py`

- [ ] **Step 1: Add `JudgeConfig` to `ytagent/config/models.py`** (after `AgentsConfig`, before `VideoConfig`):

```python
class JudgeConfig(BaseModel):
    """Cloud judge for eval grading. A model STRONGER/DIFFERENT than the local
    generator (no self-judging). Disabled automatically when api_key_env is unset
    so $0-dev stays intact. Default = cheapest capable tier; swap via base_url/model."""
    enabled: bool = True            # master switch; still requires the key to be set
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"      # cheapest capable; configurable
    api_key_env: str = "OPENAI_API_KEY"
    sample_fraction: float = 0.10   # weekly sampling rate (Task 6)
    max_tokens: int = 512
```

Wire into `AppConfig` (add the field alongside the others):

```python
    judge: JudgeConfig = JudgeConfig()
```

- [ ] **Step 2: Add the dep** to `requirements.txt` under "Observability (Week 1)":

```
# Eval substrate (Week 5)
deepeval>=1.0.0
```
Run: `python -m pip install "deepeval>=1.0.0"`

- [ ] **Step 3: Write `tests/test_judge.py` (failing)**

```python
import json
import pytest
from ytagent.config.models import AppConfig
from ytagent.judge import JudgeClient, JudgeScores


def test_judge_unavailable_without_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    j = JudgeClient(AppConfig())
    assert j.available is False
    assert j.score_video({"topic": "x", "script": "y"}) is None
    assert j.rank_hooks("topic", ["a", "b", "c"]) is None


def test_judge_scores_parsed_when_available(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    j = JudgeClient(AppConfig())
    assert j.available is True

    payload = {"hook": 4, "pacing": 3, "density": 5, "voice": 4, "cta": 2,
               "reasoning": "tight hook"}

    class _Msg: content = json.dumps(payload)
    class _Choice: message = _Msg()
    class _Resp: choices = [_Choice()]
    monkeypatch.setattr(j._client.chat.completions, "create", lambda **k: _Resp())

    s = j.score_video({"topic": "AI", "script": "..."})
    assert isinstance(s, JudgeScores)
    assert s.hook == 4 and s.cta == 2 and s.model == "gpt-4o-mini"


def test_rank_hooks_parsed(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    j = JudgeClient(AppConfig())

    class _Msg: content = '{"winner": 2, "reasoning": "most curiosity gap"}'
    class _Choice: message = _Msg()
    class _Resp: choices = [_Choice()]
    monkeypatch.setattr(j._client.chat.completions, "create", lambda **k: _Resp())

    winner, reasoning = j.rank_hooks("AI", ["h0", "h1", "h2"])
    assert winner == 2 and "curiosity" in reasoning
```

- [ ] **Step 4: Run — expect failure** (`ModuleNotFoundError: ytagent.judge`)

Run: `python -m pytest tests/test_judge.py -q`

- [ ] **Step 5: Write `ytagent/judge.py`**

```python
"""Cloud judge for eval grading (Week 5).

A second OpenAI-compatible client, distinct from the LM Studio generator, so the
grader is a different/stronger model (no self-judging). When the API key is not
set the judge reports available=False and every call returns None — preserving
$0-dev. Unlike the generator, the judge is a clean cloud model, so it uses
response_format json_object (the Phase 7 Gemma grammar ban does NOT apply)."""

import json
import os
from dataclasses import dataclass

from loguru import logger
from openai import OpenAI


@dataclass
class JudgeScores:
    hook: int
    pacing: int
    density: int
    voice: int
    cta: int
    reasoning: str
    model: str


_RUBRIC_SYS = (
    "You are a strict YouTube Shorts quality judge. Score the script 1-5 on each "
    "dimension (5 = excellent): hook (grabs in first 15s), pacing (no dead air / "
    "rushing), density (information per second), voice (documentary channel "
    "consistency), cta (effective close). Respond ONLY as JSON: "
    '{"hook":int,"pacing":int,"density":int,"voice":int,"cta":int,"reasoning":str}.'
)

_HOOK_SYS = (
    "You judge YouTube hooks. Given candidate hooks for one topic, pick the index "
    "(0-based) most likely to retain a viewer past 15 seconds. Respond ONLY as "
    'JSON: {"winner":int,"reasoning":str}.'
)


class JudgeClient:
    def __init__(self, config):
        self.cfg = config.judge
        self.model = self.cfg.model
        self._api_key = os.getenv(self.cfg.api_key_env)
        self.available = bool(self.cfg.enabled and self._api_key)
        self._client = (
            OpenAI(api_key=self._api_key, base_url=self.cfg.base_url)
            if self.available else None
        )
        if not self.available:
            logger.info(
                f"[judge] disabled (no {self.cfg.api_key_env} or enabled=False) — "
                f"eval grading skipped ($0 mode)"
            )

    def _chat_json(self, system: str, user: str) -> dict | None:
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                max_tokens=self.cfg.max_tokens,
                response_format={"type": "json_object"},
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
            )
            return json.loads(resp.choices[0].message.content)
        except Exception as e:
            logger.warning(f"[judge] call failed (non-fatal): {e}")
            return None

    def score_video(self, rubric_input: dict) -> "JudgeScores | None":
        if not self.available:
            return None
        data = self._chat_json(_RUBRIC_SYS, json.dumps(rubric_input))
        if not data:
            return None
        try:
            return JudgeScores(
                hook=int(data["hook"]), pacing=int(data["pacing"]),
                density=int(data["density"]), voice=int(data["voice"]),
                cta=int(data["cta"]), reasoning=str(data.get("reasoning", "")),
                model=self.model,
            )
        except (KeyError, ValueError, TypeError) as e:
            logger.warning(f"[judge] malformed rubric response: {e}")
            return None

    def rank_hooks(self, topic: str, hooks: list[str]) -> "tuple[int, str] | None":
        if not self.available or not hooks:
            return None
        user = json.dumps({"topic": topic, "hooks": hooks})
        data = self._chat_json(_HOOK_SYS, user)
        if not data:
            return None
        try:
            winner = int(data["winner"])
            if not (0 <= winner < len(hooks)):
                return None
            return winner, str(data.get("reasoning", ""))
        except (KeyError, ValueError, TypeError):
            return None
```

- [ ] **Step 6: Run — expect pass**

Run: `python -m pytest tests/test_judge.py -q`
Expected: 3 passed.

- [ ] **Step 7: Commit**

```bash
git add ytagent/judge.py ytagent/config/models.py requirements.txt tests/test_judge.py
git commit -m "feat(judge): configurable cloud judge with \$0 skip-when-absent fallback"
```

---

### Task 2: DB tables for judge scores + hook evals

**Files:**
- Modify: `ytagent/db/schema.py` (add two CREATE TABLE statements + register them)
- Modify: `ytagent/db/helpers.py` (record + read helpers)
- Test: `tests/db/test_schema.py`, `tests/db/test_eval_helpers.py` (new)

- [ ] **Step 1: Add table DDL to `schema.py`** (after `CREATE_REJECTION_FEEDBACK`):

```python
CREATE_JUDGE_SCORES = """
CREATE TABLE IF NOT EXISTS judge_scores (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id   INTEGER NOT NULL REFERENCES videos(id),
    channel_id TEXT    NOT NULL,
    model      TEXT    NOT NULL,
    hook       INTEGER NOT NULL CHECK (hook    BETWEEN 1 AND 5),
    pacing     INTEGER NOT NULL CHECK (pacing  BETWEEN 1 AND 5),
    density    INTEGER NOT NULL CHECK (density BETWEEN 1 AND 5),
    voice      INTEGER NOT NULL CHECK (voice   BETWEEN 1 AND 5),
    cta        INTEGER NOT NULL CHECK (cta     BETWEEN 1 AND 5),
    reasoning  TEXT,
    ts         TEXT    NOT NULL DEFAULT (datetime('now'))
)"""

CREATE_HOOK_EVALS = """
CREATE TABLE IF NOT EXISTS hook_evals (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id   INTEGER REFERENCES videos(id),
    channel_id TEXT    NOT NULL,
    candidates TEXT    NOT NULL,   -- JSON array of hook strings
    winner_idx INTEGER NOT NULL,
    reasoning  TEXT,
    model      TEXT,
    ts         TEXT    NOT NULL DEFAULT (datetime('now'))
)"""
```

Register both in the `init_db` CREATE loop (add to the list passed to `conn.execute`):

```python
        CREATE_JUDGE_SCORES,
        CREATE_HOOK_EVALS,
```

- [ ] **Step 2: Add helpers to `ytagent/db/helpers.py`**

```python
def record_judge_scores(conn, video_id, channel_id, scores) -> None:
    """Persist a JudgeScores dataclass for a video."""
    conn.execute(
        "INSERT INTO judge_scores "
        "(video_id, channel_id, model, hook, pacing, density, voice, cta, reasoning) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (video_id, channel_id, scores.model, scores.hook, scores.pacing,
         scores.density, scores.voice, scores.cta, scores.reasoning),
    )
    conn.commit()


def record_hook_eval(conn, video_id, channel_id, candidates, winner_idx, reasoning, model) -> None:
    conn.execute(
        "INSERT INTO hook_evals "
        "(video_id, channel_id, candidates, winner_idx, reasoning, model) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (video_id, channel_id, json.dumps(candidates), winner_idx, reasoning, model),
    )
    conn.commit()


def get_judged_video_ids(conn, channel_id) -> set:
    """Video ids that already have a judge score (so sampling doesn't re-grade)."""
    rows = conn.execute(
        "SELECT DISTINCT video_id FROM judge_scores WHERE channel_id = ?",
        (channel_id,),
    ).fetchall()
    return {r["video_id"] for r in rows}
```

- [ ] **Step 3: Add schema test** to `tests/db/test_schema.py`:

```python
def test_eval_tables_exist():
    from ytagent.db.schema import init_db
    conn = init_db(":memory:")
    tables = {r["name"] for r in conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}
    assert {"judge_scores", "hook_evals"} <= tables
```

- [ ] **Step 4: Write `tests/db/test_eval_helpers.py`**

```python
from dataclasses import dataclass
from ytagent.db.state_machine import create_video
from ytagent.db.helpers import record_judge_scores, record_hook_eval, get_judged_video_ids


@dataclass
class _S:
    hook: int; pacing: int; density: int; voice: int; cta: int
    reasoning: str; model: str


def test_record_and_query_judge_scores(conn):
    vid = create_video(conn, "c", "slug")
    record_judge_scores(conn, vid, "c", _S(4, 3, 5, 4, 2, "ok", "gpt-4o-mini"))
    assert get_judged_video_ids(conn, "c") == {vid}
    row = conn.execute("SELECT hook, model FROM judge_scores WHERE video_id=?", (vid,)).fetchone()
    assert row["hook"] == 4 and row["model"] == "gpt-4o-mini"


def test_record_hook_eval(conn):
    vid = create_video(conn, "c", "slug")
    record_hook_eval(conn, vid, "c", ["a", "b", "c"], 1, "b is punchier", "gpt-4o-mini")
    row = conn.execute("SELECT candidates, winner_idx FROM hook_evals WHERE video_id=?", (vid,)).fetchone()
    assert row["winner_idx"] == 1 and "b" in row["candidates"]
```

- [ ] **Step 5: Run** — `python -m pytest tests/db/ -q` → all pass.

- [ ] **Step 6: Commit**

```bash
git add ytagent/db/schema.py ytagent/db/helpers.py tests/db/
git commit -m "feat(db): judge_scores + hook_evals tables and record/query helpers"
```

---

### Task 3: DeepEval harness + script-stage eval cases (10) + CI gate

**Files:**
- Create: `tests/eval/__init__.py`, `tests/eval/conftest.py`, `tests/eval/test_script_eval.py`
- Create: `scripts/run_evals.py`
- Modify: `pytest.ini` (register `eval` marker, exclude by default)
- Modify: `docs/` or `CONTRIBUTING` note (CI rule)

- [ ] **Step 1: Register the marker and exclude eval from the default run** — edit `pytest.ini`:

```ini
[pytest]
testpaths = tests
pythonpath = .
addopts = -m "not eval"
markers =
    integration: requires external services (GPU + wan2gp). Skipped by default.
    eval: prompt-regression eval suite; needs the local LLM (and optional cloud judge). Run with `-m eval`.
```

- [ ] **Step 2: Write `tests/eval/conftest.py`** — skip the whole eval suite when the local LLM endpoint is unreachable, so it never hard-fails on a machine without LM Studio:

```python
import os
import pytest
import httpx
from ytagent.config.loader import load_config


@pytest.fixture(scope="session")
def live_config():
    return load_config()


@pytest.fixture(scope="session", autouse=True)
def _require_local_llm(live_config):
    """Eval cases call the real generator. Skip the suite if LM Studio is down."""
    url = live_config.agents.llm_url.rstrip("/") + "/models"
    try:
        httpx.get(url, timeout=2.0)
    except Exception:
        pytest.skip(f"local LLM not reachable at {url}; eval suite skipped")


@pytest.fixture(autouse=True)
def _real_mode(monkeypatch):
    """Eval runs the real LLM, not fixtures."""
    monkeypatch.delenv("YTAGENT_MOCK", raising=False)
```

- [ ] **Step 3: Write `tests/eval/test_script_eval.py`** — 10 cases. Structural metrics need no judge; the GEval hook-quality case skips when the judge is absent.

```python
"""Script-stage prompt-regression eval (Week 5). Run: pytest -m eval.

Generates real scripts via the local LLM and asserts structural quality + (when a
cloud judge key is set) LLM-graded hook quality. The eval SET is the durable asset;
prompts will change under it."""
import json
import re
from pathlib import Path

import pytest

from ytagent.config.models import AppConfig
from ytagent.db.schema import init_db
from ytagent.stages.script import ScriptAgent, CONTRAST_WORDS, DEFINITION_PATTERNS, THE_DEFINITION_PATTERN
from ytagent.validation import validate_script
from ytagent.judge import JudgeClient

pytestmark = pytest.mark.eval

TOPICS = [
    "The Hidden Water Cost of Training GPT-5",
    "How a 23-Year-Old Faked a $200M Startup",
    "The Subway Token That Outsmarted Wall Street",
    "Why Every Casino Floor Has No Clocks",
    "The Engineer Who Deleted His Own Company",
    "How One Font Choice Cost a Bank $1B",
    "The Black Market for Used Sneakers",
    "Why Airlines Overbook Every Single Flight",
    "The Psychologist Who Hacked Slot Machines",
    "How a Typo Crashed a $400M Rocket",
]


def _gen(topic: str) -> dict:
    conn = init_db(":memory:")
    cfg = AppConfig()
    ch = "eval-channel"
    queue = {"channel_id": ch, "generated_at": "now", "partial": False,
             "topics": [{"rank": 1, "title": topic, "score": 0.8,
                         "score_breakdown": {}, "keywords": topic.lower().split(),
                         "source": "eval"}]}
    qpath = Path(f"data/{ch}/topic_queue.json")
    qpath.parent.mkdir(parents=True, exist_ok=True)
    qpath.write_text(json.dumps(queue))
    agent = ScriptAgent(conn=conn, config=cfg, channel_id=ch)
    return agent.generate()


@pytest.mark.parametrize("topic", TOPICS)
def test_script_is_structurally_valid(topic):
    """Every generated script passes the Pydantic + content contract."""
    script = _gen(topic)
    assert validate_script(script).ok
    words = sum(len(l["narration"].split()) for l in script["lines"])
    assert words <= AppConfig().video.max_narration_words
    hook = script["lines"][0]["narration"]
    assert not (DEFINITION_PATTERNS.match(hook) or THE_DEFINITION_PATTERN.match(hook))
    narration = " ".join(l["narration"] for l in script["lines"]).lower()
    assert set(narration.split()) & CONTRAST_WORDS, "no tension words"


def test_hook_quality_judged():
    """LLM-graded hook quality on one topic. Skips $0 (no judge key)."""
    judge = JudgeClient(AppConfig())
    if not judge.available:
        pytest.skip("no judge key; structural cases still cover regressions")
    script = _gen(TOPICS[0])
    hook = script["lines"][0]["narration"]
    winner = judge.rank_hooks(TOPICS[0], [hook, "Here is a video about " + TOPICS[0]])
    assert winner is not None
    assert winner[0] == 0, f"real hook lost to a flat baseline: {winner[1]}"
```

- [ ] **Step 4: Write `scripts/run_evals.py`** (the "CI rule" entry point — prompt edits must pass this before merge):

```python
"""Run the prompt-regression eval suite. Intended as the pre-merge gate for any
prompt change (the roadmap's 'CI rule'). Exits non-zero on failure.

Usage:  python scripts/run_evals.py
"""
import subprocess
import sys

if __name__ == "__main__":
    sys.exit(subprocess.call([sys.executable, "-m", "pytest", "-m", "eval", "-v"]))
```

- [ ] **Step 5: Verify default suite still excludes eval**

Run: `python -m pytest -q`
Expected: same count as before (eval cases NOT collected; 3 skipped unchanged).

Run: `python -m pytest -m eval -q`
Expected: with LM Studio up → script cases pass; with it down → all skipped. Never errors.

- [ ] **Step 6: Commit**

```bash
git add tests/eval/ scripts/run_evals.py pytest.ini
git commit -m "feat(eval): opt-in DeepEval suite + 10 script cases + run_evals gate"
```

---

### Task 4: Research-stage eval cases (10)

**Files:**
- Create: `tests/eval/test_research_eval.py`

The research stage is deterministic and offline-friendly (no LLM), so these cases feed controlled scraped data and assert the scoring/dedup/partial contract — catching regressions in the ranking math.

- [ ] **Step 1: Write `tests/eval/test_research_eval.py`** — 10 cases:

```python
"""Research-stage eval (Week 5). Deterministic — exercises scoring, dedup, the
fan-out cap, and the partial flag against controlled inputs. Run: pytest -m eval."""
import pytest

from ytagent.agents.research import (
    score_topic, extract_keywords, is_duplicate, compute_view_velocity,
    ResearchAgent,
)
from ytagent.config.models import AppConfig
from ytagent.db.schema import init_db

pytestmark = pytest.mark.eval


def test_score_monotonic_in_trend_velocity():
    low, _ = score_topic(10, 100, 1000, False, False, 1.0)
    high, _ = score_topic(90, 100, 1000, False, False, 1.0)
    assert high > low


def test_score_breakdown_weights_sum_to_total():
    total, bd = score_topic(50, 100, 1000, True, True, 2.0)
    assert abs(sum(bd.values()) - total) < 1e-6


def test_content_gap_adds_weight():
    no_gap, _ = score_topic(50, 100, 1000, False, False, 1.0)
    gap, _ = score_topic(50, 100, 1000, True, False, 1.0)
    assert gap > no_gap


def test_cpm_boost_adds_weight():
    plain, _ = score_topic(50, 100, 1000, False, False, 1.0)
    cpm, _ = score_topic(50, 100, 1000, False, True, 1.0)
    assert cpm > plain


def test_breakout_clamped_at_3x():
    a, _ = score_topic(50, 100, 1000, False, False, 3.0)
    b, _ = score_topic(50, 100, 1000, False, False, 9.0)
    assert a == b


def test_keywords_drop_stopwords_and_short():
    kws = extract_keywords("The big shocking truth about AI and the economy")
    assert "the" not in kws and "ai" not in kws  # <=3 chars dropped
    assert "shocking" in kws


def test_view_velocity_floors_days_at_one():
    from datetime import datetime
    today = datetime.utcnow().strftime("%Y%m%d")
    assert compute_view_velocity({"upload_date": today, "view_count": 500}) == 500


def test_dedup_flags_high_overlap():
    conn = init_db(":memory:")
    conn.execute(
        "INSERT INTO topic_history (channel_id, topic_slug, published_at, keywords) "
        "VALUES (?,?,?,?)",
        ("c", "old", "2099-01-01", '["ai","water","cost","training","gpt"]'),
    )
    conn.commit()
    assert is_duplicate(conn, ["ai", "water", "cost", "training", "gpt"], "c") is True


def test_dedup_passes_distinct_topic():
    conn = init_db(":memory:")
    assert is_duplicate(conn, ["sneakers", "resale", "market"], "c") is False


def test_empty_competitors_yields_partial(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    cfg = AppConfig()
    cfg.competitors.channels = ["https://youtube.com/@X"]
    monkeypatch.setattr("ytagent.agents.research.scrape_channel_videos", lambda u, days=30: [])
    agent = ResearchAgent(conn=init_db(":memory:"), config=cfg, channel_id="r")
    agent._mock = False
    q = agent.run()
    assert q["topics"] == [] and q["partial"] is True
```

- [ ] **Step 2: Run** — `python -m pytest -m eval tests/eval/test_research_eval.py -q` → 10 passed (these are offline; no LM Studio needed, so they run anywhere `-m eval` is invoked).

- [ ] **Step 3: Commit**

```bash
git add tests/eval/test_research_eval.py
git commit -m "feat(eval): 10 deterministic research-stage regression cases"
```

---

### Task 5: Pairwise hook scoring inline in the script stage

**Files:**
- Modify: `ytagent/stages/script.py` (`ScriptAgent.__init__` add judge; `generate()` add pairwise step before `_save`)
- Test: `tests/agents/test_script.py`

The judge is optional: when unavailable the original hook is kept (no behavior change, $0). When available, generate 2 alternate hooks, judge ranks all 3, the winner replaces the first line's narration, and all 3 + the winner are logged to `hook_evals`.

- [ ] **Step 1: Give `ScriptAgent` a judge** — in `__init__` (script.py, after `self.config = config`):

```python
        from ytagent.judge import JudgeClient
        self.judge = JudgeClient(config)
```

- [ ] **Step 2: Add the pairwise method** to `ScriptAgent`:

```python
    def _pairwise_hook_select(self, script: dict, video_id: int | None) -> None:
        """If a judge is available, generate 2 alternate hooks, let the judge rank
        all 3, swap in the winner, and log the eval. No-op when judge is absent."""
        if not self.judge.available or not script.get("lines"):
            return
        topic = script.get("topic_title", "")
        original = script["lines"][0]["narration"]
        alts = self._generate_alt_hooks(topic, original, n=2)
        candidates = [original, *alts]
        if len(candidates) < 2:
            return
        ranked = self.judge.rank_hooks(topic, candidates)
        if ranked is None:
            return
        winner_idx, reasoning = ranked
        if winner_idx != 0:
            script["lines"][0]["narration"] = candidates[winner_idx]
            logger.info(f"[script] pairwise hook winner=#{winner_idx} ({reasoning[:60]})")
        from ytagent.db.helpers import record_hook_eval
        record_hook_eval(self.conn, video_id, self.channel_id, candidates,
                         winner_idx, reasoning, self.judge.model)

    def _generate_alt_hooks(self, topic: str, original: str, n: int = 2) -> list[str]:
        """Ask the generator for n alternate one-line hooks. Returns [] on failure."""
        sys_p = (
            "You write YouTube Shorts hooks. Output ONLY a JSON array of "
            f"{n} distinct one-sentence hooks (strings), no prose."
        )
        user = f"Topic: {topic}\nExisting hook (write DIFFERENT ones): {original}"
        try:
            resp = self._client.chat.completions.create(
                model=self.model, max_tokens=256,
                messages=[{"role": "system", "content": sys_p},
                          {"role": "user", "content": user}],
            )
            import json as _json
            raw = self._extract_json(resp.choices[0].message.content)
            # _extract_json brace-matches objects; for an array, fall back to direct parse
            arr = _json.loads(raw) if raw.strip().startswith("[") else _json.loads(
                resp.choices[0].message.content[resp.choices[0].message.content.find("["):])
            return [str(h) for h in arr][:n]
        except Exception as e:
            logger.warning(f"[script] alt-hook generation failed (non-fatal): {e}")
            return []
```

- [ ] **Step 3: Call it on the success path** — in `generate()`, in the `if valid:` branch, before `self._save(script, video_id)`:

```python
            if valid:
                self._pairwise_hook_select(script, video_id)
                self._save(script, video_id)
                return script
```

- [ ] **Step 4: Add tests** to `tests/agents/test_script.py`:

```python
def test_pairwise_hook_swaps_in_winner(conn, monkeypatch):
    from ytagent.stages.script import ScriptAgent
    agent = _make_agent(conn)
    agent._mock = False
    # judge available + picks candidate index 1
    agent.judge.available = True
    agent.judge.model = "gpt-4o-mini"
    monkeypatch.setattr(agent, "_generate_alt_hooks", lambda t, o, n=2: ["WINNER hook", "alt2"])
    monkeypatch.setattr(agent.judge, "rank_hooks", lambda topic, hooks: (1, "punchier"))

    script = {"topic_title": "T", "lines": [{"narration": "orig", "b_roll": "x", "section": "hook"}]}
    agent._pairwise_hook_select(script, video_id=None)
    assert script["lines"][0]["narration"] == "WINNER hook"
    row = conn.execute("SELECT winner_idx FROM hook_evals ORDER BY id DESC LIMIT 1").fetchone()
    assert row["winner_idx"] == 1


def test_pairwise_noop_without_judge(conn, monkeypatch):
    agent = _make_agent(conn)
    agent.judge.available = False
    script = {"topic_title": "T", "lines": [{"narration": "orig", "b_roll": "x", "section": "hook"}]}
    agent._pairwise_hook_select(script, video_id=None)
    assert script["lines"][0]["narration"] == "orig"  # unchanged
    assert conn.execute("SELECT COUNT(*) c FROM hook_evals").fetchone()["c"] == 0
```

- [ ] **Step 5: Run** — `python -m pytest tests/agents/test_script.py -q` → all pass (existing + 2 new; mock-mode runs never reach the judge because the fixture path returns early before the loop).

- [ ] **Step 6: Commit**

```bash
git add ytagent/stages/script.py tests/agents/test_script.py
git commit -m "feat(script): inline pairwise hook scoring behind judge availability"
```

---

### Task 6: Weekly cloud-judge sampling + CLI subcommand

**Files:**
- Create: `ytagent/eval_sampling.py`
- Modify: `ytagent/__main__.py` (add `judge-sample` subcommand)
- Test: `tests/test_eval_sampling.py`

- [ ] **Step 1: Write `ytagent/eval_sampling.py`**

```python
"""Weekly cloud-judge sampling (Week 5). Grades a fraction of APPROVED videos that
have not yet been judged, writing rubric scores to judge_scores for human↔judge
correlation. No-op when the judge is unavailable ($0 mode)."""
import json
import math
import random
from pathlib import Path

from loguru import logger

from ytagent.db.helpers import record_judge_scores, get_judged_video_ids
from ytagent.judge import JudgeClient


def sample_and_judge(conn, config, channel_id: str, rng: random.Random | None = None) -> int:
    """Grade sample_fraction of un-judged APPROVED videos. Returns count graded."""
    judge = JudgeClient(config)
    if not judge.available:
        logger.info("[eval_sample] judge unavailable — skipping ($0 mode)")
        return 0
    rng = rng or random.Random()

    judged = get_judged_video_ids(conn, channel_id)
    rows = conn.execute(
        "SELECT id, topic_slug FROM videos WHERE channel_id=? AND state='APPROVED'",
        (channel_id,),
    ).fetchall()
    pool = [r for r in rows if r["id"] not in judged]
    if not pool:
        return 0

    k = max(1, math.ceil(len(pool) * config.judge.sample_fraction))
    graded = 0
    for row in rng.sample(pool, min(k, len(pool))):
        rubric_input = _build_rubric_input(channel_id, row["topic_slug"])
        if rubric_input is None:
            continue
        scores = judge.score_video(rubric_input)
        if scores is None:
            continue
        record_judge_scores(conn, row["id"], channel_id, scores)
        graded += 1
    logger.info(f"[eval_sample] graded {graded}/{len(pool)} un-judged approved videos")
    return graded


def _build_rubric_input(channel_id: str, topic_slug: str) -> dict | None:
    """Assemble the script narration + title for the judge from disk artifacts."""
    try:
        script = json.loads(Path(f"data/{channel_id}/scripts/{topic_slug}.json").read_text())
    except FileNotFoundError:
        return None
    narration = " ".join(l.get("narration", "") for l in script.get("lines", []))
    return {"topic": script.get("topic_title", topic_slug), "script": narration}
```

- [ ] **Step 2: Wire the CLI** — in `ytagent/__main__.py` `main()`, replace the `if ... == "demo"` block with an extra branch:

```python
    if len(sys.argv) > 1 and sys.argv[1] == "demo":
        result = orchestrator.run(topic_slug="demo-topic")
        if result:
            print(f"Demo complete. Final state: {result.value}")
    elif len(sys.argv) > 1 and sys.argv[1] == "judge-sample":
        from ytagent.eval_sampling import sample_and_judge
        n = sample_and_judge(conn, config, config.default_channel_id)
        print(f"Judge sampling complete. Graded {n} video(s).")
    else:
        print(f"YTAgent initialized. Channel: {config.default_channel_id}")
        print("Run with 'demo' to process a test video, or 'judge-sample' to grade approved videos.")
```

> Scheduling note (do NOT build infra this task): run weekly via OS cron / Task
> Scheduler calling `python -m ytagent judge-sample`, or register an APScheduler
> `cron` job (APScheduler is already a dependency) in a future scheduler module.

- [ ] **Step 3: Write `tests/test_eval_sampling.py`**

```python
import json
from pathlib import Path

from ytagent.config.models import AppConfig
from ytagent.db.schema import init_db
from ytagent.db.state_machine import create_video, advance_state, PipelineState
from ytagent.eval_sampling import sample_and_judge
from ytagent.judge import JudgeScores


def _approve(conn, ch, slug, tmp_path):
    vid = create_video(conn, ch, slug)
    for s in (PipelineState.SCRIPTED, PipelineState.SEO_DONE, PipelineState.PRODUCED,
              PipelineState.PENDING_APPROVAL, PipelineState.APPROVED):
        advance_state(conn, vid, s)
    d = tmp_path / "data" / ch / "scripts"
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{slug}.json").write_text(json.dumps(
        {"topic_title": "T", "lines": [{"narration": "hi there", "b_roll": "x", "section": "hook"}]}))
    return vid


def test_sampling_noop_without_judge(conn, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    _approve(conn, "c", "s1", tmp_path)
    assert sample_and_judge(conn, AppConfig(), "c") == 0


def test_sampling_grades_when_judge_available(conn, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    cfg = AppConfig()
    cfg.judge.sample_fraction = 1.0  # grade all for determinism
    _approve(conn, "c", "s1", tmp_path)
    # stub the judge so no network call
    import ytagent.eval_sampling as mod

    class _J:
        available = True; model = "gpt-4o-mini"
        def score_video(self, x): return JudgeScores(5, 4, 3, 2, 1, "ok", "gpt-4o-mini")
    monkeypatch.setattr(mod, "JudgeClient", lambda config: _J())

    assert sample_and_judge(conn, cfg, "c") == 1
    assert conn.execute("SELECT COUNT(*) c FROM judge_scores").fetchone()["c"] == 1
```

- [ ] **Step 4: Run** — `python -m pytest tests/test_eval_sampling.py -q` → 2 passed.

- [ ] **Step 5: Commit**

```bash
git add ytagent/eval_sampling.py ytagent/__main__.py tests/test_eval_sampling.py
git commit -m "feat(eval): weekly cloud-judge sampling + judge-sample CLI"
```

---

### Task 7: Human↔judge correlation helper

**Files:**
- Modify: `ytagent/db/helpers.py`
- Test: `tests/db/test_eval_helpers.py`

Closes the loop the eval doc describes: "when human and judge agree, you trust the judge enough to pre-screen." A simple query, not a dashboard (the roadmap says don't build custom dashboards — Phoenix is enough).

- [ ] **Step 1: Add helper** to `ytagent/db/helpers.py`:

```python
def get_judge_vs_human(conn, channel_id) -> list[dict]:
    """Per-video pairing of judge hook score (1-5, scaled to 10) vs human hook
    rating (1-10), for videos that have both. For correlation/spot-checks."""
    rows = conn.execute(
        "SELECT j.video_id, j.hook AS judge_hook, r.rating_hook AS human_hook "
        "FROM judge_scores j JOIN video_ratings r ON r.video_id = j.video_id "
        "WHERE j.channel_id = ?",
        (channel_id,),
    ).fetchall()
    return [
        {"video_id": r["video_id"],
         "judge_hook_10": r["judge_hook"] * 2,   # 1-5 → 2-10 scale
         "human_hook": r["human_hook"]}
        for r in rows
    ]
```

- [ ] **Step 2: Add test** to `tests/db/test_eval_helpers.py`:

```python
def test_judge_vs_human_pairs_only_when_both_present(conn):
    from dataclasses import dataclass
    from ytagent.db.helpers import record_judge_scores, get_judge_vs_human

    @dataclass
    class _S:
        hook: int; pacing: int; density: int; voice: int; cta: int
        reasoning: str; model: str

    vid = create_video(conn, "c", "s")
    # judge only -> not paired yet
    record_judge_scores(conn, vid, "c", _S(4, 3, 3, 3, 3, "", "m"))
    assert get_judge_vs_human(conn, "c") == []
    # add human rating -> now paired
    conn.execute(
        "INSERT INTO video_ratings (video_id, channel_id, rating_hook, rating_retention, rating_uniqueness) "
        "VALUES (?,?,?,?,?)", (vid, "c", 9, 8, 7))
    conn.commit()
    pairs = get_judge_vs_human(conn, "c")
    assert pairs == [{"video_id": vid, "judge_hook_10": 8, "human_hook": 9}]
```

(Imports `create_video` already present at top of `tests/db/test_eval_helpers.py` from Task 2.)

- [ ] **Step 3: Run** — `python -m pytest tests/db/test_eval_helpers.py -q` → all pass.

- [ ] **Step 4: Commit**

```bash
git add ytagent/db/helpers.py tests/db/test_eval_helpers.py
git commit -m "feat(eval): judge-vs-human correlation helper"
```

---

## Self-Review

**Spec coverage (Week 5 roadmap items):**
- DeepEval 10 script + 10 research → Tasks 3, 4 ✓
- CI rule (prompt edits run eval suite) → `pytest -m eval` + `scripts/run_evals.py` (Task 3) ✓
- Pairwise hook scoring inline (n=3, judge picks, log all 3) → Task 5 (original + 2 alts = 3 candidates, logged to `hook_evals`) ✓
- Weekly cloud-judge sample (10%, rubric) → Task 6; stored in `judge_scores`, correlated to `video_ratings` in Task 7 ✓
- "Don't self-judge with Gemma" → judge is a separate cloud client (Task 1) ✓
- $0-dev preserved → judge `available=False` without key; default `pytest` excludes `eval` ✓

**Placeholder scan:** No TBDs. Every code step shows full code. The `_extract_json`-for-array fallback in Task 5 Step 2 is the one fragile spot (it brace-matches objects, not arrays) — handled with an explicit `[`-find fallback; confirm against real output at execution and tighten if needed.

**Type consistency:** `JudgeScores(hook,pacing,density,voice,cta,reasoning,model)` is constructed identically in Task 1, 6, and tests. `record_judge_scores(conn, video_id, channel_id, scores)` and `record_hook_eval(conn, video_id, channel_id, candidates, winner_idx, reasoning, model)` signatures match all call sites. `judge.rank_hooks` returns `(winner_idx, reasoning) | None` everywhere. Config path `config.judge.*` consistent.

**Risk notes:**
- DeepEval is imported as a dep but the cases above use plain pytest + our validators rather than DeepEval's `GEval`/`assert_test` API (which would pull a judge into CI). DeepEval is still installed per the roadmap; if you want true `GEval` metrics, wrap `JudgeClient` in a `deepeval.models.DeepEvalBaseLLM` adapter — added scope, gated on the judge key. The current cases deliver the regression-detection goal without that coupling.
- Task 5 changes the script-stage hot path; it's fully guarded by `judge.available`, so $0 runs are byte-for-byte unchanged.
- Sequencing: Tasks 1→2 are enablers; 3,4,7 are independent; 5 depends on 1+2; 6 depends on 1+2. Safe order: 1,2,3,4,5,6,7.
