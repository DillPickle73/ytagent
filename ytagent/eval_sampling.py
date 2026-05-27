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
