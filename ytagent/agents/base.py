import os
import json
import time
from pathlib import Path
from datetime import datetime
from loguru import logger
from anthropic import (
    Anthropic,
    RateLimitError,
    InternalServerError,
    APIConnectionError,
    APITimeoutError,
)

RETRYABLE = (RateLimitError, InternalServerError, APIConnectionError, APITimeoutError)
BACKOFF = [2, 4, 8]  # seconds per D-11

# NOTE: Cost rates below are approximate for claude-sonnet-4-5 as of 2025.
# Verify actual rates at https://www.anthropic.com/pricing at billing time.
_COST_INPUT_PER_TOKEN = 3.0 / 1_000_000
_COST_OUTPUT_PER_TOKEN = 15.0 / 1_000_000


class BaseAgent:
    """Base class for all YTAgent pipeline agents.

    Provides:
    - Auto-mock mode when ANTHROPIC_API_KEY is not set (returns fixture response)
    - Retry with exponential backoff on transient API errors (2s, 4s, 8s)
    - Per-agent loguru file sink (deduped to avoid duplicate log entries)
    - Cost tracking appended to data/{channel_id}/logs/api_costs.json
    """

    name: str = "base"
    model: str = "claude-sonnet-4-5"
    fixture_file: str = "base_fixture.json"

    # Class-level registry of already-registered loguru sinks to prevent duplicates.
    # Maps log file path (str) -> loguru sink id (int).
    _log_sinks: dict = {}

    def __init__(self, channel_id: str = "default"):
        self.channel_id = channel_id

        api_key = os.getenv("ANTHROPIC_API_KEY")
        self._mock = not bool(api_key)
        self._client = Anthropic(api_key=api_key) if not self._mock else None

        # Configure per-agent loguru file sink (Pitfall 2: avoid duplicate sinks)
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
                f"[MOCK] No API key - {self.name} will use fixture responses"
            )

    def call(
        self,
        messages: list[dict],
        system: str = "",
        max_tokens: int = 1024,
    ) -> dict:
        """Call Claude API (or return fixture in mock mode).

        Returns dict with 'content' (str) and 'usage' (dict with input_tokens,
        output_tokens).
        """
        if self._mock:
            return self._load_fixture()

        for attempt, delay in enumerate(BACKOFF):
            try:
                response = self._client.messages.create(
                    model=self.model,
                    max_tokens=max_tokens,
                    system=system,
                    messages=messages,
                )
                self._log_call(response)
                return {
                    "content": response.content[0].text,
                    "usage": {
                        "input_tokens": response.usage.input_tokens,
                        "output_tokens": response.usage.output_tokens,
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
        """Log a completed API call with token counts and cost estimate."""
        input_cost = response.usage.input_tokens * _COST_INPUT_PER_TOKEN
        output_cost = response.usage.output_tokens * _COST_OUTPUT_PER_TOKEN
        total_cost = input_cost + output_cost

        logger.info(
            f"[{self.name}] call complete | "
            f"in={response.usage.input_tokens} "
            f"out={response.usage.output_tokens} "
            f"cost=${total_cost:.4f}"
        )
        self._append_cost_log(
            response.usage.input_tokens,
            response.usage.output_tokens,
            total_cost,
        )

    def _append_cost_log(
        self, input_tokens: int, output_tokens: int, cost: float
    ) -> None:
        """Append a cost entry to data/{channel_id}/logs/api_costs.json."""
        costs_path = Path(f"data/{self.channel_id}/logs/api_costs.json")
        costs_path.parent.mkdir(parents=True, exist_ok=True)  # Pitfall 4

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
                "cost_usd": cost,
            }
        )

        with open(costs_path, "w") as f:
            json.dump(existing, f, indent=2)
