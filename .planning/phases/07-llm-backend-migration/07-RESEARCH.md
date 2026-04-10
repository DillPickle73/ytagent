# Phase 7: LLM Backend Migration - Research

**Researched:** 2026-04-10
**Domain:** OpenAI Python SDK, LM Studio OpenAI-compatible API, Pydantic structured output
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions
- **D-01:** Clean replace — all active agent code switches from Anthropic SDK to OpenAI SDK. No dual-backend, no runtime switch. Anthropic SDK remains in `requirements.txt` as an unused optional dependency but nothing imports it.
- **D-04:** Add `lm_studio_url` and `lm_studio_model` fields to config model (`AgentsConfig` or new section). Drop Claude model name fields (`script_model`, `default_model`). LM Studio URL and model name must be configurable in `config.yaml` without code changes (CONF-01).
- **D-05:** Simplify to token-only logging. Drop `cost_usd` field and hardcoded Anthropic pricing rates from `_append_cost_log`. Keep token count logging (`input_tokens`, `output_tokens`). Local inference is always $0.

### Claude's Discretion
- **D-02:** Mock mode implementation details — exact error messages, whether to probe LM Studio health at agent init or first call. Preferred direction: `YTAGENT_MOCK=1` env var is the sole trigger (strict mode). If not set and LM Studio is unreachable, fail loud. No silent auto-fallback.
- **D-03:** Structured output approach — Pydantic model location (inline in agent files vs separate `schemas.py`), naming conventions. Preferred direction: Pydantic models generate JSON Schema via `model.model_json_schema()` for `response_format`.
- Retry exception mapping: which OpenAI SDK exceptions map to existing retry logic.

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| LLM-01 | BaseAgent uses OpenAI-compatible SDK targeting LM Studio at configurable URL | OpenAI SDK `base_url` param; `VERIFIED` works with LM Studio |
| LLM-02 | ScriptAgent produces structured JSON via response_format JSON Schema (replacing tool_use) | `response_format={"type":"json_schema",...}` + json.loads on content |
| LLM-03 | SeoThumbnailAgent produces structured JSON via response_format JSON Schema (replacing tool_use) | Same pattern as LLM-02 |
| LLM-04 | Mock mode activates via YTAGENT_MOCK=1 env var (works without any running server) | Env var check in `__init__`; existing fixture infrastructure reused |
| LLM-05 | Retry with exponential backoff on transient OpenAI SDK errors | Same exception class names exist in openai SDK; BACKOFF list unchanged |
| LLM-06 | Cost tracking logs $0.00 for local inference with token counts | Drop cost_usd; log prompt_tokens + completion_tokens from usage |
| CONF-01 | Config model includes LM Studio settings (url, model name) | New `LmStudioConfig` or fields on `AgentsConfig`; loaded from config.yaml |
| CONF-03 | requirements.txt adds openai>=1.0.0, removes anthropic as hard dependency | `openai 2.21.0` already installed; pin >=1.0.0, move anthropic to comment |
| CONF-04 | .env template updated with LM_STUDIO_URL, WAN2GP_ROOT, YTAGENT_MOCK | Simple .env.example addition |
</phase_requirements>

---

## Summary

Phase 7 replaces the Anthropic SDK with the OpenAI-compatible SDK across BaseAgent, ScriptAgent, and SeoThumbnailAgent. LM Studio exposes an OpenAI-compatible REST endpoint at `http://localhost:1234/v1` by default, and the OpenAI Python SDK targets it via `base_url`. The migration touches five concrete artifacts: `base.py`, `script.py`, `seo_thumbnail.py`, `config/models.py`, `config.yaml`, `requirements.txt`, and `.env.example`. Existing tests need updates to mock the OpenAI SDK instead of the Anthropic SDK.

The OpenAI SDK (2.21.0 installed, 2.31.0 current) is already present in the environment. The exception classes map 1:1 in name to what Anthropic uses (`RateLimitError`, `InternalServerError`, `APIConnectionError`, `APITimeoutError`), so the RETRYABLE tuple and BACKOFF loop need only a re-import. The `chat.completions.create` response shape differs from Anthropic: content is at `response.choices[0].message.content` (a string), and token counts are at `response.usage.prompt_tokens` / `response.usage.completion_tokens` (not `input_tokens` / `output_tokens`).

Structured output replaces `tool_use` with `response_format={"type": "json_schema", ...}`. The schema is the existing `input_schema` dict from each `*_TOOL` constant, wrapped in the required envelope. The response is always a JSON string that must be `json.loads`'d — unlike `tool_use` where `.input` was already a dict. Pydantic models can optionally validate the parsed result, consistent with D-03.

