import sqlite3
import threading
from loguru import logger
from ytagent.agents.production import ProductionAgent
from ytagent.agents.research import ResearchAgent
from ytagent.agents.script import ScriptAgent
from ytagent.agents.seo_thumbnail import SeoThumbnailAgent
from ytagent.approval.app import create_app
from ytagent.approval.notify import notify_approval_ready
from ytagent.config.models import AppConfig
from ytagent.db.helpers import (
    load_script_artifact,
    load_metadata_artifact,
    production_output_path,
)
from ytagent.db.state_machine import (
    PipelineState,
    advance_state,
    create_video,
    mark_verified,
    TRANSITIONS,
    FAILED_STATES,
)
from ytagent.tools.vram import unload_llm
from ytagent.validation import validate_script, validate_seo, validate_production

# Maps each state to the next success state and the agent that handles it.
# None as agent_name means auto-advance (no agent work required).
# Order satisfies VRAM-01: all LLM stages (script, seo_thumbnail) complete
# before the GPU-heavy production stage begins.
PIPELINE_STAGES = [
    (PipelineState.QUEUED,      PipelineState.SCRIPTED,          "script"),
    (PipelineState.SCRIPTED,    PipelineState.SEO_DONE,          "seo_thumbnail"),
    (PipelineState.SEO_DONE,    PipelineState.PRODUCED,          "production"),
    (PipelineState.PRODUCED,    PipelineState.PENDING_APPROVAL,  None),   # auto-advance
]

# Maps each from-state to its corresponding FAILED_* state for error handling
STAGE_FAIL_MAP = {
    PipelineState.QUEUED:      PipelineState.FAILED_SCRIPT,
    PipelineState.SCRIPTED:    PipelineState.FAILED_SEO,
    PipelineState.SEO_DONE:    PipelineState.FAILED_PRODUCTION,
}

# Maps PIPELINE_STAGES agent_name strings to their classes so we can read
# class-level attributes (e.g. prompt_version) without instantiating an agent.
# Used on both success and failure transitions, where the failure case must
# work even if the agent constructor itself raised. ResearchAgent is excluded
# because it runs on-demand via run_research(), not in the per-video loop.
AGENT_CLASS = {
    "script":        ScriptAgent,
    "seo_thumbnail": SeoThumbnailAgent,
    "production":    ProductionAgent,
}

# Weeks 3-4 reliability layer: each stage's output is validated before its
# verified_at column is stamped. Keys match PIPELINE_STAGES agent_name strings
# and state_machine.VERIFIED_AT_COLUMNS keys.
STAGE_VALIDATORS = {
    "script":        ("script",   validate_script),
    "seo_thumbnail": ("metadata", validate_seo),
    "production":    ("video",    validate_production),
}


class StageValidationError(ValueError):
    """Raised when a stage's output fails its schema/artifact validation. Carries
    an error taxonomy kind so the orchestrator records it on the failed transition."""

    def __init__(self, error_kind: str, detail: str):
        super().__init__(detail)
        self.error_kind = error_kind


def _classify_exception(exc: Exception) -> str:
    """Map a raised exception to the structured error taxonomy."""
    from openai import (
        APIConnectionError,
        APITimeoutError,
        RateLimitError,
        InternalServerError,
    )

    if isinstance(exc, StageValidationError):
        return exc.error_kind
    if isinstance(exc, (APIConnectionError, APITimeoutError, RateLimitError, InternalServerError)):
        return "transient"
    if isinstance(exc, (ValueError, KeyError)):
        return "validation"
    return "fatal"


