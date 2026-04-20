"""VRAM handoff helpers (Phase 9 / VRAM-02, VRAM-03).

Shells out to LM Studio's bundled `lms` CLI to evict the currently-loaded
model from GPU VRAM before ProductionAgent starts wan2gp. Failures are
swallowed and reported as a bool so the orchestrator can warn and continue
(VRAM-03).
"""
from __future__ import annotations

import subprocess

from loguru import logger


def unload_lm_studio_model(
    enabled: bool,
    timeout_s: float,
    model: str | None = None,
) -> bool:
    """Evict the LM Studio model via `lms unload`.

    Returns True on success (including when disabled). Returns False on any
    failure path — `lms` missing, nonzero exit, timeout, unexpected OSError.
    Never raises.
    """
    if not enabled:
        logger.info("[vram] LM Studio unload disabled by config; skipping")
        return True

    cmd = ["lms", "unload", model] if model else ["lms", "unload", "--all"]
    try:
        result = subprocess.run(
            cmd,
            timeout=timeout_s,
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        logger.warning(
            "[vram] `lms` CLI not on PATH; skipping unload. Install LM Studio "
            "or set lm_studio_unload_enabled=false to silence this warning."
        )
        return False
    except subprocess.TimeoutExpired:
        logger.warning(f"[vram] `lms unload` timed out after {timeout_s}s")
        return False
    except OSError as e:
        logger.warning(f"[vram] `lms unload` raised unexpected OSError: {e}")
        return False

    if result.returncode == 0:
        logger.info(f"[vram] LM Studio unload ok: {result.stdout.strip()}")
        return True

    tail = (result.stderr or result.stdout or "").strip()
    logger.warning(
        f"[vram] `lms unload` exit={result.returncode}; continuing. stderr: {tail}"
    )
    return False
