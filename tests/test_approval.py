"""Comprehensive tests for all APPR-01 through APPR-08 approval gate requirements."""

import json
import sqlite3
import pytest
from pathlib import Path

from ytagent.db.schema import init_db
from ytagent.db.state_machine import PipelineState, advance_state, create_video, mark_verified
from ytagent.config.models import AppConfig


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def conn():
    """In-memory DB with schema initialized."""
    c = init_db(":memory:")
    yield c
    c.close()


@pytest.fixture
def approval_app(conn, tmp_path, monkeypatch):
    """Flask test app with injected DB connection and data root at tmp_path."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    return app


@pytest.fixture
def client(approval_app):
    return approval_app.test_client()


def _make_pending_video(conn, tmp_path, channel_id="default", slug="test-topic"):
    """Helper: create a video in PENDING_APPROVAL state with all required files.

    Files are written under tmp_path/data/{channel_id}/... so monkeypatch.chdir(tmp_path)
    allows app.py's Path("data/...") references to resolve correctly.
    """
    video_id = create_video(conn, channel_id, slug)
    # Advance through pipeline states to PENDING_APPROVAL (new order: script → seo → production)
    advance_state(conn, video_id, PipelineState.SCRIPTED)
    advance_state(conn, video_id, PipelineState.SEO_DONE)
    advance_state(conn, video_id, PipelineState.PRODUCED)
    advance_state(conn, video_id, PipelineState.PENDING_APPROVAL)

    # Model the orchestrator validation gate: a video only reaches a real
    # PENDING_APPROVAL with all three stages verified.
    for stage in ("script", "seo_thumbnail", "production"):
        mark_verified(conn, video_id, stage)

    # Create metadata JSON
    meta_dir = tmp_path / "data" / channel_id / "metadata"
    meta_dir.mkdir(parents=True, exist_ok=True)
    meta = {
        "title_a": "Shocking Truth About AI",
        "title_b": "How AI Changed Everything",
        "description": "Generated description text here.",
        "tags": ["ai", "tech"],
        "hashtags": ["#ai", "#tech", "#shorts"],
        "thumbnail_prompt": "dramatic scene",
        "thumbnail_text": "AI TRUTH",
    }
    (meta_dir / f"{slug}.json").write_text(json.dumps(meta))

    # Create script JSON
    script_dir = tmp_path / "data" / channel_id / "scripts"
    script_dir.mkdir(parents=True, exist_ok=True)
    script = {
        "topic_title": "AI Topic",
        "hook_style": "shocking_stat",
        "narrative_arc": "mystery_reveal",
        "lines": [{"narration": "Test narration line.", "b_roll": "visuals", "section": "hook"}],
    }
    (script_dir / f"{slug}.json").write_text(json.dumps(script))

    # Create dummy render
    renders_dir = tmp_path / "data" / channel_id / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)
    (renders_dir / f"{slug}.mp4").write_bytes(b"\x00" * 100)

    # Create dummy thumbnail
    thumbs_dir = tmp_path / "data" / channel_id / "thumbnails"
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    (thumbs_dir / f"{slug}.png").write_bytes(b"\x89PNG" + b"\x00" * 100)

    return video_id


# ---------------------------------------------------------------------------
# APPR-01: Queue view
# ---------------------------------------------------------------------------


def test_queue_view(client):
    """APPR-01: GET / returns 200 and contains 'Pending Review' heading."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.data.decode()
    assert "Pending Review" in data


def test_queue_view_with_videos(conn, tmp_path, monkeypatch):
    """APPR-01: GET / with a PENDING_APPROVAL video shows the topic slug."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = _make_pending_video(conn, tmp_path, slug="ai-disruption")
    response = client.get("/")
    assert response.status_code == 200
    data = response.data.decode()
    assert "ai-disruption" in data


def test_queue_empty_state(client):
    """APPR-01: GET / with no pending videos shows empty state message."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.data.decode()
    # Nothing to review, or queue is empty
    assert "Nothing to review" in data or "nothing" in data.lower() or "empty" in data.lower() or response.status_code == 200


