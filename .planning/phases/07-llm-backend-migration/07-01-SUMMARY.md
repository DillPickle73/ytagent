---
phase: 07-llm-backend-migration
plan: 01
subsystem: llm-backend
tags: [llm, config, base-agent, openai-sdk, lm-studio]
requirements:
  - CONF-01
  - CONF-03
  - CONF-04
  - LLM-01
  - LLM-04
  - LLM-05
  - LLM-06
dependency_graph:
  requires: []
  provides:
    - BaseAgent OpenAI client targeting LM Studio
    - YTAGENT_MOCK=1 mock trigger
    - AgentsConfig.lm_studio_url / lm_studio_model
  affects:
    - ytagent/agents/script.py (will be migrated in Plan 02)
    - ytagent/agents/seo_thumbnail.py (will be migrated in Plan 02)
tech_stack:
  added:
    - openai>=1.0.0
  patterns:
    - "OpenAI(api_key='lm-studio', base_url=...) for LM Studio compatibility"
    - "response_format JSON Schema (deferred to Plan 02)"
    - "YTAGENT_MOCK=1 explicit mock gate; no silent fallback"
key_files:
  created: []
  modified:
    - ytagent/config/models.py
    - config.yaml
    - requirements.txt
    - .env.example
    - ytagent/agents/base.py
    - tests/conftest.py
    - tests/agents/test_base.py
    - tests/config/test_loader.py
decisions:
  - "BaseAgent reads lm_studio_url/model from optional config param; falls back to http://localhost:1234/v1 and gemma-4 defaults"
  - "Cost log drops cost_usd field entirely; local inference always $0"
  - "Mock mode set at init based on YTAGENT_MOCK env; no runtime re-check"
metrics:
  duration_minutes: 2
  tasks_completed: 2
  files_modified: 8
  completed: "2026-04-12T21:22:42Z"
---

# Phase 7 Plan 1: LLM Backend Migration - BaseAgent & Config Summary

Migrated config model, dependencies, env template, and BaseAgent from Anthropic SDK to OpenAI-compatible SDK targeting LM Studio, unblocking ScriptAgent and SeoThumbnailAgent migration in Plan 02.

## What Changed

### Config (Task 1)

- `AgentsConfig` replaced `script_model`/`default_model` with `lm_studio_url` (default `http://localhost:1234/v1`) and `lm_studio_model` (default `gemma-4`). `max_tokens` unchanged.
- `config.yaml` agents section mirrors the new fields.
- `requirements.txt` adds `openai>=1.0.0` and comments out `anthropic>=0.39.0` per D-01 (kept as optional reference).
- `.env.example` rewritten: drops `ANTHROPIC_API_KEY`, adds `LM_STUDIO_URL`, `YTAGENT_MOCK`, and forward-looking `WAN2GP_ROOT`.
- `tests/config/test_loader.py` asserts new LM Studio defaults and that old Claude model attributes are absent.

### BaseAgent (Task 2)

- Imports swapped from `anthropic` to `openai`. Retryable exception tuple unchanged in structure (`RateLimitError`, `InternalServerError`, `APIConnectionError`, `APITimeoutError`) — names are identical across SDKs so `BACKOFF` loop is a pure drop-in.
- `__init__` now accepts optional `config` param: when not mock, builds `OpenAI(api_key="lm-studio", base_url=config.agents.lm_studio_url)` and sets `self.model = config.agents.lm_studio_model`. Defaults to hardcoded localhost/gemma-4 if config is None.
- Mock gate: `self._mock = os.getenv("YTAGENT_MOCK", "").strip() == "1"`. No silent auto-fallback — if mock is unset and LM Studio is unreachable, `APIConnectionError` surfaces on first call.
- `call()` uses `self._client.chat.completions.create(...)` with system injected as a messages entry. Returns `{"content": response.choices[0].message.content, "usage": {"input_tokens": prompt_tokens, "output_tokens": completion_tokens}}` with defensive `if response.usage else 0`.
- `_log_call` / `_append_cost_log` dropped `cost_usd` field and the hardcoded `_COST_INPUT_PER_TOKEN` / `_COST_OUTPUT_PER_TOKEN` constants. Entries now only contain timestamp, agent, channel_id, input_tokens, output_tokens.
- `model` class attribute removed (was `"claude-sonnet-4-5"`); it's now set per-instance.

### Tests (Task 2)

- `tests/conftest.py` gains an autouse `set_mock_mode` fixture that sets `YTAGENT_MOCK=1` and deletes `ANTHROPIC_API_KEY`. This prevents any test from accidentally connecting to a real LM Studio.
- `tests/agents/test_base.py` restructured:
  - `test_mock_mode_no_api_key` renamed to `test_mock_mode_default`.
  - Added `test_mock_mode_env_var` (LLM-04 coverage).
  - Added `test_client_uses_lm_studio_url` (LLM-01 coverage) — instantiates with `AppConfig()`, asserts client base_url host is localhost and model is `gemma-4`.
  - `test_retry_logic` imports `openai.RateLimitError`, patches `chat.completions.create`, uses an httpx `Request` pointed at `http://localhost:1234/v1`.
  - `test_cost_log` drops the `cost` kwarg, asserts `"cost_usd" not in data[0]`.

## Verification

```
pytest tests/config/test_loader.py -x -v   → 4 passed
pytest tests/agents/test_base.py -x -v     → 9 passed
```

Runtime smoke: `python -c "from ytagent.config.models import AgentsConfig; c = AgentsConfig(); print(c.lm_studio_url, c.lm_studio_model)"` → `http://localhost:1234/v1 gemma-4`.

## Deviations from Plan

None — plan executed exactly as written.

## Known Stubs

None. BaseAgent is fully wired against the real OpenAI SDK. `ScriptAgent` and `SeoThumbnailAgent` still import Anthropic directly (they bypass `BaseAgent.call()` via `_call_with_tools` / `_generate_seo`), and are explicitly scoped to Plan 07-02 — not a stub introduced by this plan.

## Next

Plan 07-02 will migrate `ScriptAgent` and `SeoThumbnailAgent` from Anthropic `tool_use` to OpenAI `response_format={"type":"json_schema",...}`, reusing the existing `SCRIPT_TOOL["input_schema"]` and `SEO_THUMBNAIL_TOOL["input_schema"]` dicts as the JSON Schema payload.

## Commits

- `29decc6` feat(07-01): migrate config to LM Studio fields
- `065d3ab` feat(07-01): rewrite BaseAgent on OpenAI SDK targeting LM Studio

## Self-Check: PASSED

- FOUND: ytagent/config/models.py (modified, lm_studio_url present)
- FOUND: config.yaml (modified)
- FOUND: requirements.txt (openai>=1.0.0 present, anthropic commented)
- FOUND: .env.example (LM_STUDIO_URL, YTAGENT_MOCK present)
- FOUND: ytagent/agents/base.py (openai imports)
- FOUND: tests/conftest.py (YTAGENT_MOCK autouse)
- FOUND: tests/agents/test_base.py (test_mock_mode_env_var, test_client_uses_lm_studio_url)
- FOUND: tests/config/test_loader.py (lm_studio_url assertions)
- FOUND: commit 29decc6
- FOUND: commit 065d3ab
