"""Unit tests for ScriptAgent — covers all SCRP-* requirements."""

import json
import os
import shutil
import sqlite3
from pathlib import Path

import pytest

from ytagent.stages.script import (
    CONTRAST_WORDS,
    DEFINITION_PATTERNS,
    HOOK_STYLES,
    NARRATIVE_ARCS,
    SCRIPT_TOOL,
    THE_DEFINITION_PATTERN,
    ScriptAgent,
)
from ytagent.config.models import AppConfig
from ytagent.db.schema import init_db
from ytagent.db.state_machine import PipelineState, create_video

# ---------------------------------------------------------------------------
# Shared test constants
# ---------------------------------------------------------------------------

VALID_SCRIPT = {
    "topic_slug": "test-topic",
    "topic_title": "Test Topic Title",
    "trend_score": 7.5,
    "source": "pytrends",
    "hook_style": "shocking_stat",
    "narrative_arc": "mystery_reveal",
    "word_count": 0,  # will be recomputed below
    "cta_text": "Follow for more",
    "lines": [
        {
            "narration": "This shocking secret changed everything overnight.",
            "b_roll": "Dramatic reveal",
            "section": "hook",
        },
        {
            "narration": "Nobody saw it coming.",
            "b_roll": "Wide shot",
            "section": "setup",
        },
        {
            "narration": "But the truth was hidden in plain sight.",
            "b_roll": "Close up",
            "section": "conflict",
        },
        {
            "narration": "Now everyone knows the real story.",
            "b_roll": "Resolution shot",
            "section": "resolution",
        },
        {
            "narration": "Follow for more.",
            "b_roll": "Logo",
            "section": "cta",
        },
    ],
}
VALID_SCRIPT["word_count"] = sum(
    len(line["narration"].split()) for line in VALID_SCRIPT["lines"]
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_agent(conn, channel_id="test-channel"):
    """Create a ScriptAgent in mock mode with in-memory DB."""
    os.environ["YTAGENT_MOCK"] = "1"
    config = AppConfig()
    return ScriptAgent(conn=conn, config=config, channel_id=channel_id)


def _write_topic_queue(channel_id, topic_title="Test Topic Title"):
    """Write a topic_queue.json to data/{channel_id}/ for the agent to read."""
    queue_dir = Path(f"data/{channel_id}")
    queue_dir.mkdir(parents=True, exist_ok=True)
    queue = {
        "topics": [
            {
                "title": topic_title,
                "score": 7.5,
                "score_breakdown": {"velocity": 3.0, "gap": 2.5, "cpm": 2.0},
                "keywords": ["test", "topic"],
                "source": "pytrends",
                "competitor_evidence": {},
                "rank": 1,
            }
        ]
    }
    (queue_dir / "topic_queue.json").write_text(json.dumps(queue))


# ---------------------------------------------------------------------------
# Autouse cleanup fixture
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def cleanup_test_data():
    yield
    shutil.rmtree("data/test-channel", ignore_errors=True)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_mock_mode(conn):
    """SCRP-ALL: Mock mode returns fixture without API call."""
    _write_topic_queue("test-channel")
    agent = _make_agent(conn)
    result = agent.generate()
    assert isinstance(result, dict)
    assert "topic_slug" in result
    assert "hook_style" in result
    assert "narrative_arc" in result
    assert "lines" in result


def test_reads_top_topic(conn, monkeypatch):
    """SCRP-01: Agent reads the top topic from the queue JSON."""
    _write_topic_queue("test-channel", topic_title="AI Revolution 2026")
    agent = _make_agent(conn)
    agent._mock = False  # force non-mock path

    call_args = []

    def fake_call_with_tools(top_topic, excluded, rejection_reason=None, **kwargs):
        call_args.append(top_topic)
        # Return a copy of VALID_SCRIPT with slug derived from the topic title
        script = dict(VALID_SCRIPT)
        script["topic_slug"] = "ai-revolution-2026"
        script["lines"] = list(VALID_SCRIPT["lines"])
        return script

    monkeypatch.setattr(agent, "_call_with_tools", fake_call_with_tools)

    result = agent.generate()
    assert result is not None
    assert len(call_args) == 1
    assert call_args[0]["title"] == "AI Revolution 2026"


def test_word_count_rejected(conn):
    """SCRP-01: Scripts exceeding 145 words are rejected."""
    agent = _make_agent(conn)
    # Build a script with 150 words of narration (includes "shocking" to pass no_tension check)
    long_narration = "shocking " + " ".join(["word"] * 149)
    over_length_script = dict(VALID_SCRIPT)
    over_length_script["lines"] = [
        {"narration": long_narration, "b_roll": "Wide", "section": "hook"},
    ]
    valid, reason = agent._validate(over_length_script, set())
    assert valid is False
    assert reason is not None
    assert reason.startswith("word_count_exceeded:")


def test_hook_style_valid():
    """SCRP-02: All 5 hook styles appear in SCRIPT_TOOL schema enum."""
    enum_values = set(
        SCRIPT_TOOL["input_schema"]["properties"]["hook_style"]["enum"]
    )
    assert HOOK_STYLES == enum_values
    assert len(enum_values) == 5


def test_narrative_arc_valid():
    """SCRP-03: All 4 narrative arcs appear in SCRIPT_TOOL schema enum."""
    enum_values = set(
        SCRIPT_TOOL["input_schema"]["properties"]["narrative_arc"]["enum"]
    )
    assert NARRATIVE_ARCS == enum_values
    assert len(enum_values) == 4


def test_cta_present():
    """SCRP-04: SCRIPT_TOOL schema includes 'cta' in section enum; valid script ends with cta."""
    section_enum = set(
        SCRIPT_TOOL["input_schema"]["properties"]["lines"]["items"]["properties"][
            "section"
        ]["enum"]
    )
    assert "cta" in section_enum
    assert VALID_SCRIPT["lines"][-1]["section"] == "cta"


def test_combo_reuse_rejected(conn):
    """SCRP-05: Rejected when hook+narrative combo was recently used."""
    agent = _make_agent(conn)
    script = dict(VALID_SCRIPT)
    excluded = {("shocking_stat", "mystery_reveal")}
    valid, reason = agent._validate(script, excluded)
    assert valid is False
    assert reason == "combo_reused"


def test_structure_log_written(conn, monkeypatch):
    """SCRP-06: structure_log row inserted after generate()."""
    _write_topic_queue("test-channel")
    agent = _make_agent(conn)
    agent._mock = False

    monkeypatch.setattr(
        agent, "_call_with_tools", lambda top_topic, excluded, rejection_reason=None, **kwargs: dict(VALID_SCRIPT)
    )

    agent.generate()

    row = conn.execute(
        "SELECT hook_style, narrative FROM structure_log WHERE channel_id='test-channel'"
    ).fetchone()
    assert row is not None
    assert row["hook_style"] == "shocking_stat"
    assert row["narrative"] == "mystery_reveal"


def test_script_file_written(conn, monkeypatch):
    """SCRP-07: Script JSON written to data/{channel_id}/scripts/{topic_slug}.json."""
    _write_topic_queue("test-channel")
    agent = _make_agent(conn)
    agent._mock = False

    monkeypatch.setattr(
        agent, "_call_with_tools", lambda top_topic, excluded, rejection_reason=None, **kwargs: dict(VALID_SCRIPT)
    )

    agent.generate()

    script_path = Path(f"data/test-channel/scripts/{VALID_SCRIPT['topic_slug']}.json")
    assert script_path.exists(), f"Script file not found at {script_path}"

    loaded = json.loads(script_path.read_text())
    assert loaded["topic_slug"] == VALID_SCRIPT["topic_slug"]
    assert loaded["hook_style"] == VALID_SCRIPT["hook_style"]


def test_definition_rejected(conn):
    """SCRP-08: Scripts with definition hooks are rejected."""
    agent = _make_agent(conn)

    definition_cases = [
        "AI is a technology that processes information.",
        "The definition of blockchain is a distributed ledger.",
        "Machine learning refers to algorithms that learn from data.",
    ]

    for hook_narration in definition_cases:
        script = dict(VALID_SCRIPT)
        script["lines"] = [
            {"narration": hook_narration, "b_roll": "Wide", "section": "hook"},
            {"narration": "But the truth is shocking.", "b_roll": "Close", "section": "setup"},
        ]
        valid, reason = agent._validate(script, set())
        assert valid is False, f"Expected rejection for: {hook_narration!r}"
        assert reason == "definition_hook", f"Wrong reason for: {hook_narration!r}"


def test_no_tension_rejected(conn):
    """SCRP-08: Scripts with no contrast/tension words are rejected."""
    agent = _make_agent(conn)
    bland_script = dict(VALID_SCRIPT)
    bland_script["lines"] = [
        {"narration": "The sun rose.", "b_roll": "Sunrise", "section": "hook"},
        {"narration": "People walked along the street.", "b_roll": "Street", "section": "setup"},
        {"narration": "The meeting started.", "b_roll": "Office", "section": "conflict"},
        {"narration": "Time passed.", "b_roll": "Clock", "section": "resolution"},
        {"narration": "The presentation concluded.", "b_roll": "Room", "section": "cta"},
    ]
    valid, reason = agent._validate(bland_script, set())
    assert valid is False
    assert reason == "no_tension"


def test_three_failures_marks_failed(conn, monkeypatch):
    """SCRP-08/D-13: After 3 failures, video state advances to FAILED_SCRIPT."""
    _write_topic_queue("test-channel")
    video_id = create_video(conn, "test-channel", "test-topic")

    agent = _make_agent(conn)
    agent._mock = False

    # Always return a definition-hook script (will always fail validation)
    def always_fail(top_topic, excluded, rejection_reason=None, **kwargs):
        script = dict(VALID_SCRIPT)
        script["lines"] = [
            {"narration": "AI is a type of software.", "b_roll": "Screen", "section": "hook"},
            {"narration": "But the truth is shocking.", "b_roll": "Wide", "section": "setup"},
            {"narration": "Follow for more.", "b_roll": "Logo", "section": "cta"},
        ]
        return script

    monkeypatch.setattr(agent, "_call_with_tools", always_fail)

    with pytest.raises(RuntimeError):
        agent.generate(video_id=video_id)

    row = conn.execute(
        "SELECT state FROM videos WHERE id=?", (video_id,)
    ).fetchone()
    assert row["state"] == "FAILED_SCRIPT"


def test_rejection_logged(conn, monkeypatch, capfd):
    """SCRP-08/D-15: Rejection reason is logged with rule and attempt info."""
    import io
    from loguru import logger

    _write_topic_queue("test-channel")
    agent = _make_agent(conn)
    agent._mock = False

    log_messages = []

    def capture_log(message):
        log_messages.append(str(message))

    # Sink loguru output into our list
    sink_id = logger.add(capture_log, format="{message}", level="WARNING")

    def always_fail(top_topic, excluded, rejection_reason=None, **kwargs):
        script = dict(VALID_SCRIPT)
        script["lines"] = [
            {"narration": "AI is a type of software.", "b_roll": "Screen", "section": "hook"},
            {"narration": "But the truth is shocking.", "b_roll": "Wide", "section": "setup"},
            {"narration": "Follow for more.", "b_roll": "Logo", "section": "cta"},
        ]
        return script

    monkeypatch.setattr(agent, "_call_with_tools", always_fail)

    try:
        with pytest.raises(RuntimeError):
            agent.generate()
    finally:
        logger.remove(sink_id)

    # At least one rejection message should contain "definition_hook" and "Attempt"
    rejection_messages = [m for m in log_messages if "definition_hook" in m]
    assert len(rejection_messages) >= 1, f"No rejection messages found. Got: {log_messages}"
    assert any("Attempt" in m for m in rejection_messages), (
        f"'Attempt' not found in rejection messages: {rejection_messages}"
    )


def test_no_topics_raises(conn):
    """Edge case: RuntimeError raised when topic_queue.json is missing."""
    agent = _make_agent(conn)
    # Do NOT write topic_queue.json
    with pytest.raises(RuntimeError, match="No topics in queue"):
        agent.generate()


def test_get_recent_combos(conn):
    """SCRP-05 helper: _get_recent_combos returns at most limit rows, most recent first."""
    agent = _make_agent(conn)

    # Insert 6 rows into structure_log with explicit ts values (oldest first)
    combos = [
        ("shocking_stat", "mystery_reveal", "2026-01-01T00:00:00"),  # oldest — excluded
        ("question", "underdog_rise", "2026-01-02T00:00:00"),
        ("bold_claim", "downfall", "2026-01-03T00:00:00"),
        ("mini_story", "cause_and_effect", "2026-01-04T00:00:00"),
        ("controversy", "mystery_reveal", "2026-01-05T00:00:00"),
        ("shocking_stat", "underdog_rise", "2026-01-06T00:00:00"),  # most recent
    ]
    for hook, narrative, ts in combos:
        conn.execute(
            "INSERT INTO structure_log (channel_id, hook_style, narrative, ts) VALUES (?, ?, ?, ?)",
            ("test-channel", hook, narrative, ts),
        )
    conn.commit()

    result = agent._get_recent_combos(limit=5)
    assert len(result) == 5

    returned_pairs = {(r["hook_style"], r["narrative"]) for r in result}
    # The oldest row ("shocking_stat", "mystery_reveal") should be excluded by LIMIT 5
    assert ("shocking_stat", "mystery_reveal") not in returned_pairs
    # The most recent row should be present
    assert ("shocking_stat", "underdog_rise") in returned_pairs


def test_definition_rejection_feeds_hook_back_to_llm(conn, monkeypatch):
    """On definition_hook rejection, the next attempt must include the actual
    offending hook text in the rejection_reason -- without it the LLM keeps
    producing the same 'X thinks Y is...' pattern across all 3 attempts."""
    _write_topic_queue("test-channel")
    agent = _make_agent(conn)
    agent._mock = False

    seen_rejection_reasons = []

    def fail_first_succeed_second(top_topic, excluded, rejection_reason=None, **kwargs):
        seen_rejection_reasons.append(rejection_reason)
        if rejection_reason is None:
            # First attempt: definition-style hook
            bad = dict(VALID_SCRIPT)
            bad["lines"] = [
                {"narration": "Nvidia is the king of AI but shocking truth.",
                 "b_roll": "Wide", "section": "hook"},
                {"narration": "But truth is shocking.", "b_roll": "Close", "section": "setup"},
            ]
            return bad
        # Subsequent attempt: valid script
        return dict(VALID_SCRIPT, lines=list(VALID_SCRIPT["lines"]))

    monkeypatch.setattr(agent, "_call_with_tools", fail_first_succeed_second)
    agent.generate()

    assert len(seen_rejection_reasons) >= 2
    assert seen_rejection_reasons[0] is None
    second_reason = seen_rejection_reasons[1]
    assert second_reason is not None
    assert "definition_hook" in second_reason
    assert "Nvidia is the king of AI" in second_reason


def test_save_uses_db_topic_slug_when_video_id_provided(conn, tmp_path, monkeypatch):
    """Regression: _save must key the filename on videos.topic_slug, not the
    LLM-derived slug — seo_thumbnail reads back using the DB slug, so a
    mismatch silently breaks the pipeline at SEO stage."""
    monkeypatch.chdir(tmp_path)
    video_id = create_video(conn, "test-channel", "demo-topic")
    agent = _make_agent(conn)

    script = dict(VALID_SCRIPT)
    script["topic_slug"] = "llm-derived-different-slug"
    script["lines"] = list(VALID_SCRIPT["lines"])

    out_path = agent._save(script, video_id=video_id)

    assert out_path.name == "demo-topic.json"
    assert out_path.exists()
    assert script["topic_slug"] == "demo-topic"


def test_schema_invalid_output_triggers_reprompt(conn, monkeypatch):
    """Weeks 3-4 item 7 (adapted): a ValueError out of _call_with_tools (malformed
    JSON or schema-invalid structure) is treated as a rejection and re-prompted,
    not a hard failure. generate() recovers on the next attempt."""
    _write_topic_queue("test-channel")
    agent = _make_agent(conn)
    agent._mock = False

    attempts = {"n": 0}

    def raise_then_succeed(top_topic, excluded, rejection_reason=None, **kwargs):
        attempts["n"] += 1
        if attempts["n"] == 1:
            raise ValueError("schema_invalid: lines: List should have at least 1 item")
        return dict(VALID_SCRIPT, lines=list(VALID_SCRIPT["lines"]))

    monkeypatch.setattr(agent, "_call_with_tools", raise_then_succeed)
    result = agent.generate()

    assert attempts["n"] == 2
    assert result["hook_style"] == "shocking_stat"


def test_call_with_tools_rejects_schema_invalid_json(conn, monkeypatch):
    """The structural gate lives inside _call_with_tools: a parsed-but-invalid
    payload (missing required fields) raises ValueError."""
    agent = _make_agent(conn)
    agent._mock = False

    class _Msg:
        content = '{"topic_slug": "x", "lines": []}'  # missing required fields

    class _Choice:
        message = _Msg()

    class _Usage:
        prompt_tokens = 1
        completion_tokens = 1

    class _Resp:
        choices = [_Choice()]
        usage = _Usage()

    class _FakeClient:
        class chat:
            class completions:
                @staticmethod
                def create(**kwargs):
                    return _Resp()

    agent._client = _FakeClient()
    monkeypatch.setattr(agent, "_log_call", lambda *a, **k: None)

    import pytest as _pytest
    with _pytest.raises(ValueError):
        agent._call_with_tools(top_topic={"title": "T", "score": 0.5}, excluded=set())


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