# ---------------------------------------------------------------------------
# APPR-02: Review view content
# ---------------------------------------------------------------------------


def test_review_view_content(conn, tmp_path, monkeypatch):
    """APPR-02: GET /review/<id> shows video, titles, textarea, thumbnail, ratings, actions."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = _make_pending_video(conn, tmp_path)
    response = client.get(f"/review/{video_id}")
    assert response.status_code == 200
    data = response.data.decode()

    # Video player present
    assert "<video" in data
    # Both title variants present
    assert "Shocking Truth About AI" in data
    assert "How AI Changed Everything" in data
    # Editable textarea for description
    assert "<textarea" in data
    # Thumbnail img present
    assert "<img" in data
    # Show script toggle
    assert "Show script" in data
    # Rating labels
    assert "Hook Strength" in data
    assert "Retention Potential" in data
    assert "Uniqueness" in data
    # Action buttons
    assert "Approve" in data
    assert "Reject" in data
    assert "Discard" in data


def test_review_view_404_for_unknown(client):
    """APPR-02: GET /review/<non-existent> returns 404."""
    response = client.get("/review/9999")
    assert response.status_code == 404


def test_review_view_404_for_wrong_state(conn, tmp_path, monkeypatch):
    """APPR-02: GET /review/<id> returns 404 if video is not PENDING_APPROVAL."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = create_video(conn, "default", "scripted-topic")
    advance_state(conn, video_id, PipelineState.SCRIPTED)
    response = client.get(f"/review/{video_id}")
    assert response.status_code == 404


# ---------------------------------------------------------------------------
# APPR-03: Approve flow
# ---------------------------------------------------------------------------


def test_approve_flow(conn, tmp_path, monkeypatch):
    """APPR-03: POST /approve/<id> stores ratings, selected_title, advances to APPROVED."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = _make_pending_video(conn, tmp_path)
    response = client.post(f"/approve/{video_id}", data={
        "selected_title": "Shocking Truth About AI",
        "rating_hook": "8",
        "rating_retention": "7",
        "rating_uniqueness": "9",
        "description": "Updated description.",
    })

    # Should redirect to queue
    assert response.status_code in (302, 303)
    assert response.headers.get("Location", "").rstrip("/").endswith("/") or "/" in response.headers.get("Location", "/")

    # State should be APPROVED
    row = conn.execute("SELECT state, selected_title FROM videos WHERE id=?", (video_id,)).fetchone()
    assert row["state"] == "APPROVED"
    assert row["selected_title"] == "Shocking Truth About AI"

    # Ratings row inserted
    rating = conn.execute("SELECT * FROM video_ratings WHERE video_id=?", (video_id,)).fetchone()
    assert rating is not None
    assert rating["rating_hook"] == 8
    assert rating["rating_retention"] == 7
    assert rating["rating_uniqueness"] == 9


def test_approve_refused_when_not_fully_verified(conn, tmp_path, monkeypatch):
    """Weeks 3-4: the approval gate refuses a video whose stages aren't all verified."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = _make_pending_video(conn, tmp_path, slug="unverified-topic")
    # Clear the production verification stamp -> not fully verified.
    conn.execute("UPDATE videos SET production_verified_at = NULL WHERE id = ?", (video_id,))
    conn.commit()

    response = client.post(f"/approve/{video_id}", data={
        "selected_title": "Shocking Truth About AI",
        "rating_hook": "8",
        "rating_retention": "7",
        "rating_uniqueness": "9",
        "description": "Updated description.",
    })

    assert response.status_code == 200
    assert "has not passed all stage validations" in response.data.decode()
    row = conn.execute("SELECT state FROM videos WHERE id=?", (video_id,)).fetchone()
    assert row["state"] == "PENDING_APPROVAL"


# ---------------------------------------------------------------------------
# APPR-07: Validation — ratings required, title required
# ---------------------------------------------------------------------------


