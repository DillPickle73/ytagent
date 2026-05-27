"""Wan2gp client wrapper (VIDG-01, Phase 8) -- subprocess driver.

Drives the wan2gp conda-env python (``WAN2GP_PYTHON``) as a persistent
line-delimited JSON worker. ProductionAgent sees a single duck-typed interface:

    client.connect()                        # raises Wan2gpUnavailable on any failure
    client.generate_clip(prompt, out_path)  # returns Path to the moved MP4
    client.close()                          # idempotent, kill-escalates on timeout

Why subprocess (not in-process): wan2gp pins ``moviepy==1.0.3``, YTAgent requires
``moviepy>=2.0`` -- these APIs are mutually incompatible rewrites. See
``.planning/phases/08-*/08-VENV-COMPAT.md`` for the decision record.

Why persistent worker (not one-shot per clip): the LTX-2 distilled model load is
30-60 seconds. A script with N lines pays that cost once, not N times. SC4
(no VRAM leak) is preserved because ``close()`` exits the worker process, which
releases GPU memory at the OS level.

Security mitigations (see .planning/phases/08-*/08-RESEARCH.md Security Domain):

  T-08-01  Fail closed if WAN2GP_ROOT or WAN2GP_PYTHON missing/invalid
           -> Wan2gpUnavailable
  T-08-02  Path-traversal: Path(root).resolve(strict=True) + require wgp.py;
           Path(python_path).resolve(strict=True) + require is_file(); BEFORE
           any subprocess.Popen call
  T-08-03  Prompt injection via b_roll text: sanitize_wan2gp_prompt strips
           control chars (0x00-0x1F except 0x09 TAB and 0x0A LF) and caps
           length at 200 chars. Applied once at the boundary in generate_clip.
  T-08-04  Subprocess arg-injection: Popen is always called with a LIST argv
           (never a string) and with shell=False (default). No user text is
           interpolated into a shell. The only strings that flow into the
           subprocess command line are python_path, "-u", worker_file_path,
           and resolved_root -- all validated before Popen.

Portrait-resolution self-heal (RESEARCH Pitfall 2 / assumption A5):
  ``connect()`` ensures ``{resolved_root}/resolutions.json`` contains a
  ``720x1280`` entry BEFORE spawning the worker. Without this, ``run_task()``
  raises a ValueError inside wan2gp that we would see as an ``{"status":"error"}``
  for every clip. Writing is safe because we only write inside the already-
  validated resolved_root directory.
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from loguru import logger

__all__ = ["Wan2gpClient", "Wan2gpUnavailable", "sanitize_wan2gp_prompt"]

# T-08-03: allow TAB (0x09) and LF (0x0A); strip everything else below 0x20
_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b-\x1f]")
_PROMPT_MAX_LEN = 200
_WORKER_MODULE = Path(__file__).with_name("_wan2gp_worker.py")


class Wan2gpUnavailable(RuntimeError):
    """Raised by Wan2gpClient.connect() when the wan2gp worker cannot be started.

    ProductionAgent catches this to route to the Pillow fallback. The message
    should be human-readable and include the failing path / reason.
    """


def sanitize_wan2gp_prompt(text: str) -> str:
    """Strip control chars + cap length for T-08-03 prompt-injection mitigation."""
    if text is None:
        return ""
    cleaned = _CONTROL_CHAR_RE.sub("", str(text))
    return cleaned[:_PROMPT_MAX_LEN]


class Wan2gpClient:
    """Subprocess-driven wan2gp session. One instance per video production run.

    Lifecycle:
        client = Wan2gpClient(root=..., output_dir=..., python_path=..., ...)
        try:
            client.connect()           # spawns worker, waits for init:ok
            client.generate_clip(prompt, output_path)
            ...
        finally:
            client.close()             # terminate worker, idempotent

    NOTE: ``python_path`` is keyword-only with a default of "" so that callers
    from 08-04 which were written before the subprocess pivot construct the
    client with their original positional args unchanged. An empty/missing
    ``python_path`` is rejected by ``_validate_python()`` at connect() time with
    ``Wan2gpUnavailable`` -- fail-closed invariant (T-08-01) is preserved.
    The 08-04 availability gate in ``produce()`` must additionally check
    ``os.getenv("WAN2GP_PYTHON")`` and pass it here before calling connect().
    """

    def __init__(
        self,
        root: str,
        output_dir: str,
        model: str = "ltx2_distilled",
        resolution: str = "720x1280",
        video_length: int = 121,
        num_inference_steps: int = 8,
        guidance_scale: float = 3.0,
        seed: int = -1,
        negative_prompt: str = "text, watermark, logo, subtitle, blurry, low quality",
        connect_timeout_s: float = 120.0,
        generation_timeout_s: float = 900.0,
        close_timeout_s: float = 15.0,
        *,
        python_path: str = "",
    ):
        self._root_raw = root or ""
        self._python_raw = python_path or ""
        self._output_dir = output_dir
        self._model_name = model
        self._resolution = resolution
        self._video_length = video_length
        self._num_inference_steps = num_inference_steps
        self._guidance_scale = guidance_scale
        self._seed = seed
        self._negative_prompt = negative_prompt
        self._connect_timeout_s = connect_timeout_s
        self._generation_timeout_s = generation_timeout_s
        self._close_timeout_s = close_timeout_s

        self._resolved_root: Path | None = None
        self._resolved_python: Path | None = None
        self._model_obj: dict[str, Any] | None = None  # filled by _load_model_preset
        self._popen: subprocess.Popen[str] | None = None
        self._stderr_thread: threading.Thread | None = None
        self._stderr_buf: list[str] = []

    # ---------------------------------------------------------------
    # Connect
    # ---------------------------------------------------------------

    def connect(self) -> None:
        """Validate paths, self-heal resolutions.json, spawn worker, await init:ok."""
        self._validate_root()              # T-08-01 + T-08-02
        self._validate_python()            # T-08-01 + T-08-02
        self._ensure_portrait_resolution(  # RESEARCH Pitfall 2 / A5
            self._resolved_root, self._resolution
        )
        self._model_obj = self._load_model_preset(
            self._resolved_root, self._model_name
        )
        self._spawn_worker()               # T-08-04 list-form argv
        self._await_init_ok()
        logger.info(
            f"[wan2gp] Connected: root={self._resolved_root} "
            f"python={self._resolved_python} model={self._model_name} "
            f"resolution={self._resolution} video_length={self._video_length}"
        )

    def _validate_root(self) -> None:
        if not self._root_raw:
            raise Wan2gpUnavailable("WAN2GP_ROOT is empty; cannot initialize wan2gp")
        try:
            resolved = Path(self._root_raw).resolve(strict=True)
        except (FileNotFoundError, OSError) as e:
            raise Wan2gpUnavailable(
                f"WAN2GP_ROOT={self._root_raw!r} does not exist: {e}"
            ) from e
        if not resolved.is_dir():
            raise Wan2gpUnavailable(f"WAN2GP_ROOT={resolved} is not a directory")
        if not (resolved / "wgp.py").is_file():
            raise Wan2gpUnavailable(
                f"WAN2GP_ROOT={resolved} does not contain wgp.py; "
                "refusing to spawn worker (T-08-02)"
            )
        self._resolved_root = resolved

    def _validate_python(self) -> None:
        if not self._python_raw:
            raise Wan2gpUnavailable(
                "WAN2GP_PYTHON is empty; point it at the wan2gp conda env python.exe"
            )
        try:
            resolved = Path(self._python_raw).resolve(strict=True)
        except (FileNotFoundError, OSError) as e:
            raise Wan2gpUnavailable(
                f"WAN2GP_PYTHON={self._python_raw!r} does not exist: {e}"
            ) from e
        if not resolved.is_file():
            raise Wan2gpUnavailable(
                f"WAN2GP_PYTHON={resolved} is not a file"
            )
        self._resolved_python = resolved

    @staticmethod
    def _ensure_portrait_resolution(resolved_root: Path | None, resolution: str) -> None:
        """Merge ``resolutions.json`` so ``resolution`` is recognized by wan2gp."""
        if resolved_root is None:
            return
        res_file = resolved_root / "resolutions.json"
        label = f"{resolution} (9:16, portrait)"
        try:
            existing = (
                json.loads(res_file.read_text(encoding="utf-8"))
                if res_file.is_file()
                else []
            )
        except (json.JSONDecodeError, OSError) as e:
            logger.warning(
                f"[wan2gp] resolutions.json unreadable ({e}); "
                "overwriting with portrait entry"
            )
            existing = []
        if not any(
            isinstance(row, list) and len(row) >= 2 and row[1] == resolution
            for row in existing
        ):
            existing.append([label, resolution])
            res_file.write_text(json.dumps(existing, indent=2), encoding="utf-8")
            logger.info(f"[wan2gp] Registered resolution '{resolution}' in {res_file}")

    @staticmethod
    def _load_model_preset(resolved_root: Path | None, model_name: str) -> dict[str, Any]:
        """Load the ``model`` object literal from wan2gp's defaults preset file.

        08-01 Task 1 found that ``model`` is an OBJECT (name, architecture, URLs,
        preload_URLs, ltx2_pipeline), not the literal string ``"ltx2_distilled"``.
        We load the preset once at connect-time; generate_clip uses it verbatim.

        If the preset file is missing, we fall back to a minimal identifier object
        and let wan2gp resolve it. Not ideal, but survivable.
        """
        if resolved_root is None:
            return {"architecture": model_name}
        preset = resolved_root / "defaults" / f"{model_name}.json"
        if not preset.is_file():
            logger.warning(
                f"[wan2gp] preset {preset} missing; passing architecture hint only"
            )
            return {"architecture": model_name}
        try:
            data = json.loads(preset.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            logger.warning(f"[wan2gp] preset {preset} unreadable ({e}); using hint only")
            return {"architecture": model_name}
        model_obj = data.get("model")
        if isinstance(model_obj, dict):
            return model_obj
        logger.warning(
            f"[wan2gp] preset {preset} has non-object 'model' field; using hint only"
        )
        return {"architecture": model_name}

    def _spawn_worker(self) -> None:
        """T-08-04: list-form argv only; shell=False (default)."""
        assert self._resolved_python is not None
        assert self._resolved_root is not None
        args = [
            str(self._resolved_python),
            "-u",                            # unbuffered I/O -- critical for line protocol
            str(_WORKER_MODULE),
            str(self._resolved_root),
        ]
        logger.debug(f"[wan2gp] Popen args={args}")
        try:
            self._popen = subprocess.Popen(
                args,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,                    # line-buffered
            )
        except (OSError, ValueError) as e:
            raise Wan2gpUnavailable(
                f"Failed to spawn wan2gp worker: {type(e).__name__}: {e}"
            ) from e
        # Drain stderr in a background thread so it never blocks the protocol
        self._stderr_buf = []
        self._stderr_thread = threading.Thread(
            target=self._drain_stderr, daemon=True
        )
        self._stderr_thread.start()

    def _drain_stderr(self) -> None:
        assert self._popen is not None
        stderr = self._popen.stderr
        if stderr is None:
            return
        try:
            for line in stderr:
                self._stderr_buf.append(line)
                # Echo at debug level so real errors are visible in YTAgent logs
                logger.debug(f"[wan2gp.worker.stderr] {line.rstrip()}")
        except (ValueError, OSError):
            # Pipe closed during shutdown -- benign
            pass

    def _await_init_ok(self) -> None:
        """Send init op, await first response within connect_timeout_s."""
        self._send({"op": "init",
                    "root": str(self._resolved_root),
                    "output_dir": self._output_dir})
        resp = self._recv(timeout_s=self._connect_timeout_s, op_hint="init")
        if resp.get("status") != "ok":
            errs = resp.get("errors") or [str(resp)]
            raise Wan2gpUnavailable(
                f"wan2gp worker init failed: {'; '.join(errs)}"
            )

    # ---------------------------------------------------------------
    # Generate
    # ---------------------------------------------------------------

    def generate_clip(
        self,
        prompt: str,
        output_path: Path,
        seed: int | None = None,
    ) -> Path:
        if self._popen is None:
            raise RuntimeError("Wan2gpClient.generate_clip called before connect()")
        if self._popen.poll() is not None:
            raise RuntimeError(
                f"Wan2gpClient worker exited (code={self._popen.returncode}); "
                f"last stderr: {''.join(self._stderr_buf[-5:])}"
            )

        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        # T-08-03: defense in depth -- sanitize even if the caller already did
        safe_prompt = sanitize_wan2gp_prompt(prompt)
        effective_seed = self._seed if seed is None else seed

        # 08-SETTINGS-SCHEMA.md verbatim key names; `model` is the preset object.
        # wgp.py::validate_task also requires a top-level `model_type` string
        # (the preset id, e.g. "ltx2_distilled") or every task is rejected with
        # "[SKIP] No model_type specified".
        settings: dict[str, Any] = {
            "model_type": self._model_name,
            "model": self._model_obj or {"architecture": self._model_name},
            "prompt": safe_prompt,
            "resolution": self._resolution,
            "video_length": self._video_length,
            "num_inference_steps": self._num_inference_steps,
            "guidance_scale": self._guidance_scale,
            "seed": effective_seed,
            "negative_prompt": self._negative_prompt,
        }
        self._send({"op": "run_task", "settings": settings})
        resp = self._recv(
            timeout_s=self._generation_timeout_s, op_hint="run_task"
        )
        if resp.get("status") != "ok":
            errs = resp.get("errors") or [str(resp)]
            raise RuntimeError(f"wan2gp generation failed: {'; '.join(errs)}")
        generated = resp.get("generated_files") or []
        if not generated:
            raise RuntimeError(
                "wan2gp worker reported success but returned no generated_files"
            )
        src = Path(generated[0])
        if not src.exists():
            raise RuntimeError(
                f"wan2gp reported success but output file missing: {src}"
            )
        if output_path.exists():
            output_path.unlink()
        src.rename(output_path)
        logger.info(f"[wan2gp] Generated clip: {output_path}")
        return output_path

    # ---------------------------------------------------------------
    # Close
    # ---------------------------------------------------------------

    def close(self) -> None:
        """Graceful shutdown: send close op, wait, terminate, kill. Idempotent."""
        popen = self._popen
        if popen is None:
            return
        self._popen = None

        # Best-effort polite close
        try:
            if popen.poll() is None and popen.stdin and not popen.stdin.closed:
                popen.stdin.write(json.dumps({"op": "close"}) + "\n")
                popen.stdin.flush()
        except (OSError, ValueError):
            pass
        try:
            if popen.stdin and not popen.stdin.closed:
                popen.stdin.close()
        except (OSError, ValueError):
            pass

        try:
            popen.wait(timeout=self._close_timeout_s)
        except subprocess.TimeoutExpired:
            logger.warning(
                f"[wan2gp] worker did not exit in {self._close_timeout_s}s; terminating"
            )
            popen.terminate()
            try:
                popen.wait(timeout=5)
            except subprocess.TimeoutExpired:
                logger.warning("[wan2gp] worker did not respond to terminate(); kill()")
                popen.kill()
                try:
                    popen.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    logger.error("[wan2gp] worker did not die; leaking process")

        if self._stderr_thread is not None:
            self._stderr_thread.join(timeout=2)
            self._stderr_thread = None
        logger.info("[wan2gp] Session closed")

    # ---------------------------------------------------------------
    # IPC helpers
    # ---------------------------------------------------------------

    def _send(self, msg: dict) -> None:
        assert self._popen is not None and self._popen.stdin is not None
        try:
            self._popen.stdin.write(json.dumps(msg) + "\n")
            self._popen.stdin.flush()
        except (BrokenPipeError, OSError) as e:
            raise Wan2gpUnavailable(
                f"worker stdin closed unexpectedly: {e}"
            ) from e

    def _recv(self, timeout_s: float, op_hint: str) -> dict:
        """Read a single JSON line from worker stdout, honoring a wall-clock timeout."""
        assert self._popen is not None and self._popen.stdout is not None
        deadline = time.monotonic() + timeout_s
        # Use a threaded line-read because Popen.stdout has no non-blocking readline
        result: dict[str, Any] = {}
        exc: list[BaseException] = []

        def _reader() -> None:
            try:
                line = self._popen.stdout.readline()  # type: ignore[union-attr]
                if not line:
                    result["__eof__"] = True
                    return
                result.update(json.loads(line))
            except BaseException as e:  # noqa: BLE001
                exc.append(e)

        t = threading.Thread(target=_reader, daemon=True)
        t.start()
        t.join(timeout=max(0.0, deadline - time.monotonic()))
        if t.is_alive():
            raise Wan2gpUnavailable(
                f"worker {op_hint} timed out after {timeout_s}s"
            )
        if exc:
            raise Wan2gpUnavailable(
                f"worker {op_hint} read error: {exc[0]!r}"
            )
        if result.get("__eof__"):
            tail = ''.join(self._stderr_buf[-10:])
            raise Wan2gpUnavailable(
                f"worker closed stdout during {op_hint}; stderr tail: {tail}"
            )
        return result
