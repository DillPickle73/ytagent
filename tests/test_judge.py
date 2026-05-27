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