**Primary recommendation:** Migrate in file order — base.py first (unblocks all agent tests), then script.py, seo_thumbnail.py, then config and env files. Update tests last.

---

## Standard Stack

### Core

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| openai | >=1.0.0 (2.21.0 installed) | OpenAI-compatible client | LM Studio's documented recommended client; same exception names as Anthropic; `base_url` param for custom endpoints |

[VERIFIED: `pip show openai` returned 2.21.0; `openai 2.31.0` is latest on PyPI]

### Already Present (No Change)

| Library | Version | Purpose |
|---------|---------|---------|
| pydantic | >=2.0 | Schema generation via `model_json_schema()` and response validation |
| python-dotenv | >=1.0 | Loading `YTAGENT_MOCK` and `LM_STUDIO_URL` from .env |
| loguru | >=0.7 | Logging (unchanged) |

### Removed as Hard Dependency

| Library | Action |
|---------|--------|
| anthropic | Move from active import to commented-out optional in requirements.txt. Keep installed — tests that still reference it (e.g. `test_base.py::test_retry_logic`) will need updating |

**requirements.txt change:**
```
# OpenAI-compatible client (LM Studio, OpenAI, etc.)
openai>=1.0.0

# Anthropic SDK — optional, kept for reference, not imported by pipeline
# anthropic>=0.39.0
```

---

## Architecture Patterns

### OpenAI SDK Client Initialization

LM Studio uses the OpenAI SDK with a custom `base_url`. `api_key` must be set to a non-empty string (LM Studio ignores it but the SDK validates presence).

```python
# Source: VERIFIED by running OpenAI SDK 2.21.0 locally
from openai import OpenAI

client = OpenAI(
    api_key="lm-studio",          # required by SDK; LM Studio ignores value
    base_url="http://localhost:1234/v1",  # configurable via config.yaml
)
```

### Mock Mode Trigger (D-02)

Replace the old `ANTHROPIC_API_KEY` check with explicit `YTAGENT_MOCK` env var:

```python
# Old (Anthropic pattern):
api_key = os.getenv("ANTHROPIC_API_KEY")
self._mock = not bool(api_key)

# New (D-02: explicit env var, fail loud):
self._mock = os.getenv("YTAGENT_MOCK", "").strip() == "1"
if not self._mock:
    lm_url = config.agents.lm_studio_url  # from AppConfig
    self._client = OpenAI(api_key="lm-studio", base_url=lm_url)
else:
    self._client = None
```

No health probe at init — fail on first call if LM Studio is unreachable. The `APIConnectionError` will surface clearly.

### Chat Completions API

```python
# Source: VERIFIED by inspecting openai 2.21.0 SDK types
response = self._client.chat.completions.create(
    model=self.config.agents.lm_studio_model,
    max_tokens=max_tokens,
    messages=[
        {"role": "system", "content": system},
        *messages,
    ],
)
# Content access (differs from Anthropic):
text = response.choices[0].message.content  # str
# Token counts (field names differ from Anthropic):
input_tokens = response.usage.prompt_tokens      # NOT input_tokens
output_tokens = response.usage.completion_tokens  # NOT output_tokens
```

**Critical field name difference:** Anthropic uses `input_tokens`/`output_tokens`; OpenAI uses `prompt_tokens`/`completion_tokens`.

### Structured Output with response_format (replaces tool_use)

For `ScriptAgent` and `SeoThumbnailAgent`, replace `tools=` + `tool_choice=` with `response_format=`:

```python
# Source: VERIFIED — openai 2.21.0 ResponseFormatJSONSchema type confirmed
response = self._client.chat.completions.create(
    model=self.config.agents.lm_studio_model,
    max_tokens=max_tokens,
    messages=[...],
    response_format={
        "type": "json_schema",
        "json_schema": {
            "name": "generate_script",  # must match a stable identifier
            "strict": True,
            "schema": SCRIPT_SCHEMA,    # dict from Pydantic or existing input_schema
        },
    },
)
# Response is a JSON STRING — must parse it (unlike tool_use where .input was a dict):
result = json.loads(response.choices[0].message.content)
```

**Breaking difference from tool_use:** `tool_use_block.input` was already a dict. With `response_format`, `content` is a raw JSON string — `json.loads()` is required.

### Pydantic Schema Generation (D-03)

