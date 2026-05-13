"""Phoenix tracing bootstrap.

Entry point: init_tracing(enabled).

When enabled, launches the local Phoenix UI on :6006 and instruments the OpenAI
SDK so every chat.completions.create call emits an OpenTelemetry span. Boot
failures (port-in-use, missing package, etc.) are caught and logged; the
function returns False and the pipeline continues without traces. Observability
must never block production work.
"""
import sys
from loguru import logger


def init_tracing(enabled: bool = False) -> bool:
    """Boot Phoenix and patch the OpenAI SDK if enabled.

    Returns True if instrumentation activated, False otherwise. Failure is
    non-fatal.
    """
    if not enabled:
        return False
    try:
        # Phoenix's startup banner contains emoji (U+1F30D) which crashes
        # Windows default cp1252 stdout. Reconfigure to UTF-8 before launch
        # so the banner — and any future emoji from Phoenix — render safely.
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")

        import phoenix as px
        from openinference.instrumentation.openai import OpenAIInstrumentor

        px.launch_app()
        OpenAIInstrumentor().instrument()
        logger.info("[telemetry] Phoenix at http://localhost:6006")
        return True
    except Exception as e:
        logger.warning(
            f"[telemetry] Phoenix init failed; continuing without traces: {e}"
        )
        return False
