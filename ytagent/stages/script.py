"""ScriptAgent: generates structurally diverse YouTube Shorts scripts via LM Studio.

Uses the OpenAI SDK's chat.completions.create with response_format json_schema to
force structured JSON output, then validates the script against deterministic
self-rejection rules. Logs structure choices to structure_log for diversity
enforcement across videos.
"""

import json
import re
import sqlite3
import time
from pathlib import Path

from loguru import logger

from ytagent.stages.base import BaseAgent, RETRYABLE, BACKOFF
from ytagent.config.models import AppConfig
from ytagent.db.helpers import get_rating_averages, get_rejection_feedback
from ytagent.db.state_machine import PipelineState, advance_state

# ---------------------------------------------------------------------------
# Module-level constants (exported for testing)
# ---------------------------------------------------------------------------

SCRIPT_TOOL: dict = {
    "name": "generate_script",
    "description": (
        "Generate a structured YouTube Shorts script as a JSON object. "
        "The script must have a pattern-interrupt hook, 3-act narrative arc, "
        "and a closing CTA with per-line B-roll direction notes."
    ),
    "input_schema": {
        "type": "object",
        "required": [
            "topic_slug",
            "topic_title",
            "trend_score",
            "source",
            "hook_style",
            "narrative_arc",
            "word_count",
            "cta_text",
            "lines",
        ],
        "properties": {
            "topic_slug": {
                "type": "string",
                "description": "Kebab-case slug derived from the topic title (e.g. 'hidden-cost-of-ai-training')",
            },
            "topic_title": {
                "type": "string",
                "description": "Original topic title from the research queue",
            },
            "trend_score": {
                "type": "number",
                "description": "Trend score from research queue (0.0 to 1.0)",
            },
            "source": {
                "type": "string",
                "description": "Data source for the topic (e.g. 'pytrends', 'ytdlp_search', 'competitor')",
            },
            "hook_style": {
                "type": "string",
                "enum": ["shocking_stat", "question", "bold_claim", "mini_story", "controversy"],
                "description": "The pattern-interrupt hook style used in the first line",
            },
            "narrative_arc": {
                "type": "string",
                "enum": ["mystery_reveal", "underdog_rise", "downfall", "cause_and_effect"],
                "description": "The narrative arc structure used throughout the script",
            },
            "word_count": {
                "type": "integer",
                "description": "Total narration word count across all lines (must be <= 145)",
            },
            "cta_text": {
                "type": "string",
                "description": "The call-to-action text used in the final line",
            },
            "lines": {
                "type": "array",
                "description": "Array of script lines, each with narration, b_roll direction, and section",
                "items": {
                    "type": "object",
                    "required": ["narration", "b_roll", "section"],
                    "properties": {
                        "narration": {
                            "type": "string",
                            "description": "The spoken narration text for this line",
                        },
                        "b_roll": {
                            "type": "string",
                            "description": "Free-text description of the visual/B-roll for this line",
                        },
                        "section": {
                            "type": "string",
                            "enum": ["hook", "setup", "conflict", "resolution", "cta"],
                            "description": "The narrative section this line belongs to",
                        },
                    },
                },
            },
        },
    },
}

HOOK_STYLES = frozenset({"shocking_stat", "question", "bold_claim", "mini_story", "controversy"})

NARRATIVE_ARCS = frozenset({"mystery_reveal", "underdog_rise", "downfall", "cause_and_effect"})

# Pattern: "X is/are/refers to/means/defined as..." — definition hook detector (D-14)
DEFINITION_PATTERNS = re.compile(
    r'^\s*\w[\w\s]* (is|are|refers? to|means?|defined as)\b',
    re.IGNORECASE,
)

# Pattern: "The definition/meaning of..." — definition hook detector (D-14)
THE_DEFINITION_PATTERN = re.compile(
    r'^\s*the (definition|meaning) of\b',
    re.IGNORECASE,
)

# Contrast and tension words — must appear in narration to pass no_tension check (D-12)
CONTRAST_WORDS = frozenset({
    "but", "however", "yet", "although", "despite", "except", "while",
    "whereas", "until", "unless", "against", "versus", "vs", "shocking",
    "secret", "hidden", "truth", "expose", "caught", "banned", "failed",
    "collapsed", "crisis", "danger", "warning", "never", "only", "worst",
    "biggest", "nobody", "everyone", "suddenly", "overnight",
})