The existing `SCRIPT_TOOL["input_schema"]` and `SEO_THUMBNAIL_TOOL["input_schema"]` are already valid JSON Schema dicts. They can be used directly as the `schema` value in `response_format`. No Pydantic model conversion is strictly required, but Pydantic can be added for validation if desired.

Recommended approach — use existing schema dicts directly (minimal change, lower risk):

```python
# In script.py — reuse existing SCRIPT_TOOL schema
SCRIPT_SCHEMA = SCRIPT_TOOL["input_schema"]  # already a valid JSON Schema dict

# In seo_thumbnail.py
SEO_SCHEMA = SEO_THUMBNAIL_TOOL["input_schema"]

# In API call:
response_format={
    "type": "json_schema",
    "json_schema": {
        "name": "generate_script",
        "strict": True,
        "schema": SCRIPT_SCHEMA,
    },
}
result = json.loads(response.choices[0].message.content)
```

Optional Pydantic validation after parse:

```python
from pydantic import BaseModel, ValidationError

class ScriptLine(BaseModel):
    narration: str
    b_roll: str
    section: str

class ScriptOutput(BaseModel):
    topic_slug: str
    # ... all fields
    lines: list[ScriptLine]

# After json.loads:
try:
    validated = ScriptOutput.model_validate(result)
    result = validated.model_dump()
except ValidationError as e:
    raise ValueError(f"LLM returned invalid schema: {e}")
```

### Retry Exception Mapping (D-02, LLM-05)

OpenAI SDK exception names are identical to Anthropic's for the four retryable types:

```python
# Old (Anthropic):
from anthropic import (
    RateLimitError, InternalServerError, APIConnectionError, APITimeoutError
)

# New (OpenAI) — same names, different module:
from openai import (
    RateLimitError, InternalServerError, APIConnectionError, APITimeoutError
)
```

[VERIFIED: `from openai import RateLimitError, InternalServerError, APIConnectionError, APITimeoutError` succeeds in openai 2.21.0]

The RETRYABLE tuple and BACKOFF loop require only the import change — the logic is identical.

### Cost Tracking Simplification (D-05, LLM-06)

```python
# Old _append_cost_log signature and log entry:
def _append_cost_log(self, input_tokens, output_tokens, cost):
    existing.append({
        "ts": ..., "agent": ..., "channel_id": ...,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": cost,   # <-- DROP THIS
    })

# New:
def _append_cost_log(self, input_tokens, output_tokens):
    existing.append({
        "ts": ..., "agent": ..., "channel_id": ...,
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_usd": 0.0,    # always $0 for local inference
    })

# New _log_call:
def _log_call(self, response):
    in_tok = response.usage.prompt_tokens
    out_tok = response.usage.completion_tokens
    logger.info(f"[{self.name}] call complete | in={in_tok} out={out_tok} cost=$0.00")
    self._append_cost_log(in_tok, out_tok)
```

Note: keeping `cost_usd: 0.0` in the log schema preserves backward compatibility with any tooling that reads `api_costs.json`. Alternatively drop it entirely — decision left to Claude's discretion.

### Config Model Changes (D-04, CONF-01)

```python
# config/models.py — replace AgentsConfig fields:

class AgentsConfig(BaseModel):
    # Old (remove):
    # script_model: str = "claude-opus-4-5"
    # default_model: str = "claude-sonnet-4-5"

    # New:
    lm_studio_url: str = "http://localhost:1234/v1"
    lm_studio_model: str = "gemma-4"  # overridable in config.yaml
    max_tokens: int = 4096            # unchanged
```

```yaml
# config.yaml — update agents section:
agents:
  lm_studio_url: "http://localhost:1234/v1"
  lm_studio_model: "gemma-4"
  max_tokens: 4096
```

### LM Studio Notes

LM Studio's OpenAI-compatible endpoint behavior:
- Default URL: `http://localhost:1234/v1` [ASSUMED — standard LM Studio default; user should verify their installation]
- The model name in the API call must match the model loaded in LM Studio exactly (case-sensitive string)
- `strict: true` in `response_format` may not be fully supported by all local models; if generation fails, try `strict: false` [ASSUMED — local model behavior varies]
- `response.usage` may be `None` if LM Studio doesn't return token counts; defensive access needed: `response.usage.prompt_tokens if response.usage else 0`

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| JSON Schema from Pydantic | Manual schema dicts | `model.model_json_schema()` or existing `input_schema` | Already exists; Pydantic handles `$defs`, required fields, etc. |
| HTTP retry logic | Custom retry loop with sleep | Existing BACKOFF list + exception catch | Already implemented; only imports change |
| OpenAI client configuration | Custom requests session | `OpenAI(base_url=..., api_key=...)` | SDK handles auth headers, timeout, connection pooling |

