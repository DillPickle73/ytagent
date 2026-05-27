import json
import sqlite3
from pathlib import Path

from flask import (
    Flask, abort, flash, redirect, render_template,
    request, send_file, url_for,
)
from loguru import logger

from ytagent.db.state_machine import PipelineState, advance_state, is_fully_verified


def create_app(conn: sqlite3.Connection, config=None) -> Flask:
    app = Flask(__name__, template_folder="templates")
    app.secret_key = "ytagent-approval-local"
    app.config["CONN"] = conn
    app.config["APP_CONFIG"] = config

    @app.route("/")
    def queue():
        rows = conn.execute(
            "SELECT id, channel_id, topic_slug, created_at, updated_at "
            "FROM videos WHERE state = ? ORDER BY updated_at ASC",
            (PipelineState.PENDING_APPROVAL.value,),
        ).fetchall()
        return render_template("queue.html", videos=[dict(r) for r in rows])

    @app.route("/review/<int:video_id>")
    def review(video_id):
        row = conn.execute(
            "SELECT id, channel_id, topic_slug, state FROM videos WHERE id = ?",
            (video_id,),
        ).fetchone()
        if row is None or row["state"] != PipelineState.PENDING_APPROVAL.value:
            abort(404)
        video = dict(row)
        ch = video["channel_id"]
        slug = video["topic_slug"]

        # Load metadata JSON (title variants, description, tags)
        meta_path = Path(f"data/{ch}/metadata/{slug}.json")
        metadata = json.loads(meta_path.read_text()) if meta_path.exists() else {}

        # Load script JSON
        script_path = Path(f"data/{ch}/scripts/{slug}.json")
        script = json.loads(script_path.read_text()) if script_path.exists() else {}

        # Build media paths (relative to data/)
        video_media = f"{ch}/renders/{slug}.mp4"
        thumb_media = f"{ch}/thumbnails/{slug}.png"

        return render_template(
            "review.html",
            video=video,
            metadata=metadata,
            script=script,
            video_media=video_media,
            thumb_media=thumb_media,
        )

    @app.route("/approve/<int:video_id>", methods=["POST"])
    def approve(video_id):
        row = conn.execute(
            "SELECT id, channel_id, topic_slug, state FROM videos WHERE id = ?",
            (video_id,),
        ).fetchone()
        if row is None or row["state"] != PipelineState.PENDING_APPROVAL.value:
            abort(404)

        selected_title = request.form.get("selected_title", "").strip()
        r_hook = request.form.get("rating_hook", "")
        r_retention = request.form.get("rating_retention", "")
        r_uniqueness = request.form.get("rating_uniqueness", "")
        edited_description = request.form.get("description", "")

        errors = []
        if not selected_title:
            errors.append("Select a title variant before approving.")
        for name, val in [("rating_hook", r_hook), ("rating_retention", r_retention), ("rating_uniqueness", r_uniqueness)]:
            if not val or not val.isdigit() or not (1 <= int(val) <= 10):
                errors.append("All three ratings are required before approving.")
                break
        # Verification gate (Harnesses.md §4): refuse approval until every stage's
        # output has passed validation (script/seo/production verified_at set).
        if not is_fully_verified(conn, video_id):
            errors.append("Video has not passed all stage validations and cannot be approved.")

        if errors:
            # Re-render review with errors
            video = dict(row)
            ch = video["channel_id"]
            slug = video["topic_slug"]
            meta_path = Path(f"data/{ch}/metadata/{slug}.json")
            metadata = json.loads(meta_path.read_text()) if meta_path.exists() else {}
            script_path = Path(f"data/{ch}/scripts/{slug}.json")
            script = json.loads(script_path.read_text()) if script_path.exists() else {}
            return render_template(
                "review.html",
                video=video,
                metadata=metadata,
                script=script,
                video_media=f"{ch}/renders/{slug}.mp4",
                thumb_media=f"{ch}/thumbnails/{slug}.png",
                errors=errors,
            )

        ch = row["channel_id"]
        # Store ratings (APPR-07)
        conn.execute(
            "INSERT INTO video_ratings (video_id, channel_id, rating_hook, rating_retention, rating_uniqueness) "
            "VALUES (?, ?, ?, ?, ?)",
            (video_id, ch, int(r_hook), int(r_retention), int(r_uniqueness)),
        )
        # Store selected title (APPR-03)
        conn.execute(
            "UPDATE videos SET selected_title = ? WHERE id = ?",
            (selected_title, video_id),
        )
        # Save edited description to metadata JSON (D-03)
        slug = row["topic_slug"]
        meta_path = Path(f"data/{ch}/metadata/{slug}.json")
        if meta_path.exists():
            meta = json.loads(meta_path.read_text())
            meta["description"] = edited_description
            meta_path.write_text(json.dumps(meta, indent=2))

        conn.commit()
        advance_state(conn, video_id, PipelineState.APPROVED)
        logger.info(f"[approval] Video {video_id} approved with title: {selected_title!r}")
        flash("Video approved.")
        return redirect(url_for("queue"))

    @app.route("/reject/<int:video_id>", methods=["POST"])
    def reject(video_id):
        row = conn.execute(
            "SELECT id, channel_id, state FROM videos WHERE id = ?",
            (video_id,),
        ).fetchone()
        if row is None or row["state"] != PipelineState.PENDING_APPROVAL.value:
            abort(404)

        requeue_to = request.form.get("requeue_to", "")
        valid_targets = {"QUEUED", "SCRIPTED", "SEO_DONE"}
        if requeue_to not in valid_targets:
            abort(400)

        # Collect structured issue tags (D-06)
        issue_tags = request.form.getlist("issues")
        freetext = request.form.get("freetext", "").strip()
        ch = row["channel_id"]

        # Store rejection feedback (APPR-04)
        conn.execute(
            "INSERT INTO rejection_feedback (video_id, channel_id, requeue_to, issues, freetext) "
            "VALUES (?, ?, ?, ?, ?)",
            (video_id, ch, requeue_to, json.dumps(issue_tags), freetext or None),
        )
        conn.commit()

        # Advance to REJECTED, then immediately to the target state (D-05)
        advance_state(conn, video_id, PipelineState.REJECTED)
        advance_state(conn, video_id, PipelineState(requeue_to))

        stage_labels = {"QUEUED": "Re-script", "SCRIPTED": "Re-SEO", "SEO_DONE": "Re-produce"}
        logger.info(f"[approval] Video {video_id} rejected -> {requeue_to}")
        flash(f"Video rejected and re-queued to {stage_labels.get(requeue_to, requeue_to)}.")
        return redirect(url_for("queue"))

    @app.route("/discard/<int:video_id>", methods=["POST"])
    def discard(video_id):
        row = conn.execute(
            "SELECT id, state FROM videos WHERE id = ?",
            (video_id,),
        ).fetchone()
        if row is None or row["state"] != PipelineState.PENDING_APPROVAL.value:
            abort(404)

        advance_state(conn, video_id, PipelineState.DISCARDED)
        logger.info(f"[approval] Video {video_id} discarded")
        flash("Video discarded.")
        return redirect(url_for("queue"))

    @app.route("/media/<path:filepath>")
    def media(filepath):
        """Serve local video/image files with byte-range support for video seeking."""
        full_path = Path("data") / filepath
        full_path = full_path.resolve()
        data_root = Path("data").resolve()
        if not str(full_path).startswith(str(data_root)):
            abort(403)
        if not full_path.exists():
            abort(404)

        # Determine MIME type
        suffix = full_path.suffix.lower()
        mime_map = {".mp4": "video/mp4", ".png": "image/png", ".jpg": "image/jpeg"}
        mimetype = mime_map.get(suffix, "application/octet-stream")

        # Handle byte-range requests for video seeking
        range_header = request.headers.get("Range")
        if range_header and suffix == ".mp4":
            file_size = full_path.stat().st_size
            # Parse "bytes=start-end"
            byte_range = range_header.replace("bytes=", "").split("-")
            start = int(byte_range[0])
            end = int(byte_range[1]) if byte_range[1] else file_size - 1
            end = min(end, file_size - 1)
            length = end - start + 1

            with open(full_path, "rb") as f:
                f.seek(start)
                data = f.read(length)

            response = app.response_class(
                data,
                status=206,
                mimetype=mimetype,
            )
            response.headers["Content-Range"] = f"bytes {start}-{end}/{file_size}"
            response.headers["Accept-Ranges"] = "bytes"
            response.headers["Content-Length"] = length
            return response

        return send_file(full_path, mimetype=mimetype)

    return app