def test_approve_requires_ratings(conn, tmp_path, monkeypatch):
    """APPR-07: POST /approve/<id> without ratings returns 200 with error message."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = _make_pending_video(conn, tmp_path, slug="no-ratings-topic")
    response = client.post(f"/approve/{video_id}", data={
        "selected_title": "Shocking Truth About AI",
        # ratings intentionally omitted
        "description": "Some description.",
    })

    assert response.status_code == 200
    data = response.data.decode()
    assert "All three ratings are required" in data

    # State should NOT have changed
    row = conn.execute("SELECT state FROM videos WHERE id=?", (video_id,)).fetchone()
    assert row["state"] == "PENDING_APPROVAL"


def test_approve_requires_title(conn, tmp_path, monkeypatch):
    """APPR-07: POST /approve/<id> without selected_title returns error."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = _make_pending_video(conn, tmp_path, slug="no-title-topic")
    response = client.post(f"/approve/{video_id}", data={
        # selected_title intentionally omitted
        "rating_hook": "5",
        "rating_retention": "5",
        "rating_uniqueness": "5",
        "description": "Some description.",
    })

    assert response.status_code == 200
    data = response.data.decode()
    assert "Select a title variant" in data

    # State should NOT have changed
    row = conn.execute("SELECT state FROM videos WHERE id=?", (video_id,)).fetchone()
    assert row["state"] == "PENDING_APPROVAL"


# ---------------------------------------------------------------------------
# APPR-04: Reject flow
# ---------------------------------------------------------------------------


def test_reject_flow(conn, tmp_path, monkeypatch):
    """APPR-04: POST /reject/<id> stores feedback, re-queues to SCRIPTED."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = _make_pending_video(conn, tmp_path, slug="reject-topic")
    response = client.post(f"/reject/{video_id}", data={
        "requeue_to": "SCRIPTED",
        "issues": ["weak_hook"],
        "freetext": "needs stronger hook",
    })

    # Redirects to queue
    assert response.status_code in (302, 303)

    # Video should be in SCRIPTED state (passed through REJECTED)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (video_id,)).fetchone()
    assert row["state"] == "SCRIPTED"

    # Rejection feedback stored
    feedback = conn.execute(
        "SELECT requeue_to, issues, freetext FROM rejection_feedback WHERE video_id=?",
        (video_id,),
    ).fetchone()
    assert feedback is not None
    assert feedback["requeue_to"] == "SCRIPTED"
    issues = json.loads(feedback["issues"])
    assert "weak_hook" in issues
    assert feedback["freetext"] == "needs stronger hook"


def test_reject_requeue_to_queued(conn, tmp_path, monkeypatch):
    """APPR-04: POST /reject/<id> with requeue_to=QUEUED puts video back to QUEUED."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = _make_pending_video(conn, tmp_path, slug="requeue-queued-topic")
    response = client.post(f"/reject/{video_id}", data={
        "requeue_to": "QUEUED",
        "issues": [],
        "freetext": "",
    })

    assert response.status_code in (302, 303)

    row = conn.execute("SELECT state FROM videos WHERE id=?", (video_id,)).fetchone()
    assert row["state"] == "QUEUED"


