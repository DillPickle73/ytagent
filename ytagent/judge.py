"""Cloud judge for eval grading (Week 5).

A second OpenAI-compatible client, distinct from the LM Studio generator, so the
grader is a different/stronger model (no self-judging). When the API key is not
set the judge reports available=False and every call returns None — preserving
$0-dev. Unlike the generator, the judge is a clean cloud model, so it uses
response_format json_object (the Phase 7 Gemma grammar ban does NOT apply)."""

import json
import os
from dataclasses import dataclass

from loguru import logger
from openai import OpenAI


@dataclass
class JudgeScores:
    hook: int
    pacing: int
    density: int
    voice: int
    cta: int
    reasoning: str
    model: str


_RUBRIC_SYS = (
    "You are a strict YouTube Shorts quality judge. Score the script 1-5 on each "
    "dimension (5 = excellent): hook (grabs in first 15s), pacing (no dead air / "
    "rushing), density (information per second), voice (documentary channel "
    "consistency), cta (effective close). Respond ONLY as JSON: "
    '{"hook":int,"pacing":int,"density":int,"voice":int,"cta":int,"reasoning":str}.'
)

_HOOK_SYS = (
    "You judge YouTube hooks. Given candidate hooks for one topic, pick the index "
    "(0-based) most likely to retain a viewer past 15 seconds. Respond ONLY as "
    'JSON: {"winner":int,"reasoning":str}.'
)


class JudgeClient:
    def __init__(self, config):
        self.cfg = config.judge
        self.model = self.cfg.model
        self._api_key = os.getenv(self.cfg.api_key_env)
        self.available = bool(self.cfg.enabled and self._api_key)
        self._client = (
            OpenAI(api_key=self._api_key, base_url=self.cfg.base_url)
            if self.available else None
        )
        if not self.available:
            logger.info(
                f"[judge] disabled (no {self.cfg.api_key_env} or enabled=False) — "
                f"eval grading skipped ($0 mode)"
            )

    def _chat_json(self, system: str, user: str) -> dict | None:
        try:
            resp = self._client.chat.completions.create(
                model=self.model,
                max_tokens=self.cfg.max_tokens,
                response_format={"type": "json_object"},
                messages=[{"role": "system", "content": system},
                          {"role": "user", "content": user}],
            )
            return json.loads(resp.choices[0].message.content)
        except Exception as e:
            logger.warning(f"[judge] call failed (non-fatal): {e}")
            return None

    def score_video(self, rubric_input: dict) -> "JudgeScores | None":
        if not self.available:
            return None
        data = self._chat_json(_RUBRIC_SYS, json.dumps(rubric_input))
        if not data:
            return None
        try:
            return JudgeScores(
                hook=int(data["hook"]), pacing=int(data["pacing"]),
                density=int(data["density"]), voice=int(data["voice"]),
                cta=int(data["cta"]), reasoning=str(data.get("reasoning", "")),
                model=self.model,
            )
        except (KeyError, ValueError, TypeError) as e:
            logger.warning(f"[judge] malformed rubric response: {e}")
            return None

    def rank_hooks(self, topic: str, hooks: list[str]) -> "tuple[int, str] | None":
        if not self.available or not hooks:
            return None
        user = json.dumps({"topic": topic, "hooks": hooks})
        data = self._chat_json(_HOOK_SYS, user)
        if not data:
            return None
        try:
            winner = int(data["winner"])
            if not (0 <= winner < len(hooks)):
                return None
            return winner, str(data.get("reasoning", ""))
        except (KeyError, ValueError, TypeError):
            return None