---

## Common Pitfalls

### Pitfall 1: Token Field Name Mismatch

**What goes wrong:** Code reads `response.usage.input_tokens` — this is the Anthropic field name. The OpenAI SDK uses `prompt_tokens` and `completion_tokens`.

**Why it happens:** Muscle memory from Anthropic SDK; both are on a `.usage` object so the AttributeError may not be obvious.

**How to avoid:** Find-replace all `usage.input_tokens` → `usage.prompt_tokens` and `usage.output_tokens` → `usage.completion_tokens`. Add a defensive check: `if response.usage else 0`.

**Warning signs:** `AttributeError: 'CompletionUsage' object has no attribute 'input_tokens'` at runtime.

### Pitfall 2: response_format Content is a String, Not a Dict

**What goes wrong:** Code does `result = response.choices[0].message.content` and treats it as a dict (like `tool_use_block.input` was). `content` is a JSON string.

**Why it happens:** With `tool_use`, Anthropic pre-parsed the JSON into a dict. With `response_format`, the SDK returns the raw string.

**How to avoid:** Always `json.loads(response.choices[0].message.content)` immediately after getting the response.

**Warning signs:** `TypeError: string indices must be integers` when accessing result fields.

### Pitfall 3: strict: True Breaks on Local Models

**What goes wrong:** LM Studio with Gemma 4 may not support strict JSON schema enforcement. The model may return valid JSON but the SDK (or LM Studio) may reject the call.

**Why it happens:** OpenAI's strict mode enforces additional constraints (no additional properties, all properties required). Local models may not implement this at the server level.

**How to avoid:** Use `"strict": False` initially. If the model reliably returns structured JSON, `strict` adds no value for local inference since there's no server-side enforcement anyway.

**Warning signs:** HTTP 400 or 422 errors on structured output calls.

### Pitfall 4: Mock Mode Detection Change Breaks Existing Tests

**What goes wrong:** All existing tests rely on `ANTHROPIC_API_KEY` being absent to trigger mock mode. After migration, mock triggers on `YTAGENT_MOCK=1`. Tests that don't set `YTAGENT_MOCK=1` will try to connect to a real LM Studio.

**Why it happens:** The trigger condition changes from absence of a key to presence of a flag.

**How to avoid:** Update `conftest.py` to set `YTAGENT_MOCK=1` by default for all tests. Update any test that patches `ANTHROPIC_API_KEY` to instead set `YTAGENT_MOCK`.

**Warning signs:** Tests fail with `APIConnectionError: Connection refused` instead of using fixtures.

### Pitfall 5: seo_thumbnail_fixture.json Uses "tool_input" Key

**What goes wrong:** The existing SEO fixture has the metadata under `fixture["tool_input"]`. After migration, the fixture shape should match the new mock return format.

**Why it happens:** The fixture was structured to simulate the Anthropic `tool_use` response envelope. The code in `generate_metadata` does `fixture["tool_input"]` in mock mode.

**How to avoid:** Either update the fixture to return the metadata dict directly, or update the mock path to use the new fixture structure. Align fixture shape with whatever the live path returns.

### Pitfall 6: ScriptAgent and SeoThumbnailAgent Bypass BaseAgent.call()

**What goes wrong:** Migrating only `BaseAgent.call()` and missing the direct `self._client.messages.create()` calls in `_call_with_tools()` and `_call_claude()`.

**Why it happens:** Both agents call the Anthropic SDK directly for tool_use, bypassing `BaseAgent.call()`. These calls need separate migration.

**How to avoid:** Search for `self._client.messages.create` in all agent files. There are two call sites beyond `BaseAgent.call()`.

### Pitfall 7: self.model Field No Longer Valid

**What goes wrong:** `BaseAgent` sets `model: str = "claude-sonnet-4-5"` as a class attribute. ScriptAgent sets `self.model = config.agents.script_model`. After migration, `config.agents.script_model` is removed.

**Why it happens:** Config field rename from `script_model` → `lm_studio_model`.

**How to avoid:** Remove `self.model` override in both ScriptAgent and SeoThumbnailAgent. BaseAgent should read from `config.agents.lm_studio_model` directly.

---

## Code Examples

### BaseAgent `__init__` After Migration