# ---------------------------------------------------------------------------
# ScriptAgent class
# ---------------------------------------------------------------------------


class ScriptAgent(BaseAgent):
    """Generates structurally diverse YouTube Shorts scripts via LM Studio.

    Enforces structural diversity by avoiding the last 5 hook+narrative combos,
    rejects scripts that fail quality rules (definitions, reuse, no tension,
    word count), and logs structure choices to DB.
    """

    name = "script"
    fixture_file = "script_fixture.json"
    prompt_version = "v1"

    def __init__(
        self,
        conn: sqlite3.Connection,
        config: AppConfig,
        channel_id: str = "default",
    ):
        super().__init__(channel_id=channel_id, config=config)
        self.conn = conn
        self.config = config
        from ytagent.judge import JudgeClient
        self.judge = JudgeClient(config)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def generate(self, video_id: int | None = None) -> dict:
        """Generate a script for the top topic in the research queue.

        Loops up to 3 attempts (D-13). Each rejection passes the reason to the
        next attempt so Claude can correct the issue. After 3 failures, advances
        video state to FAILED_SCRIPT if video_id is provided.

        Returns the validated script dict.
        """
        top_topic = self._read_top_topic()
        topic_slug = re.sub(r'[^a-z0-9]+', '-', top_topic["title"].lower()).strip('-')

        recent_combos = self._get_recent_combos(limit=5)
        excluded: set = {(c["hook_style"], c["narrative"]) for c in recent_combos}

        # Inject historical ratings context (D-10)
        rating_context = ""
        avgs = get_rating_averages(self.conn, self.channel_id)
        if avgs:
            lowest_dim = min(
                [("hook strength", avgs["avg_hook"]),
                 ("retention potential", avgs["avg_retention"]),
                 ("uniqueness", avgs["avg_uniqueness"])],
                key=lambda x: x[1],
            )
            rating_context = (
                f"\n\n## Historical Quality Ratings (last {avgs['sample_size']} videos)\n"
                f"- Hook Strength avg: {avgs['avg_hook']:.1f}/10\n"
                f"- Retention Potential avg: {avgs['avg_retention']:.1f}/10\n"
                f"- Uniqueness avg: {avgs['avg_uniqueness']:.1f}/10\n"
                f"Focus on improving {lowest_dim[0]} (currently lowest at {lowest_dim[1]:.1f}).\n"
            )

        # Inject rejection feedback for re-queued videos (D-07)
        rejection_context = ""
        if video_id is not None:
            feedback = get_rejection_feedback(self.conn, video_id)
            if feedback:
                issues_str = ", ".join(feedback["issues"]) if feedback.get("issues") else "none specified"
                freetext_str = feedback.get("freetext") or "none"
                rejection_context = (
                    f"\n\n## Previous Attempt Feedback\n"
                    f"This video was previously rejected.\n"
                    f"Issues flagged: {issues_str}\n"
                    f"Reviewer notes: {freetext_str}\n"
                    f"Address these concerns in this new attempt.\n"
                )

        # Mock mode: skip API call, load fixture, save, and return
        if self._mock:
            logger.info("[script] Mock mode -- returning fixture script (no API key)")
            fixture_script = self._load_script_fixture()
            self._save(fixture_script, video_id)
            return fixture_script

        last_rejection_reason: str | None = None
        for attempt in range(3):
            try:
                script = self._call_with_tools(
                    top_topic=top_topic,
                    excluded=excluded,
                    rejection_reason=last_rejection_reason,
                    rating_context=rating_context,
                    rejection_context=rejection_context,
                )
            except ValueError as e:
                # Malformed JSON or schema-invalid structure — treat as a
                # rejection and re-prompt with the reason, same as a content
                # rejection. Network errors (RETRYABLE) are not ValueError and
                # still propagate to a hard FAILED_SCRIPT.
                last_rejection_reason = str(e)
                logger.warning(
                    f"[script] Attempt {attempt + 1} rejected -- {e}"
                )
                continue
            valid, reason = self._validate(script, excluded)
            if valid:
                self._pairwise_hook_select(script, video_id)
                self._save(script, video_id)
                return script
            else:
                hook_preview = ""
                if script.get("lines"):
                    hook_preview = script["lines"][0]["narration"][:60]
                # Pass the actual rejected hook back to the LLM, not just the
                # rule name -- without the example, Gemma keeps producing the
                # same pattern across all 3 attempts.
                if reason == "definition_hook" and hook_preview:
                    last_rejection_reason = (
                        f"definition_hook -- the previous hook was {hook_preview!r}. "
                        f"It started with a 'subject is/are ...' pattern that reads "
                        f"like a dictionary. Write a hook that starts with a "
                        f"statistic, question, in-medias-res mini-story, or "
                        f"controversial assertion -- NOT 'Everyone is...', "
                        f"'Everyone thinks X is...', '<noun> is...'."
                    )
                else:
                    last_rejection_reason = reason
                logger.warning(
                    f"[script] Attempt {attempt + 1} rejected -- "
                    f"rule={reason} hook={hook_preview!r}"
                )

        # All 3 attempts failed
        if video_id is not None:
            advance_state(
                self.conn,
                video_id,
                PipelineState.FAILED_SCRIPT,
                error=f"Script rejected 3 times: {last_rejection_reason}",
            )
        raise RuntimeError(
            f"ScriptAgent: 3 generation attempts failed. Last: {last_rejection_reason}"
        )

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _read_top_topic(self) -> dict:
        """Read the top topic from the research queue JSON.

        Raises RuntimeError if the file is missing or the queue is empty.
        """
        queue_path = Path(f"data/{self.channel_id}/topic_queue.json")
        try:
            queue = json.loads(queue_path.read_text())
        except FileNotFoundError:
            raise RuntimeError("No topics in queue. Run research first.")

        topics = queue.get("topics", [])
        if not topics:
            raise RuntimeError("No topics in queue. Run research first.")
        return topics[0]

    def _get_recent_combos(self, limit: int = 5) -> list[dict]:
        """Fetch the last N hook_style/narrative combos from structure_log."""
        rows = self.conn.execute(
            "SELECT hook_style, narrative FROM structure_log "
            "WHERE channel_id = ? ORDER BY ts DESC LIMIT ?",
            (self.channel_id, limit),
        ).fetchall()
        return [{"hook_style": row["hook_style"], "narrative": row["narrative"]} for row in rows]

    def _call_with_tools(
        self,
        top_topic: dict,
        excluded: set,
        rejection_reason: str | None = None,
        rating_context: str = "",
        rejection_context: str = "",
    ) -> dict:
        """Call LM Studio with response_format json_schema to get a structured script JSON.

        Uses FIRE-informed system prompt (D-02). Retries on transient errors
        using the same BACKOFF pattern as BaseAgent.call.

        Recomputes word_count from actual narration words after extraction
        (per RESEARCH.md Pitfall 3 — model-provided counts may be wrong).
        """
        system_prompt = (
            "You are a YouTube Shorts script writer for a documentary channel covering "
            "money psychology, AI disruption, controversial business histories, and financial crime. "
            "Think Coffeezilla meets Cold Fusion.\n\n"
            "## FIRE Model Philosophy\n"
            "Your scripts must be designed to catch FIRE — spreading from core documentary "
            "enthusiasts to adjacent audiences (tech workers, finance people, curious generalists). "
            "Every hook should be relatable beyond the niche. Narratives must have universal "
            "emotional resonance: curiosity, outrage, or wonder. Not just niche factual interest.\n\n"
            "## Script Structure\n"
            "- 3-act arc: hook → setup/conflict → resolution → CTA\n"
            "- Pattern-interrupt hook: the first line must immediately grab attention\n"
            "- Each line gets B-roll direction (free text describing the visual)\n"
            f"- Maximum {self.config.video.max_narration_words} total narration words\n\n"
            "## Hook Styles (choose one)\n"
            "- shocking_stat: Lead with a surprising statistic\n"
            "- question: Open with a provocative question\n"
            "- bold_claim: Make a counterintuitive assertion\n"
            "- mini_story: Start in the middle of a compelling moment\n"
            "- controversy: Reveal something people don't want to be true\n\n"
            "## Narrative Arcs (choose one)\n"
            "- mystery_reveal: Build tension then reveal the surprising truth\n"
            "- underdog_rise: Small player beats the establishment\n"
            "- downfall: The bigger they are, the harder they fall\n"
            "- cause_and_effect: Show the chain of events that led to an outcome\n\n"
            "## Quality Requirements\n"
            "- NEVER start with a definition (e.g., 'X is a...', 'X refers to...')\n"
            "- Include contrast or tension words (but, however, secret, shocking, crisis, etc.)\n"
            "- The hook line must create immediate emotional pull\n"
            "- CTA must invite the viewer to follow or engage\n\n"
            "## Output Format\n"
            "Output ONLY a JSON object matching this schema exactly:\n"
            f"{json.dumps(SCRIPT_TOOL['input_schema'], indent=2)}\n"
            "No prose, no markdown, no code fences.\n"
        ) + rating_context + rejection_context

        excluded_str = self._format_excluded(excluded)
        user_message = (
            f"Generate a YouTube Shorts script for this topic:\n\n"
            f"Title: {top_topic['title']}\n"
            f"Trend Score: {top_topic.get('score', 'N/A')}\n"
            f"Source: {top_topic.get('source', 'unknown')}\n"
            f"Score Breakdown: {json.dumps(top_topic.get('score_breakdown', {}))}\n\n"
            f"Excluded hook+narrative combos (already used recently): {excluded_str}\n"
        )

        if rejection_reason is not None:
            user_message += (
                f"\nPrevious attempt was rejected because: {rejection_reason}. "
                "Generate a different script that avoids this issue."
            )

        result = None
        for attempt, delay in enumerate(BACKOFF):
            try:
                response = self._client.chat.completions.create(
                    model=self.model,
                    max_tokens=self.config.agents.max_tokens,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message},
                    ],
                )
                self._log_call(response)
                result = json.loads(
                    self._extract_json(response.choices[0].message.content)
                )
                break

            except RETRYABLE as e:
                if attempt == len(BACKOFF) - 1:
                    raise
                logger.warning(
                    f"[script] Retry {attempt + 1} after {delay}s: {e}"
                )
                time.sleep(delay)

        # Recompute word_count from actual narration (Pitfall 3: model counts may be wrong)
        computed_word_count = sum(
            len(line["narration"].split()) for line in result.get("lines", [])
        )
        result["word_count"] = computed_word_count

        # Structural validation (Weeks 3-4 item 7, adapted): reject wrong-shape
        # output here so generate()'s loop re-prompts. This replaces the rejected
        # response_format approach — Gemma 4 + LM Studio grammar-engine breaks on
        # it (see memory project_phase7_closed). json.loads above already raises
        # ValueError on non-JSON, so both failure modes flow through one path.
        from ytagent.validation import validate_script as _vs

        _vr = _vs(result)
        if not _vr.ok:
            raise ValueError(f"schema_invalid: {_vr.detail}")

        return result

    def _validate(self, script: dict, excluded: set) -> tuple[bool, str | None]:
        """Validate a script against all self-rejection rules.

        Rules checked in order:
        1. no_lines — script has no lines array
        2. definition_hook — first line is a definition (D-14)
        3. combo_reused — hook+narrative combo was recently used (D-11)
        4. no_tension — no contrast/tension words in narration (D-12)
        5. word_count_exceeded — total narration exceeds max_narration_words (SCRP-01)

        Returns (True, None) if valid, or (False, reason_str) if rejected.
        """
        lines = script.get("lines", [])

        # Rule 1: no_lines
        if not lines:
            return (False, "no_lines")

        # Rule 2: definition_hook (D-14)
        hook_narration = lines[0]["narration"]
        if DEFINITION_PATTERNS.match(hook_narration) or THE_DEFINITION_PATTERN.match(hook_narration):
            return (False, "definition_hook")

        # Rule 3: combo_reused (D-11)
        combo = (script.get("hook_style"), script.get("narrative_arc"))
        if combo in excluded:
            return (False, "combo_reused")

        # Rule 4: no_tension (D-12)
        all_narration = " ".join(line["narration"] for line in lines).lower()
        narration_words = set(all_narration.split())
        if not (narration_words & CONTRAST_WORDS):
            return (False, "no_tension")

        # Rule 5: word_count_exceeded (SCRP-01)
        total_words = sum(len(line["narration"].split()) for line in lines)
        if total_words > self.config.video.max_narration_words:
            return (False, f"word_count_exceeded:{total_words}")

        return (True, None)

    def _pairwise_hook_select(self, script: dict, video_id: int | None) -> None:
        """If a judge is available, generate 2 alternate hooks, let the judge rank
        all 3, swap in the winner, and log the eval. No-op when judge is absent."""
        if not self.judge.available or not script.get("lines"):
            return
        topic = script.get("topic_title", "")
        original = script["lines"][0]["narration"]
        alts = self._generate_alt_hooks(topic, original, n=2)
        candidates = [original, *alts]
        if len(candidates) < 2:
            return
        ranked = self.judge.rank_hooks(topic, candidates)
        if ranked is None:
            return
        winner_idx, reasoning = ranked
        if winner_idx != 0:
            script["lines"][0]["narration"] = candidates[winner_idx]
            logger.info(f"[script] pairwise hook winner=#{winner_idx} ({reasoning[:60]})")
        from ytagent.db.helpers import record_hook_eval
        record_hook_eval(self.conn, video_id, self.channel_id, candidates,
                         winner_idx, reasoning, self.judge.model)

    def _generate_alt_hooks(self, topic: str, original: str, n: int = 2) -> list[str]:
        """Ask the generator for n alternate one-line hooks. Returns [] on failure."""
        sys_p = (
            "You write YouTube Shorts hooks. Output ONLY a JSON array of "
            f"{n} distinct one-sentence hooks (strings), no prose."
        )
        user = f"Topic: {topic}\nExisting hook (write DIFFERENT ones): {original}"
        try:
            resp = self._client.chat.completions.create(
                model=self.model, max_tokens=256,
                messages=[{"role": "system", "content": sys_p},
                          {"role": "user", "content": user}],
            )
            import json as _json
            raw = self._extract_json(resp.choices[0].message.content)
            # _extract_json brace-matches objects; for an array, fall back to direct parse
            arr = _json.loads(raw) if raw.strip().startswith("[") else _json.loads(
                resp.choices[0].message.content[resp.choices[0].message.content.find("["):])
            return [str(h) for h in arr][:n]
        except Exception as e:
            logger.warning(f"[script] alt-hook generation failed (non-fatal): {e}")
            return []

    def _save(self, script: dict, video_id: int | None) -> Path:
        """Write script JSON to data/{channel_id}/scripts/{topic_slug}.json.

        When video_id is provided, the filename uses videos.topic_slug (the DB
        input the rest of the pipeline keys on) — not script['topic_slug'],
        which the LLM derives from the headline and won't match what
        seo_thumbnail.py reads back.

        Also logs structure to structure_log table via _log_structure.
        """
        slug = script["topic_slug"]
        if video_id is not None:
            row = self.conn.execute(
                "SELECT topic_slug FROM videos WHERE id=?", (video_id,)
            ).fetchone()
            if row is not None and row["topic_slug"]:
                slug = row["topic_slug"]
                script["topic_slug"] = slug
        out_path = Path(f"data/{self.channel_id}/scripts/{slug}.json")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, "w") as f:
            json.dump(script, f, indent=2)
        logger.info(
            f"[script] Saved script to data/{self.channel_id}/scripts/{slug}.json"
        )
        self._log_structure(script, video_id)
        return out_path

    def _log_structure(self, script: dict, video_id: int | None) -> None:
        """Insert hook_style and narrative_arc into structure_log table."""
        self.conn.execute(
            "INSERT INTO structure_log (channel_id, video_id, hook_style, narrative) "
            "VALUES (?, ?, ?, ?)",
            (self.channel_id, video_id, script["hook_style"], script["narrative_arc"]),
        )
        self.conn.commit()
        logger.info(
            f"[script] Logged structure: hook={script['hook_style']} "
            f"arc={script['narrative_arc']} video_id={video_id}"
        )

    def _load_script_fixture(self) -> dict:
        """Load the script fixture JSON for mock mode.

        Returns the script dict directly (not wrapped in content/usage envelope).
        """
        fixture_path = Path(__file__).parent / "fixtures" / self.fixture_file
        return json.loads(fixture_path.read_text())

    def _format_excluded(self, excluded: set) -> str:
        """Format the excluded combos set as a readable string."""
        if not excluded:
            return "None"
        return ", ".join(f"{h}+{n}" for h, n in sorted(excluded))
