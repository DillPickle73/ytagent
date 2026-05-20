"""VRAM handoff helper (Week 2 llama-server migration).

Frees GPU VRAM before the production stage by terminating the llama-server
process that is listening on the LLM port.

Why kill the process (vs. LM Studio's old `lms unload`)? LM Studio kept its
server alive and merely evicted the model from VRAM, lazy-reloading on the next
request. llama-server ties the model to the process lifetime — there is no
"unload but keep serving". So freeing VRAM means terminating the process;
re-spawn it with scripts/start_llm.ps1 before the next pipeline run.

Failures are swallowed and reported as a bool so the orchestrator can warn and
continue (VRAM-03). Never raises.
"""
from __future__ import annotations

import subprocess

from loguru import logger


def unload_llm(enabled: bool, timeout_s: float, port: int = 8080) -> bool:
    """Terminate the llama-server process listening on ``port`` to free VRAM.

    Returns True on success, including when disabled and when nothing is
    listening (idempotent — a no-op is a success). Returns False on timeout,
    missing PowerShell, nonzero exit, or unexpected OSError. Never raises.
    """
    if not enabled:
        logger.info("[vram] LLM unload disabled by config; skipping")
        return True

    # Windows-native: find the PID owning the listen port and force-kill it.
    # SilentlyContinue makes "nothing listening" a clean no-op (exit 0).
    ps_script = (
        f"$c = Get-NetTCPConnection -LocalPort {port} -State Listen "
        f"-ErrorAction SilentlyContinue; "
        f"if ($c) {{ $c.OwningProcess | Sort-Object -Unique | "
        f"ForEach-Object {{ Stop-Process -Id $_ -Force }} }}"
    )
    cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_script]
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
            "[vram] `powershell` not on PATH; cannot unload llama-server. "
            "Set llm_unload_enabled=false to silence this warning."
        )
        return False
    except subprocess.TimeoutExpired:
        logger.warning(f"[vram] LLM unload timed out after {timeout_s}s")
        return False
    except OSError as e:
        logger.warning(f"[vram] LLM unload raised unexpected OSError: {e}")
        return False

    if result.returncode == 0:
        logger.info(
            f"[vram] llama-server on port {port} terminated (or none running)"
        )
        return True

    tail = (result.stderr or result.stdout or "").strip()
    logger.warning(
        f"[vram] LLM unload exit={result.returncode}; continuing. stderr: {tail}"
    )
    return False
