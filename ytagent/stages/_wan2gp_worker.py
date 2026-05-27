"""Subprocess entry point for the wan2gp conda-env python.

Runs under ``WAN2GP_PYTHON`` (NOT the YTAgent venv), because wan2gp pins
``moviepy==1.0.3`` which is incompatible with YTAgent's ``moviepy>=2.0``
requirement. See ``.planning/phases/08-*/08-VENV-COMPAT.md`` for the
architectural decision.

Protocol: line-delimited JSON over stdin/stdout, UTF-8.

    Parent -> Worker:
        {"op":"init","root":"<abs>","output_dir":"<abs>"}
        {"op":"run_task","settings":{...}}
        {"op":"close"}

    Worker -> Parent (one response per request, in order):
        {"status":"ok","op":"init"}
        {"status":"ok","op":"run_task","generated_files":[...]}
        {"status":"error","op":"run_task","errors":[...]}
        {"status":"ok","op":"close"}

Exit code: 0 on clean close; non-zero only on startup failure before the first
response is emitted (e.g. bad root / missing shared.api).

IMPORTANT: This module must run unmodified under Python 3.10-3.12 (wan2gp env
may be any of these). Do NOT add YTAgent imports here -- this process does NOT
see YTAgent's code on sys.path and should not depend on it.
"""
from __future__ import annotations

import contextlib
import json
import os
import sys
import traceback


@contextlib.contextmanager
def _silence_fd_stdout():
    """Redirect file descriptor 1 (stdout) to fd 2 (stderr) at the OS level.

    contextlib.redirect_stdout only swaps sys.stdout -- it does not catch C
    extensions or os.write(1, ...) calls. wan2gp's "Powered by WanGP" banner
    is emitted through an fd-level write, so we need this stronger guarantee
    to keep the JSON IPC channel clean.
    """
    sys.stdout.flush()
    saved = os.dup(1)
    try:
        os.dup2(2, 1)
        yield
    finally:
        sys.stdout.flush()
        os.dup2(saved, 1)
        os.close(saved)


def _emit(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload) + "\n")
    sys.stdout.flush()


def _err(op: str, exc: BaseException) -> dict:
    return {
        "status": "error",
        "op": op,
        "errors": [f"{type(exc).__name__}: {exc}"],
        "traceback": traceback.format_exc(limit=3),
    }


def main() -> int:
    # argv[1] is the wan2gp root (resolved absolute path, validated by parent).
    if len(sys.argv) < 2:
        _emit({"status": "error", "op": "startup",
               "errors": ["missing argv[1] (wan2gp_root)"]})
        return 2

    wan2gp_root = sys.argv[1]
    try:
        sys.path.insert(0, wan2gp_root)
        # wan2gp prints banners to stdout on import (e.g. "[GGUF][llama.cpp
        # CUDA]...", "Powered by WanGP..."). Our stdout is the JSON IPC
        # channel -- divert wan2gp's chatter to stderr so the parent only
        # parses protocol frames.
        with _silence_fd_stdout():
            from shared.api import init as _wan2gp_init  # noqa: E402
    except Exception as e:
        _emit(_err("startup", e))
        return 3

    session = None
    try:
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            try:
                msg = json.loads(line)
            except json.JSONDecodeError as e:
                _emit({"status": "error", "op": "parse",
                       "errors": [f"JSONDecodeError: {e}"]})
                continue

            op = msg.get("op")

            if op == "init":
                if session is not None:
                    _emit({"status": "error", "op": "init",
                           "errors": ["already initialized"]})
                    continue
                try:
                    with _silence_fd_stdout():
                        session = _wan2gp_init(
                            root=msg["root"],
                            output_dir=msg.get("output_dir"),
                        )
                    _emit({"status": "ok", "op": "init"})
                except Exception as e:
                    _emit(_err("init", e))

            elif op == "run_task":
                if session is None:
                    _emit({"status": "error", "op": "run_task",
                           "errors": ["session not initialized"]})
                    continue
                try:
                    with _silence_fd_stdout():
                        result = session.run_task(msg["settings"])
                    if getattr(result, "success", False) and getattr(
                        result, "generated_files", None
                    ):
                        _emit({
                            "status": "ok",
                            "op": "run_task",
                            "generated_files": list(result.generated_files),
                        })
                    else:
                        errors = []
                        for err in (getattr(result, "errors", None) or []):
                            msg_txt = getattr(err, "message", None) or str(err)
                            errors.append(msg_txt)
                        if not errors:
                            errors = ["<no error info>"]
                        _emit({"status": "error", "op": "run_task", "errors": errors})
                except Exception as e:
                    _emit(_err("run_task", e))

            elif op == "close":
                if session is not None:
                    try:
                        session.close()
                    except Exception:
                        pass
                    session = None
                _emit({"status": "ok", "op": "close"})
                return 0

            else:
                _emit({"status": "error", "op": op or "unknown",
                       "errors": [f"unknown op: {op!r}"]})
    finally:
        # EOF without explicit close -- still try to release VRAM
        if session is not None:
            try:
                session.close()
            except Exception:
                pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
