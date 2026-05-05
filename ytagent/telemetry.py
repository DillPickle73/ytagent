"""Phoenix tracing bootstrap.

Single entry point: init_tracing(enabled).

When enabled, launches the local Phoenix UI on :6006 and instruments the OpenAI
SDK so every chat.completions.create call emits an OpenTelemetry span. Boot
failures (port-in-use, missing package, etc.) are caught and logged; the
function returns False and the pipeline continues without traces. Observability
must never block production work.
"""
from loguru import logger


def init_tracing(enabled: bool = False) -> bool:
    """Boot Phoenix and patch the OpenAI SDK if enabled.

    Returns True if instrumentation activated, False otherwise. Failure is
    non-fatal.
    """
    if not enabled:
        return False
    try:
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