```python
# Source: pattern derived from verified OpenAI SDK 2.21.0 behavior
def __init__(self, channel_id: str = "default", config: AppConfig | None = None):
    self.channel_id = channel_id
    self._mock = os.getenv("YTAGENT_MOCK", "").strip() == "1"

    if not self._mock:
        lm_url = config.agents.lm_studio_url if config else "http://localhost:1234/v1"
        lm_model = config.agents.lm_studio_model if config else "gemma-4"
        self._client = OpenAI(api_key="lm-studio", base_url=lm_url)
        self.model = lm_model
    else:
        self._client = None
        self.model = "mock"
        logger.info(f"[MOCK] YTAGENT_MOCK=1 — {self.name} will use fixture responses")
```

Note: `config` is currently not passed to BaseAgent `__init__`. The simplest approach is to read `lm_studio_url` and `lm_studio_model` directly from the config in subclass `__init__` before calling `super().__init__()`, or pass them as explicit params.

### BaseAgent `call()` After Migration

```python
# Source: pattern derived from verified OpenAI SDK 2.21.0 behavior
def call(self, messages: list[dict], system: str = "", max_tokens: int = 1024) -> dict:
    if self._mock:
        return self._load_fixture()

    for attempt, delay in enumerate(BACKOFF):
        try:
            response = self._client.chat.completions.create(
                model=self.model,
                max_tokens=max_tokens,
                messages=[{"role": "system", "content": system}, *messages],
            )
            self._log_call(response)
            return {
                "content": response.choices[0].message.content,
                "usage": {
                    "input_tokens": response.usage.prompt_tokens if response.usage else 0,
                    "output_tokens": response.usage.completion_tokens if response.usage else 0,
                },
            }
        except RETRYABLE as e:
            if attempt == len(BACKOFF) - 1:
                raise
            logger.warning(f"[{self.name}] Retry {attempt + 1} after {delay}s: {e}")
            time.sleep(delay)
```

### ScriptAgent `_call_with_tools()` After Migration

```python
# Source: pattern derived from verified OpenAI SDK 2.21.0 + existing SCRIPT_TOOL schema
response = self._client.chat.completions.create(
    model=self.model,
    max_tokens=self.config.agents.max_tokens,
    messages=[
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_message},
    ],
    response_format={
        "type": "json_schema",
        "json_schema": {
            "name": "generate_script",
            "strict": False,   # local models; see Pitfall 3
            "schema": SCRIPT_TOOL["input_schema"],
        },
    },
)
result = json.loads(response.choices[0].message.content)
```

### Test conftest.py Update

```python
# tests/conftest.py — add to ensure mock mode for all tests
import pytest

@pytest.fixture(autouse=True)
def set_mock_mode(monkeypatch):
    monkeypatch.setenv("YTAGENT_MOCK", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
```

---

## Assumptions Log

| # | Claim | Section | Risk if Wrong |
|---|-------|---------|---------------|
| A1 | LM Studio default URL is `http://localhost:1234/v1` | Standard Stack, Config | Config won't connect; user must update `lm_studio_url` in config.yaml — low risk, easily fixed |
| A2 | `strict: False` is safe for local models; `strict: True` may cause errors | Common Pitfalls #3 | If strict mode works, no issue; if it silently fails, structured output may be garbage |
| A3 | Gemma 4 reliably produces valid JSON when given a JSON schema in response_format | Architecture | If model ignores schema, json.loads will raise; retry loop will help but not guarantee |
| A4 | `response.usage` may be None for some LM Studio responses | Code Examples | If None and not guarded, AttributeError at `response.usage.prompt_tokens` |

---

## Open Questions

1. **Should `cost_usd: 0.0` be kept in api_costs.json entries or dropped entirely?**
   - What we know: D-05 says drop the field. Keeping it as 0.0 preserves backward compat.
   - What's unclear: Whether any existing code reads `cost_usd` from the log.
   - Recommendation: Drop the field per D-05; simpler schema.

2. **How should BaseAgent receive the config for lm_studio_url/model?**
   - What we know: Currently `BaseAgent.__init__` takes only `channel_id`. ScriptAgent and SeoThumbnailAgent already receive `config` and set `self.model` manually.
   - What's unclear: Whether to change BaseAgent's signature or have subclasses pass url/model as explicit args.
   - Recommendation: Pass `lm_studio_url` and `lm_studio_model` as constructor params to BaseAgent; subclasses extract from config and pass through. Avoids circular dependency.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| openai SDK | LLM-01 through LLM-06 | Yes | 2.21.0 installed | — |