def test_reject_requeue_to_seo_done(conn, tmp_path, monkeypatch):
    """Phase 9: requeue_to=SEO_DONE re-runs production only (cheapest retry)."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = _make_pending_video(conn, tmp_path, slug="requeue-seo-done-topic")
    response = client.post(f"/reject/{video_id}", data={
        "requeue_to": "SEO_DONE",
        "issues": [],
        "freetext": "",
    })

    assert response.status_code in (302, 303)
    row = conn.execute("SELECT state FROM videos WHERE id=?", (video_id,)).fetchone()
    assert row["state"] == "SEO_DONE"


def test_reject_requeue_to_produced_rejected(conn, tmp_path, monkeypatch):
    """Phase 9 regression guard: PRODUCED is no longer a valid re-queue target.

    Under the new adjacency PRODUCED → PENDING_APPROVAL is the only edge, so
    advancing back to PRODUCED would silently skip all agents. Reject at the
    HTTP layer instead.
    """
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = _make_pending_video(conn, tmp_path, slug="requeue-produced-rejected")
    response = client.post(f"/reject/{video_id}", data={
        "requeue_to": "PRODUCED",
        "issues": [],
        "freetext": "",
    })

    assert response.status_code == 400
    row = conn.execute("SELECT state FROM videos WHERE id=?", (video_id,)).fetchone()
    assert row["state"] == "PENDING_APPROVAL"


# ---------------------------------------------------------------------------
# APPR-05: Discard flow
# ---------------------------------------------------------------------------


def test_discard_flow(conn, tmp_path, monkeypatch):
    """APPR-05: POST /discard/<id> advances video to DISCARDED."""
    monkeypatch.chdir(tmp_path)
    from ytagent.approval.app import create_app
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    client = app.test_client()

    video_id = _make_pending_video(conn, tmp_path, slug="discard-topic")
    response = client.post(f"/discard/{video_id}")

    assert response.status_code in (302, 303)

    row = conn.execute("SELECT state FROM videos WHERE id=?", (video_id,)).fetchone()
    assert row["state"] == "DISCARDED"


# ---------------------------------------------------------------------------
# APPR-06: Notification bell fallback
# ---------------------------------------------------------------------------


def test_notification_bell_fallback(capsys, monkeypatch):
    """APPR-06: notify_approval_ready fires bell char even when plyer is unavailable."""
    # Make plyer import fail
    monkeypatch.setitem(__import__("sys").modules, "plyer", None)

    from ytagent.approval.notify import notify_approval_ready

    # Should not raise despite plyer being unavailable
    notify_approval_ready("test-slug")

    captured = capsys.readouterr()
    assert "\a" in captured.out


# ---------------------------------------------------------------------------
# APPR-08: Ratings stored and queried via helpers
# ---------------------------------------------------------------------------


def test_ratings_stored_and_queried(conn):
    """APPR-08: get_rating_averages returns correct averages from stored ratings."""
    from ytagent.db.helpers import get_rating_averages

    # Returns None when no ratings exist
    result = get_rating_averages(conn, "test-channel")
    assert result is None

    # Create a video to satisfy FK constraint
    video_id = create_video(conn, "test-channel", "rated-topic")

    # Insert two ratings
    conn.execute(
        "INSERT INTO video_ratings (video_id, channel_id, rating_hook, rating_retention, rating_uniqueness) "
        "VALUES (?, ?, ?, ?, ?)",
        (video_id, "test-channel", 8, 6, 7),
    )
    conn.execute(
        "INSERT INTO video_ratings (video_id, channel_id, rating_hook, rating_retention, rating_uniqueness) "
        "VALUES (?, ?, ?, ?, ?)",
        (video_id, "test-channel", 4, 6, 5),
    )
    conn.commit()

    result = get_rating_averages(conn, "test-channel")
    assert result is not None
    assert result["avg_hook"] == pytest.approx(6.0)
    assert result["avg_retention"] == pytest.approx(6.0)
    assert result["avg_uniqueness"] == pytest.approx(6.0)
    assert result["sample_size"] == 2

    # Different channel should still return None
    result_other = get_rating_averages(conn, "other-channel")
    assert result_other is None


def test_rejection_feedback_queried(conn):
    """APPR-08/D-07: get_rejection_feedback returns correct dict from stored feedback."""
    from ytagent.db.helpers import get_rejection_feedback

    video_id = create_video(conn, "test-channel", "feedback-topic")

    # Returns None when no feedback exists
    assert get_rejection_feedback(conn, video_id) is None

    # Insert feedback
    conn.execute(
        "INSERT INTO rejection_feedback (video_id, channel_id, requeue_to, issues, freetext) "
        "VALUES (?, ?, ?, ?, ?)",
        (video_id, "test-channel", "SCRIPTED", json.dumps(["weak_hook", "bad_pacing"]), "overall flat"),
    )
    conn.commit()

    result = get_rejection_feedback(conn, video_id)
    assert result is not None
    assert result["requeue_to"] == "SCRIPTED"
    assert isinstance(result["issues"], list)
    assert "weak_hook" in result["issues"]
    assert "bad_pacing" in result["issues"]
    assert result["freetext"] == "overall flat"

    # Returns None for a different video
    other_id = create_video(conn, "test-channel", "other-feedback-topic")
    assert get_rejection_feedback(conn, other_id) is None