class Orchestrator:
    """Pipeline orchestrator: advances one video at a time through all stages.

    In Phase 1 all agents are stubs — the orchestrator advances state directly.
    Real agents will be wired in Phases 2-5.
    """

    def __init__(self, conn: sqlite3.Connection, config: AppConfig):
        self.conn = conn
        self.config = config
        self.max_retries = config.pipeline.max_retries  # 2 per D-11

    def start_approval_server(self) -> None:
        """Start Flask approval server in a daemon thread (D-13).

        The server runs at localhost:{approval_port} and stays alive until
        the process exits. Called once at orchestrator startup.
        """
        app = create_app(self.conn, self.config)
        port = self.config.approval.port

        def _run():
            app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False)

        t = threading.Thread(target=_run, daemon=True, name="approval-server")
        t.start()
        logger.info(f"[orchestrator] Approval server started at http://127.0.0.1:{port}")

    def _run_validation_gate(self, agent_name: str, video_id: int, channel_id: str) -> None:
        """Validate the stage's output artifact; stamp <stage>_verified_at on pass.

        On a validation miss, raises StageValidationError carrying the error
        taxonomy kind so the caller records it on the FAILED_* transition.
        """
        slug = self.conn.execute(
            "SELECT topic_slug FROM videos WHERE id=?", (video_id,)
        ).fetchone()["topic_slug"]
        artifact_kind, validator = STAGE_VALIDATORS[agent_name]
        if artifact_kind == "script":
            result = validator(load_script_artifact(channel_id, slug))
        elif artifact_kind == "metadata":
            result = validator(load_metadata_artifact(channel_id, slug))
        else:  # "video"
            result = validator(production_output_path(channel_id, slug))
        if not result.ok:
            raise StageValidationError(
                result.error_kind or "validation",
                f"{agent_name} validation failed: {result.detail}",
            )
        mark_verified(self.conn, video_id, agent_name)
        logger.info(f"[orchestrator] {agent_name} output verified for video {video_id}")

    def process_video(self, video_id: int) -> PipelineState:
        """Process a single video through the pipeline until PENDING_APPROVAL or failure.

        Returns the final PipelineState reached.
        """
        for from_state, to_state, agent_name in PIPELINE_STAGES:
            row = self.conn.execute(
                "SELECT state, retry_count FROM videos WHERE id=?", (video_id,)
            ).fetchone()
            current = PipelineState(row["state"])

            if current != from_state:
                # Skip stages already passed (e.g. resuming a partial run)
                continue

            logger.info(
                f"[orchestrator] Processing video {video_id}: "
                f"{from_state.value} -> {to_state.value}"
            )

            # Capture prompt_version from the agent CLASS (not instance) so it
            # survives constructor failures. None for the auto-advance step
            # (agent_name is None) and for ProductionAgent (no LLM).
            prompt_version = (
                getattr(AGENT_CLASS[agent_name], "prompt_version", None)
                if agent_name in AGENT_CLASS
                else None
            )

            try:
                if agent_name:
                    ch = self.conn.execute(
                        "SELECT channel_id FROM videos WHERE id=?", (video_id,)
                    ).fetchone()["channel_id"]
                    if agent_name == "script":
                        agent = ScriptAgent(conn=self.conn, config=self.config, channel_id=ch)
                        agent.generate(video_id=video_id)
                    elif agent_name == "production":
                        # VRAM-02/03: evict the LM Studio model before wan2gp starts.
                        # Failure is logged inside unload_llm; we never block on it.
                        unload_ok = unload_llm(
                            enabled=self.config.agents.llm_unload_enabled,
                            timeout_s=self.config.agents.llm_unload_timeout_s,
                            model=self.config.agents.llm_model,
                        )
                        logger.info(
                            f"[orchestrator] VRAM handoff: unload_ok={unload_ok}; "
                            f"starting production for video {video_id}"
                        )
                        agent = ProductionAgent(conn=self.conn, config=self.config, channel_id=ch)
                        agent.produce(video_id=video_id)
                    elif agent_name == "seo_thumbnail":
                        agent = SeoThumbnailAgent(conn=self.conn, config=self.config, channel_id=ch)
                        agent.generate_metadata(video_id=video_id)
                    else:
                        logger.info(
                            f"[orchestrator] Agent '{agent_name}' would run here (stub)"
                        )
                # Weeks 3-4 validation gate: validate the artifact this stage
                # produced and stamp <stage>_verified_at. A miss raises
                # StageValidationError, routed to FAILED_* below. Each stage also
                # self-validates before its own success-advance (script re-prompt
                # loop, SEO hard-validate, production ffprobe), so on the happy
                # path this gate confirms and stamps rather than re-failing.
                if agent_name in STAGE_VALIDATORS:
                    self._run_validation_gate(agent_name, video_id, ch)

                # Some agents (e.g. SeoThumbnailAgent) advance state internally
                # on success. Skip the redundant transition so we don't get
                # "Invalid transition SEO_DONE -> SEO_DONE".
                current_after = PipelineState(
                    self.conn.execute(
                        "SELECT state FROM videos WHERE id=?", (video_id,)
                    ).fetchone()["state"]
                )
                if current_after != to_state:
                    advance_state(self.conn, video_id, to_state, prompt_version=prompt_version)
            except Exception as e:
                kind = _classify_exception(e)
                fail_state = STAGE_FAIL_MAP.get(from_state)
                # Guard: agent may have already advanced to FAILED state internally
                current_after = PipelineState(
                    self.conn.execute(
                        "SELECT state FROM videos WHERE id=?", (video_id,)
                    ).fetchone()["state"]
                )
                if current_after in FAILED_STATES:
                    logger.warning(
                        f"[orchestrator] Video {video_id} already in "
                        f"{current_after.value}, skipping redundant fail transition"
                    )
                    return current_after
                # A post-advance validation miss (e.g. SEO already at SEO_DONE)
                # has no legal edge to its FAILED_* state; don't crash the loop on
                # a secondary invalid transition — log and surface the current state.
                if fail_state and fail_state not in TRANSITIONS.get(current_after, []):
                    logger.error(
                        f"[orchestrator] Video {video_id} failed at {from_state.value} "
                        f"({kind}: {e}) but {current_after.value} -> {fail_state.value} "
                        f"is not a legal transition; leaving state unchanged"
                    )
                    return current_after
                if fail_state and row["retry_count"] < self.max_retries:
                    logger.warning(
                        f"[orchestrator] Video {video_id} failed at "
                        f"{from_state.value}: {e}. Marking for retry..."
                    )
                    advance_state(self.conn, video_id, fail_state, error=str(e), prompt_version=prompt_version, error_kind=kind)
                    # Return current state; caller may re-invoke process_video to retry
                else:
                    logger.error(
                        f"[orchestrator] Video {video_id} failed permanently "
                        f"at {from_state.value}: {e}"
                    )
                    if fail_state:
                        advance_state(self.conn, video_id, fail_state, error=str(e), prompt_version=prompt_version, error_kind=kind)
                return PipelineState(
                    self.conn.execute(
                        "SELECT state FROM videos WHERE id=?", (video_id,)
                    ).fetchone()["state"]
                )

        # Return final state after processing all stages
        final = self.conn.execute(
            "SELECT state, topic_slug FROM videos WHERE id=?", (video_id,)
        ).fetchone()
        final_state = PipelineState(final["state"])

        # Fire notification when video reaches approval stage (APPR-06)
        if final_state == PipelineState.PENDING_APPROVAL:
            notify_approval_ready(final["topic_slug"])

        return final_state

    def run_research(self, channel_id: str | None = None) -> dict:
        """Run the research agent to generate a fresh topic queue.

        Returns the topic queue dict with ranked topics.
        """
        ch = channel_id or self.config.default_channel_id
        agent = ResearchAgent(conn=self.conn, config=self.config, channel_id=ch)
        queue = agent.run()
        logger.info(
            f"[orchestrator] Research complete: {len(queue.get('topics', []))} topics queued"
        )
        return queue

    def run(
        self,
        topic_slug: str | None = None,
        channel_id: str | None = None,
    ) -> PipelineState | None:
        """Run the pipeline for one video.

        Call run_research() first to generate topics, then call run() with a
        topic_slug from the queue. If topic_slug is None, picks oldest QUEUED video.

        Returns the final PipelineState, or None if no queued videos found.
        """
        ch = channel_id or self.config.default_channel_id

        if topic_slug:
            video_id = create_video(self.conn, ch, topic_slug)
            logger.info(
                f"[orchestrator] Created video {video_id} for topic "
                f"'{topic_slug}' on channel '{ch}'"
            )
        else:
            row = self.conn.execute(
                "SELECT id FROM videos WHERE channel_id=? AND state=? "
                "ORDER BY created_at LIMIT 1",
                (ch, PipelineState.QUEUED.value),
            ).fetchone()
            if not row:
                logger.info(
                    f"[orchestrator] No queued videos for channel '{ch}'"
                )
                return None
            video_id = row["id"]

        final_state = self.process_video(video_id)
        logger.info(
            f"[orchestrator] Video {video_id} reached state: {final_state.value}"
        )
        return final_state