| Python 3.11 | Runtime | Yes | (project requirement met) | — |
| LM Studio (running) | Integration tests | Unknown — not checked | — | YTAGENT_MOCK=1 covers unit tests |
| Gemma 4 (loaded in LM Studio) | Integration tests | Unknown — not checked | — | YTAGENT_MOCK=1 covers unit tests |

**Missing dependencies with no fallback:**
- None that block unit tests. Integration tests require LM Studio running with Gemma 4 loaded; mock mode covers all automated tests.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 8.x |
| Config file | `pytest.ini` (testpaths=tests, pythonpath=.) |
| Quick run command | `pytest tests/agents/test_base.py -x` |
| Full suite command | `pytest tests/ -x` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| LLM-01 | BaseAgent creates OpenAI client with correct base_url | unit | `pytest tests/agents/test_base.py::test_client_uses_lm_studio_url -x` | ❌ Wave 0 |
| LLM-02 | ScriptAgent returns valid script dict from response_format response | unit | `pytest tests/agents/test_script.py -x -k mock` | ✅ (needs update) |
| LLM-03 | SeoThumbnailAgent returns valid metadata dict | unit | `pytest tests/agents/test_seo_thumbnail.py -x -k mock` | ✅ (needs update) |
| LLM-04 | YTAGENT_MOCK=1 triggers mock without API calls | unit | `pytest tests/agents/test_base.py::test_mock_mode_env_var -x` | ❌ Wave 0 |
| LLM-05 | BaseAgent retries 3 times on APIConnectionError | unit | `pytest tests/agents/test_base.py::test_retry_logic -x` | ✅ (needs import update) |
| LLM-06 | Cost log entry has cost_usd=0.0 and token counts | unit | `pytest tests/agents/test_base.py::test_cost_log -x` | ✅ (needs assertion update) |
| CONF-01 | AppConfig loads lm_studio_url and lm_studio_model from yaml | unit | `pytest tests/config/test_loader.py -x` | ✅ (needs update) |
| CONF-03 | requirements.txt has openai, anthropic is commented | manual | inspect file | — |
| CONF-04 | .env.example has LM_STUDIO_URL and YTAGENT_MOCK | manual | inspect file | — |

### Sampling Rate
- **Per task commit:** `pytest tests/agents/test_base.py -x`
- **Per wave merge:** `pytest tests/ -x`
- **Phase gate:** `pytest tests/ -x` green before `/gsd-verify-work`

### Wave 0 Gaps
- [ ] `tests/agents/test_base.py` — add `test_client_uses_lm_studio_url`, `test_mock_mode_env_var` (new behavior tests for LLM-01, LLM-04)
- [ ] `tests/conftest.py` — add `autouse` fixture setting `YTAGENT_MOCK=1` and deleting `ANTHROPIC_API_KEY`

*(All existing test files exist; they need import updates and assertion changes, not new files — except the two new test functions noted above.)*

---

## Sources

### Primary (HIGH confidence)
- `openai` PyPI package — `pip show openai` confirmed 2.21.0 installed; `2.31.0` available
- `openai._exceptions` module — direct inspection confirmed `RateLimitError`, `InternalServerError`, `APIConnectionError`, `APITimeoutError` import paths [VERIFIED]
- `openai.types.chat.ChatCompletion` — model_fields inspection confirmed `choices`, `usage` structure [VERIFIED]
- `openai.types.shared_params.ResponseFormatJSONSchema` — confirmed import path and schema structure [VERIFIED]
- OpenAI client `base_url` param — confirmed by creating `OpenAI(api_key="dummy", base_url="http://localhost:1234/v1")` [VERIFIED]
- Existing codebase: `base.py`, `script.py`, `seo_thumbnail.py`, `config/models.py`, `config.yaml`, fixtures — direct file reads [VERIFIED]

### Secondary (MEDIUM confidence)
- LM Studio OpenAI compatibility: widely documented pattern; default URL `http://localhost:1234/v1` is standard [ASSUMED — not probed live]

### Tertiary (LOW confidence)
- Gemma 4 + `strict: True` behavior on LM Studio [ASSUMED — local model behavior unverified]

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — openai SDK verified installed, exception imports verified
- Architecture: HIGH — response structure verified by SDK introspection; diff from Anthropic clearly documented
- Pitfalls: HIGH — derived from direct code reading and SDK verification
- LM Studio runtime behavior: LOW — cannot probe without running instance

**Research date:** 2026-04-10
**Valid until:** 2026-05-10 (openai SDK stable; LM Studio compatibility patterns stable)
