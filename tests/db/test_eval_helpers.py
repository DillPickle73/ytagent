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
