import os
import re
import json
import time
from pathlib import Path
from datetime import datetime
from loguru import logger
from openai import (
    OpenAI,
    RateLimitError,
    InternalServerError,
    APIConnectionError,
    APITimeoutError,
)

RETRYABLE = (RateLimitError, InternalServerError, APIConnectionError, APITimeoutError)
BACKOFF = [2, 4, 8]


class BaseAgent:
    """Base class for all YTAgent pipeline agents.

    Provides:
    - Mock mode activated via YTAGENT_MOCK=1 env var (returns fixture response)
    - OpenAI-compatible client targeting llama-server at configurable URL
    - Retry with exponential backoff on transient API errors (2s, 4s, 8s)
    - Per-agent loguru file sink (deduped to avoid duplicate log entries)
    - Token-only cost tracking appended to data/{channel_id}/logs/api_costs.json
    """

    name: str = "base"
    fixture_file: str = "base_fixture.json"

    _log_sinks: dict = {}

    def __init__(self, channel_id: str = "default", config=None):
        self.channel_id = channel_id
        self._mock = os.getenv("YTAGENT_MOCK", "").strip() == "1"

        if not self._mock:
            if config is not None:
                llm_url = config.agents.llm_url
                llm_model = config.agents.llm_model
            else:
                llm_url = "http://localhost:8080/v1"
                llm_model = "gemma-4"
            self._client = OpenAI(api_key="llama-server", base_url=llm_url)
            self.model = llm_model
        else:
            self._client = None
            self.model = "mock"

        log_dir = Path(f"data/{channel_id}/logs")
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = str(log_dir / f"{self.name}.log")

        if not hasattr(BaseAgent, "_log_sinks"):
            BaseAgent._log_sinks = {}

        if log_file not in BaseAgent._log_sinks:
            sink_id = logger.add(log_file, rotation="10 MB", retention="30 days")
            BaseAgent._log_sinks[log_file] = sink_id

        if self._mock:
            logger.info(
                f"[MOCK] YTAGENT_MOCK=1 -- {self.name} will use fixture responses"
            )

    def call(
        self,
        messages: list[dict],
        system: str = "",
        max_tokens: int = 1024,
    ) -> dict:
        """Call the LLM via OpenAI SDK (or return fixture in mock mode).

        Returns dict with 'content' (str) and 'usage' (dict with input_tokens,
        output_tokens).
        """
        if self._mock:
            return self._load_fixture()

        for attempt, delay in enumerate(BACKOFF):
            try:
                response = self._client.chat.completions.create(
                    model=self.model,
                    max_tokens=max_tokens,
                    messages=[{"role": "system", "content": system}, *messages],
                )
                content = response.choices[0].message.content
                if not (content and content.strip()):
                    # llama-server parses Gemma's reasoning into a separate
                    # reasoning_content field. Empty content means the token
                    # budget was spent on reasoning before the answer channel
                    # was reached — fail loudly instead of handing "" to the
                    # JSON parser three stages downstream. Not retried: the same
                    # max_tokens would reproduce it.
                    out_tok = response.usage.completion_tokens if response.usage else "?"
                    raise ValueError(
                        f"[{self.name}] LLM returned empty content "
                        f"(out_tokens={out_tok}, max_tokens={max_tokens}); "
                        f"reasoning likely consumed the budget — raise max_tokens."
                    )
                self._log_call(response)
                return {
                    "content": content,
                    "usage": {
                        "input_tokens": response.usage.prompt_tokens if response.usage else 0,
                        "output_tokens": response.usage.completion_tokens if response.usage else 0,
                    },
                }
            except RETRYABLE as e:
                if attempt == len(BACKOFF) - 1:
                    raise
                logger.warning(
                    f"[{self.name}] Retry {attempt + 1} after {delay}s: {e}"
                )
                time.sleep(delay)

    def _load_fixture(self) -> dict:
        """Load and return the fixture JSON for this agent."""
        fixture_path = Path(__file__).parent / "fixtures" / self.fixture_file
        if not fixture_path.exists():
            raise FileNotFoundError(
                f"Fixture file not found for agent '{self.name}': {fixture_path}. "
                f"Create ytagent/agents/fixtures/{self.fixture_file} with a "
                f"JSON object containing 'content' and 'usage' keys."
            )
        return json.loads(fixture_path.read_text())

    def _log_call(self, response) -> None:
        """Log a completed API call with token counts."""
        in_tok = response.usage.prompt_tokens if response.usage else 0
        out_tok = response.usage.completion_tokens if response.usage else 0
        logger.info(
            f"[{self.name}] call complete | in={in_tok} out={out_tok} cost=$0.00"
        )
        self._append_cost_log(in_tok, out_tok)

    def _append_cost_log(self, input_tokens: int, output_tokens: int) -> None:
        """Append a token-count entry to data/{channel_id}/logs/api_costs.json."""
        costs_path = Path(f"data/{self.channel_id}/logs/api_costs.json")
        costs_path.parent.mkdir(parents=True, exist_ok=True)

        if costs_path.exists():
            existing = json.loads(costs_path.read_text())
        else:
            existing = []

        existing.append(
            {
                "ts": datetime.utcnow().isoformat(),
                "agent": self.name,
                "channel_id": self.channel_id,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
            }
        )

        with open(costs_path, "w") as f:
            json.dump(existing, f, indent=2)

    @staticmethod
    def _extract_json(text: str) -> str:
        """Strip Gemma 4 reasoning channel and brace-match outermost JSON object.

        Gemma 4 emits `<|channel>thought\n...<channel|>ANSWER`. We take everything
        after the closing channel tag, strip fenced code blocks, then brace-match
        the outermost `{...}` while respecting string escapes.
        """
        m = re.search(r"<channel\|>(.*)", text, re.DOTALL)
        if m:
            text = m.group(1)
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.MULTILINE)
        start = text.find("{")
        if start < 0:
            return text
        depth, in_str, esc = 0, False, False
        for i in range(start, len(text)):
            c = text[i]
            if esc:
                esc = False
                continue
            if c == "\\":
                esc = True
                continue
            if c == '"':
                in_str = not in_str
                continue
            if in_str:
                continue
            if c == "{":
                depth += 1
            elif c == "}":
                depth -= 1
                if depth == 0:
                    return text[start:i + 1]
        return text[start:]
