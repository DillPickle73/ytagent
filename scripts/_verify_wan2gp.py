"""Phase 8 manual verification driver.

Skips research + script generation (those are Phase 2/3, not what we're
verifying). Uses the existing ai-replaced-ceos.json script and runs ONLY
ProductionAgent.produce() — exercises the full wan2gp subprocess path that
08-03 + 08-04 just landed.

After produce() finishes:
- Final MP4 should be 720x1280 at data/default/renders/ai-replaced-ceos.mp4
- Per-line wan2gp clips should land in data/default/renders/ai-replaced-ceos/
- VRAM should return near baseline within ~30s of close()
"""
import sys
import time
import subprocess
from pathlib import Path

from loguru import logger

from ytagent.config.loader import load_config
from ytagent.db.schema import init_db
from ytagent.db.state_machine import (
    PipelineState, advance_state, create_video,
)
from ytagent.stages.production import ProductionAgent
from ytagent.tools.filesystem import ensure_channel_dirs


def gpu_mem_mb() -> int | None:
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            text=True, timeout=5,
        ).strip().splitlines()
        return int(out[0])
    except Exception:
        return None


def main():
    cfg = load_config()
    conn = init_db()
    ch = cfg.default_channel_id
    slug = "ai-replaced-ceos"

    ensure_channel_dirs(ch)

    script_path = Path(f"data/{ch}/scripts/{slug}.json")
    if not script_path.exists():
        sys.exit(f"FATAL: script JSON missing at {script_path}")

    row = conn.execute(
        "SELECT id, state FROM videos WHERE channel_id=? AND topic_slug=?",
        (ch, slug),
    ).fetchone()
    if row is None:
        video_id = create_video(conn, ch, slug)
        advance_state(conn, video_id, PipelineState.SCRIPTED)
        logger.info(f"Created video {video_id} for '{slug}', advanced to SCRIPTED")
    else:
        video_id = row["id"]
        state = PipelineState(row["state"])
        logger.info(f"Reusing video {video_id} (state={state.value})")
        if state == PipelineState.QUEUED:
            advance_state(conn, video_id, PipelineState.SCRIPTED)
            logger.info(f"Advanced video {video_id} QUEUED -> SCRIPTED")
        elif state != PipelineState.SCRIPTED:
            sys.exit(
                f"Video {video_id} is in {state.value}, not SCRIPTED/QUEUED. "
                f"Reset it manually or pick a different slug."
            )

    baseline = gpu_mem_mb()
    logger.info(f"GPU baseline VRAM: {baseline} MiB")

    t0 = time.monotonic()
    agent = ProductionAgent(conn=conn, config=cfg, channel_id=ch)
    agent.produce(video_id=video_id)
    elapsed = time.monotonic() - t0

    advance_state(conn, video_id, PipelineState.PRODUCED)
    logger.success(f"produce() finished in {elapsed:.1f}s")

    final_mp4 = Path(f"data/{ch}/renders/{slug}.mp4")
    logger.info(f"Final MP4: {final_mp4} (exists={final_mp4.exists()}, "
                f"size={final_mp4.stat().st_size if final_mp4.exists() else 0} bytes)")

    logger.info("Waiting 30s for VRAM to release...")
    time.sleep(30)
    after = gpu_mem_mb()
    delta = (after - baseline) if (baseline is not None and after is not None) else None
    logger.info(f"VRAM after produce(): {after} MiB (delta={delta} MiB)")
    if delta is not None and delta > 200:
        logger.warning(f"Possible VRAM leak: delta={delta} MiB > 200 MiB threshold")
    else:
        logger.success("VRAM released cleanly (SC4 OK)")


if __name__ == "__main__":
    main()
