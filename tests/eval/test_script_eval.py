"""Script-stage prompt-regression eval (Week 5). Run: pytest -m eval.

Generates real scripts via the local LLM and asserts structural quality + (when a
cloud judge key is set) LLM-graded hook quality. The eval SET is the durable asset;
prompts will change under it."""
import json
import re
from pathlib import Path

import pytest

from ytagent.config.models import AppConfig
from ytagent.db.schema import init_db
from ytagent.stages.script import ScriptAgent, CONTRAST_WORDS, DEFINITION_PATTERNS, THE_DEFINITION_PATTERN
from ytagent.validation import validate_script
from ytagent.judge import JudgeClient

pytestmark = pytest.mark.eval

TOPICS = [
    "The Hidden Water Cost of Training GPT-5",
    "How a 23-Year-Old Faked a $200M Startup",
    "The Subway Token That Outsmarted Wall Street",
    "Why Every Casino Floor Has No Clocks",
    "The Engineer Who Deleted His Own Company",
    "How One Font Choice Cost a Bank $1B",
    "The Black Market for Used Sneakers",
    "Why Airlines Overbook Every Single Flight",
    "The Psychologist Who Hacked Slot Machines",
    "How a Typo Crashed a $400M Rocket",
]


def _gen(topic: str) -> dict:
    conn = init_db(":memory:")
    cfg = AppConfig()
    ch = "eval-channel"
    queue = {"channel_id": ch, "generated_at": "now", "partial": False,
             "topics": [{"rank": 1, "title": topic, "score": 0.8,
                         "score_breakdown": {}, "keywords": topic.lower().split(),
                         "source": "eval"}]}
    qpath = Path(f"data/{ch}/topic_queue.json")
    qpath.parent.mkdir(parents=True, exist_ok=True)
    qpath.write_text(json.dumps(queue))
    agent = ScriptAgent(conn=conn, config=cfg, channel_id=ch)
    return agent.generate()


@pytest.mark.parametrize("topic", TOPICS)
def test_script_is_structurally_valid(topic):
    """Every generated script passes the Pydantic + content contract."""
    script = _gen(topic)
    assert validate_script(script).ok
    words = sum(len(l["narration"].split()) for l in script["lines"])
    assert words <= AppConfig().video.max_narration_words
    hook = script["lines"][0]["narration"]
    assert not (DEFINITION_PATTERNS.match(hook) or THE_DEFINITION_PATTERN.match(hook))
    narration = " ".join(l["narration"] for l in script["lines"]).lower()
    assert set(narration.split()) & CONTRAST_WORDS, "no tension words"


def test_hook_quality_judged():
    """LLM-graded hook quality on one topic. Skips $0 (no judge key)."""
    judge = JudgeClient(AppConfig())
    if not judge.available:
        pytest.skip("no judge key; structural cases still cover regressions")
    script = _gen(TOPICS[0])
    hook = script["lines"][0]["narration"]
    winner = judge.rank_hooks(TOPICS[0], [hook, "Here is a video about " + TOPICS[0]])
    assert winner is not None
    assert winner[0] == 0, f"real hook lost to a flat baseline: {winner[1]}"
