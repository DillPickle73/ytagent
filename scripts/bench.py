"""Baseline performance bench for YTAgent.

Runs the orchestrator N times against the real LM Studio backend and emits
per-stage durations, token counts, and tok/s to data/bench/bench-<ISO>.json.
This file is the comparison anchor for Week 2's llama-server migration.

Refuses to run in YTAGENT_MOCK=1: fixture timings are not representative.
"""
import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from rich.console import Console
from rich.table import Table

from ytagent.config.loader import load_config
from ytagent.db.schema import init_db
from ytagent.orchestrator import Orchestrator


def _git_sha() -> str:
    try:
        r = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True, text=True, check=True,
        )
        return r.stdout.strip()
    except Exception:
        return "unknown"


def _stage_duration_s(conn, video_id: int, from_state: str, to_state: str):
    """Difference between the ts the pipeline entered to_state and the ts it
    entered from_state. Returns None if either timestamp is missing.

    For QUEUED → SCRIPTED, the "from" timestamp is videos.created_at because
    QUEUED is the initial state and has no prior transition row.
    """
    rows = conn.execute(
        "SELECT to_state, ts FROM state_transitions "
        "WHERE video_id=? ORDER BY id ASC",
        (video_id,),
    ).fetchall()
    ts_by_state = {r["to_state"]: r["ts"] for r in rows}

    if from_state == "QUEUED":
        v = conn.execute(
            "SELECT created_at FROM videos WHERE id=?", (video_id,)
        ).fetchone()
        from_ts = v["created_at"] if v else None
    else:
        from_ts = ts_by_state.get(from_state)
    to_ts = ts_by_state.get(to_state)

    if not from_ts or not to_ts:
        return None
    return (
        datetime.fromisoformat(to_ts) - datetime.fromisoformat(from_ts)
    ).total_seconds()


def _read_costs(channel_id: str, agent: str, since_iso: str) -> tuple[int, int]:
    """Sum input + output tokens for an agent's calls at or after since_iso.

    Reads data/{channel_id}/logs/api_costs.json (the durable per-call log
    written by BaseAgent._append_cost_log). Phoenix can't be the source here:
    Phoenix's storage is in-memory and clears between runs.
    """
    p = Path(f"data/{channel_id}/logs/api_costs.json")
    if not p.exists():
        return 0, 0
    entries = json.loads(p.read_text())
    in_tok = 0
    out_tok = 0
    for e in entries:
        if e.get("agent") == agent and e.get("ts", "") >= since_iso:
            in_tok += e.get("input_tokens", 0)
            out_tok += e.get("output_tokens", 0)
    return in_tok, out_tok


def _bench_one(conn, orchestrator, channel_id: str, i: int) -> dict:
    started = datetime.utcnow().isoformat()
    topic_slug = f"bench-{i}-{datetime.utcnow().strftime('%Y%m%dT%H%M%S')}"
    final = orchestrator.run(topic_slug=topic_slug, channel_id=channel_id)
    if final is None:
        raise RuntimeError("Orchestrator returned None — no video created")

    vid_row = conn.execute(
        "SELECT id FROM videos WHERE topic_slug=? ORDER BY id DESC LIMIT 1",
        (topic_slug,),
    ).fetchone()
    if not vid_row:
        raise RuntimeError(f"Bench video for topic {topic_slug} not found")
    video_id = vid_row["id"]

    stages: dict = {}
    for stage_name, from_s, to_s in [
        ("script",        "QUEUED",   "SCRIPTED"),
        ("seo_thumbnail", "SCRIPTED", "SEO_DONE"),
        ("production",    "SEO_DONE", "PRODUCED"),
    ]:
        d = _stage_duration_s(conn, video_id, from_s, to_s)
        stage: dict = {"duration_s": d}
        if stage_name in ("script", "seo_thumbnail"):
            in_tok, out_tok = _read_costs(channel_id, stage_name, started)
            stage["tokens_in"] = in_tok
            stage["tokens_out"] = out_tok
            if d and d > 0:
                stage["tok_s"] = round((in_tok + out_tok) / d, 2)
            else:
                stage["tok_s"] = None
        stages[stage_name] = stage

    total = sum((s["duration_s"] or 0) for s in stages.values())
    return {
        "video_id": video_id,
        "topic_slug": topic_slug,
        "stages": stages,
        "total_s": round(total, 2),
    }


def _aggregate(videos: list[dict]) -> dict:
    if not videos:
        return {}

    def avg(key_path: list[str]):
        vals = []
        for v in videos:
            cur: object = v
            for k in key_path:
                cur = cur.get(k) if isinstance(cur, dict) else None
                if cur is None:
                    break
            if cur is not None:
                vals.append(cur)
        return round(sum(vals) / len(vals), 2) if vals else None

    return {
        "avg_total_s":              avg(["total_s"]),
        "avg_script_tok_s":         avg(["stages", "script", "tok_s"]),
        "avg_seo_tok_s":            avg(["stages", "seo_thumbnail", "tok_s"]),
        "avg_script_duration_s":    avg(["stages", "script", "duration_s"]),
        "avg_seo_duration_s":       avg(["stages", "seo_thumbnail", "duration_s"]),
        "avg_production_duration_s":avg(["stages", "production", "duration_s"]),
    }


def main():
    parser = argparse.ArgumentParser(
        description="YTAgent baseline performance bench",
    )
    parser.add_argument("--n", type=int, default=3,
                        help="Number of videos to bench (default 3)")
    parser.add_argument("--db", default="data/ytagent.db",
                        help="SQLite DB path (default data/ytagent.db)")
    parser.add_argument("--channel", default=None,
                        help="Channel id (default from config)")
    args = parser.parse_args()

    if os.getenv("YTAGENT_MOCK", "").strip() == "1":
        print("ERROR: Mock fixtures are not representative; unset YTAGENT_MOCK")
        sys.exit(1)

    config = load_config()
    channel_id = args.channel or config.default_channel_id

    conn = init_db(args.db)
    orchestrator = Orchestrator(conn, config)

    console = Console()
    videos: list[dict] = []
    for i in range(args.n):
        console.print(f"[bold]Bench video {i + 1}/{args.n}[/bold]")
        result = _bench_one(conn, orchestrator, channel_id, i)
        videos.append(result)

    out = {
        "ts":       datetime.now(timezone.utc).isoformat(),
        "git_sha":  _git_sha(),
        "model":    config.agents.lm_studio_model,
        "n_videos": args.n,
        "videos":   videos,
        "aggregate": _aggregate(videos),
    }

    out_dir = Path("data/bench")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / (
        "bench-"
        + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + ".json"
    )
    out_path.write_text(json.dumps(out, indent=2))

    table = Table(title="Bench Summary")
    table.add_column("Metric")
    table.add_column("Value")
    for k, v in out["aggregate"].items():
        table.add_row(k, str(v))
    console.print(table)
    console.print(f"[green]Wrote {out_path}[/green]")


if __name__ == "__main__":
    main()
