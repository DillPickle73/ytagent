"""Per-stage output validators. Each returns a ValidationResult; the
orchestrator stamps <stage>_verified_at only when ok is True, and uses
error_kind to drive retry policy."""

from dataclasses import dataclass
from pathlib import Path

from pydantic import ValidationError

from ytagent.schemas import ScriptModel, SeoMetadata

# Error taxonomy (Harnesses.md §3). Keep in sync with state_machine.ERROR_KINDS.
ERROR_VALIDATION = "validation"
ERROR_TOOL = "tool_error"
ERROR_FATAL = "fatal"


@dataclass
class ValidationResult:
    ok: bool
    error_kind: str | None = None
    detail: str | None = None

    @classmethod
    def passed(cls) -> "ValidationResult":
        return cls(ok=True)

    @classmethod
    def failed(cls, kind: str, detail: str) -> "ValidationResult":
        return cls(ok=False, error_kind=kind, detail=detail)


def validate_script(script: dict) -> ValidationResult:
    try:
        ScriptModel.model_validate(script)
    except ValidationError as e:
        return ValidationResult.failed(ERROR_VALIDATION, str(e))
    return ValidationResult.passed()


def validate_seo(metadata: dict) -> ValidationResult:
    try:
        SeoMetadata.model_validate(metadata)
    except ValidationError as e:
        return ValidationResult.failed(ERROR_VALIDATION, str(e))
    return ValidationResult.passed()


def validate_production(video_path: "str | Path") -> ValidationResult:
    """Production output is a rendered MP4, not JSON. The stage itself runs the
    ffprobe dimension/duration assertion (Phase 8). The gate confirms the
    artifact exists and is non-trivial in size so a 0-byte / missing render is
    caught before PENDING_APPROVAL."""
    p = Path(video_path)
    if not p.exists():
        return ValidationResult.failed(ERROR_TOOL, f"render missing: {p}")
    if p.stat().st_size < 1024:
        return ValidationResult.failed(
            ERROR_TOOL, f"render too small: {p.stat().st_size}B"
        )
    return ValidationResult.passed()
