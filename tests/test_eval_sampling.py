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
