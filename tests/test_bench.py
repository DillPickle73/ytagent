"""Tests for scripts/bench.py — pure helpers + safety guards."""
import json
import sys
from pathlib import Path

import pytest


def test_bench_refuses_mock_mode(monkeypatch, capsys):
    """YTAGENT_MOCK=1 must hard-fail before doing any work — fixtures are
    not representative timings and would corrupt the baseline."""
    monkeypatch.setenv("YTAGENT_MOCK", "1")
    monkeypatch.setattr(sys, "argv", ["bench.py", "--n", "1"])
    from scripts import bench
    with pytest.raises(SystemExit) as exc:
        bench.main()
    assert exc.value.code == 1
    assert "Mock fixtures" in capsys.readouterr().out


def test_aggregate_returns_empty_for_empty_input():
    from scripts import bench
    assert bench._aggregate([]) == {}


def test_aggregate_computes_averages():
    from scripts import bench
    videos = [
        {
            "total_s": 100.0,
            "stages": {
                "script":        {"duration_s": 30.0, "tok_s": 10.0},
                "seo_thumbnail": {"duration_s": 20.0, "tok_s": 15.0},
                "production":    {"duration_s": 50.0},
            },
        },
        {
            "total_s": 200.0,
            "stages": {
                "script":        {"duration_s": 60.0, "tok_s": 20.0},
                "seo_thumbnail": {"duration_s": 40.0, "tok_s": 25.0},
                "production":    {"duration_s": 100.0},
            },
        },
    ]
    agg = bench._aggregate(videos)
    assert agg["avg_total_s"] == 150.0
    assert agg["avg_script_tok_s"] == 15.0
    assert agg["avg_seo_tok_s"] == 20.0
    assert agg["avg_script_duration_s"] == 45.0
    assert agg["avg_seo_duration_s"] == 30.0
    assert agg["avg_production_duration_s"] == 75.0


def test_read_costs_filters_by_agent_and_time(tmp_path, monkeypatch):
    """_read_costs must include only entries for the requested agent whose ts
    is >= the bench-start cutoff; older entries from prior runs are ignored."""
    monkeypatch.chdir(tmp_path)
    log_dir = tmp_path / "data" / "bench-ch" / "logs"
    log_dir.mkdir(parents=True)
    (log_dir / "api_costs.json").write_text(json.dumps([
        {"ts": "2026-04-30T10:00:00", "agent": "script",        "input_tokens": 100, "output_tokens": 50},
        {"ts": "2026-04-30T11:00:00", "agent": "script",        "input_tokens": 200, "output_tokens": 80},
        {"ts": "2026-04-30T11:30:00", "agent": "seo_thumbnail", "input_tokens": 50,  "output_tokens": 30},
        {"ts": "2026-04-30T09:00:00", "agent": "script",        "input_tokens": 999, "output_tokens": 999},
    ]))
    from scripts import bench
    in_tok, out_tok = bench._read_costs("bench-ch", "script", "2026-04-30T10:00:00")
    assert in_tok == 300   # 100 + 200; the pre-window 999 is excluded
    assert out_tok == 130  # 50 + 80
