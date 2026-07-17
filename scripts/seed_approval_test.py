"""Seed test data for manual approval UI testing.

Creates a real video, thumbnail, metadata, and script for one video
in PENDING_APPROVAL state so the Flask approval UI can be tested
end-to-end in a browser.

Usage: python scripts/seed_approval_test.py
"""

import json
import sys
from pathlib import Path

# Ensure project root is on path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image, ImageDraw, ImageFont
from moviepy import ColorClip, TextClip, CompositeVideoClip

from ytagent.db.schema import init_db
from ytagent.db.state_machine import PipelineState, advance_state, create_video

CHANNEL = "default"
SLUG = "ai-replaced-ceos"
DATA_ROOT = Path("data")


def make_test_video():
    """Generate a 10-second 1080x1920 test video with text overlay."""
    out = DATA_ROOT / CHANNEL / "renders" / f"{SLUG}.mp4"
    out.parent.mkdir(parents=True, exist_ok=True)

    if out.exists():
        print(f"  Video already exists: {out}")
        return

    bg = ColorClip(size=(1080, 1920), color=(26, 26, 26), duration=10)
    txt = TextClip(
        text="TEST VIDEO\nApproval Gate Demo",
        font_size=60,
        color="white",
        text_align="center",
        duration=10,
    )
    txt = txt.with_position("center")
    video = CompositeVideoClip([bg, txt])
    video.write_videofile(str(out), fps=24, logger=None)
    video.close()
    print(f"  Created video: {out}")


def make_test_thumbnail():
    """Generate a 1280x720 test thumbnail with Pillow."""
    out = DATA_ROOT / CHANNEL / "thumbnails" / f"{SLUG}.png"
    out.parent.mkdir(parents=True, exist_ok=True)

    if out.exists():
        print(f"  Thumbnail already exists: {out}")
        return

    img = Image.new("RGB", (1280, 720), color=(26, 26, 26))
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("arial.ttf", 72)
        small_font = ImageFont.truetype("arial.ttf", 36)
    except OSError:
        font = ImageFont.load_default()
        small_font = font

    draw.text((640, 300), "AI REPLACED", fill="#22c55e", font=font, anchor="mm")
    draw.text((640, 400), "EVERY CEO", fill="white", font=font, anchor="mm")
    draw.text((640, 500), "The truth they don't want you to know", fill="#9ca3af", font=small_font, anchor="mm")

    img.save(str(out))
    print(f"  Created thumbnail: {out}")


def make_test_metadata():
    """Create metadata JSON with two title variants."""
    out = DATA_ROOT / CHANNEL / "metadata" / f"{SLUG}.json"
    out.parent.mkdir(parents=True, exist_ok=True)

    meta = {
        "title_a": "AI Just Replaced Every CEO — Here's What Happened Next",
        "title_b": "Why 500 Companies Fired Their CEO for an AI",
        "description": (
            "In 2026, over 500 companies quietly replaced their CEOs with AI systems. "
            "The results were shocking — profits soared 340% while employee satisfaction "
            "hit record highs. But there's a dark side no one is talking about.\n\n"
            "This is the untold story of the AI CEO revolution.\n\n"
            "#ai #ceo #business #shorts"
        ),
        "tags": [
            "ai ceo", "artificial intelligence", "business automation",
            "ai replacing jobs", "future of work", "ai revolution",
            "corporate ai", "machine learning", "tech news",
            "ai documentary", "business news", "ai 2026",
            "startup ai", "ceo replaced", "automation"
        ],
        "hashtags": ["#ai", "#business", "#shorts"],
        "thumbnail_prompt": "dramatic corporate boardroom with glowing AI hologram in CEO chair",
        "thumbnail_text": "AI REPLACED EVERY CEO",
    }
    out.write_text(json.dumps(meta, indent=2))
    print(f"  Created metadata: {out}")


def make_test_script():
    """Create script JSON with narration lines."""
    out = DATA_ROOT / CHANNEL / "scripts" / f"{SLUG}.json"
    out.parent.mkdir(parents=True, exist_ok=True)

    script = {
        "topic_title": "AI CEO Revolution",
        "hook_style": "shocking_stat",
        "narrative_arc": "mystery_reveal",
        "lines": [
            {"narration": "Five hundred companies just fired their CEO.", "b_roll": "Corporate building exterior, dramatic angle", "section": "hook"},
            {"narration": "They replaced them with artificial intelligence.", "b_roll": "Server room with blinking lights", "section": "hook"},
            {"narration": "And here's the terrifying part.", "b_roll": "Close-up of concerned faces in boardroom", "section": "setup"},
            {"narration": "Profits went up three hundred and forty percent.", "b_roll": "Stock chart surging upward", "section": "setup"},
            {"narration": "Employee satisfaction hit an all-time high.", "b_roll": "Happy workers collaborating", "section": "development"},
            {"narration": "The AI never played politics, never took a bonus, never made it personal.", "b_roll": "AI interface making decisions", "section": "development"},
            {"narration": "But there's one thing the AI couldn't do.", "b_roll": "Empty CEO office chair spinning", "section": "twist"},
            {"narration": "It couldn't take the blame when things went wrong.", "b_roll": "News headlines about AI failures", "section": "twist"},
            {"narration": "Follow for part two.", "b_roll": "Channel logo with subscribe animation", "section": "cta"},
        ],
    }
    out.write_text(json.dumps(script, indent=2))
    print(f"  Created script: {out}")


def seed_db():
    """Create a video record and advance it to PENDING_APPROVAL."""
    conn = init_db("data/ytagent.db")

    # Check if already seeded
    existing = conn.execute(
        "SELECT id, state FROM videos WHERE topic_slug = ? AND channel_id = ?",
        (SLUG, CHANNEL),
    ).fetchone()

    if existing:
        if existing["state"] == PipelineState.PENDING_APPROVAL.value:
            print(f"  Video #{existing['id']} already in PENDING_APPROVAL")
            return conn, existing["id"]
        else:
            print(f"  Video #{existing['id']} exists in state {existing['state']}, creating new one")

    video_id = create_video(conn, CHANNEL, SLUG)
    advance_state(conn, video_id, PipelineState.SCRIPTED)
    advance_state(conn, video_id, PipelineState.PRODUCED)
    advance_state(conn, video_id, PipelineState.SEO_DONE)
    advance_state(conn, video_id, PipelineState.PENDING_APPROVAL)
    print(f"  Created video #{video_id} in PENDING_APPROVAL state")
    return conn, video_id


def main():
    print("Seeding approval test data...\n")

    print("[1/5] Generating test video (10s, 1080x1920)...")
    make_test_video()

    print("[2/5] Generating test thumbnail (1280x720)...")
    make_test_thumbnail()

    print("[3/5] Creating metadata JSON...")
    make_test_metadata()

    print("[4/5] Creating script JSON...")
    make_test_script()

    print("[5/5] Seeding database record...")
    conn, video_id = seed_db()

    print(f"\nDone! Video #{video_id} is ready for review.")
    print(f"\nStarting Flask server at http://127.0.0.1:5000 ...")
    print("Press Ctrl+C to stop.\n")

    from ytagent.approval.app import create_app
    app = create_app(conn)
    app.run(host="127.0.0.1", port=5000, debug=True)


if __name__ == "__main__":
    main()
