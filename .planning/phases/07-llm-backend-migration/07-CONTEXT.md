# Phase 7: LLM Backend Migration - Context

**Gathered:** 2026-04-10
**Status:** Ready for planning

<domain>
## Phase Boundary

Replace all active Anthropic SDK usage with OpenAI-compatible SDK targeting LM Studio (Gemma 4). Migrate structured output from Claude tool_use to JSON Schema response_format. Update config, mock mode, and cost tracking. No cloud API dependency when running the pipeline.

</domain>

<decisions>
## Implementation Decisions

### SDK Swap Strategy
- **D-01:** Clean replace — all active agent code switches from Anthropic SDK to OpenAI SDK. No dual-backend, no runtime switch. Anthropic SDK remains in `requirements.txt` as an unused optional dependency but nothing imports it.

### Mock Mode
- **D-02:** Claude's Discretion. Preferred direction: `YTAGENT_MOCK=1` env var is the sole trigger for mock mode (strict mode). If mock is not set and LM Studio is unreachable, fail loud with a clear error. No silent auto-fallback.

### Structured Output Migration
- **D-03:** Claude's Discretion. Preferred direction: Define output schemas as Pydantic models. Use `model.model_json_schema()` to generate the JSON Schema for OpenAI's `response_format` parameter. Pydantic also validates the parsed response — single source of truth for schema + validation. Consistent with existing Pydantic usage in `ytagent/config/models.py`.

### Config Updates
- **D-04:** Add `lm_studio_url` and `lm_studio_model` fields to config model (`AgentsConfig` or new section). Drop Claude model name fields (`script_model`, `default_model`). LM Studio URL and model name must be configurable in `config.yaml` without code changes (CONF-01).

### Cost Tracking
- **D-05:** Simplify to token-only logging. Drop `cost_usd` field and hardcoded Anthropic pricing rates from `_append_cost_log`. Keep token count logging (`input_tokens`, `output_tokens`) — useful for monitoring prompt sizes. Local inference is always $0.

### Claude's Discretion
- Mock mode implementation details (D-02): exact error messages, whether to probe LM Studio health at agent init or first call
- Structured output approach (D-03): Pydantic model location (inline in agent files vs separate `schemas.py`), naming conventions
- Retry exception mapping: which OpenAI SDK exceptions map to the existing retry logic (replacing `RateLimitError`, `InternalServerError`, etc.)

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Requirements & Roadmap
- `.planning/REQUIREMENTS.md` — LLM-01 through LLM-06, CONF-01, CONF-03, CONF-04 define acceptance criteria
- `.planning/ROADMAP.md` §Phase 7 — success criteria (5 items) and requirement mapping

### Existing Agent Code (migration targets)
- `ytagent/agents/base.py` — BaseAgent with Anthropic client, retry logic, mock mode, cost tracking
- `ytagent/agents/script.py` — ScriptAgent with `SCRIPT_TOOL` tool_use schema (~15 fields, nested `lines` array)
- `ytagent/agents/seo_thumbnail.py` — SeoThumbnailAgent with `SEO_THUMBNAIL_TOOL` tool_use schema
- `ytagent/config/models.py` — AppConfig Pydantic models (AgentsConfig has Claude model names)

### Out of Scope Reference
- `.planning/REQUIREMENTS.md` §Out of Scope — confirms "Anthropic SDK removal from codebase" is explicitly excluded; keep as optional fallback

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `BaseAgent` class (`ytagent/agents/base.py`): retry logic pattern (BACKOFF list, exception-based retry loop) — can be adapted for OpenAI SDK exceptions
- `AppConfig` Pydantic model hierarchy (`ytagent/config/models.py`): established pattern for config sections, extend with LM Studio config
- Fixture-based mock system (`_load_fixture` method, `ytagent/agents/fixtures/`): JSON fixture files per agent — mock mode infrastructure stays, just needs new trigger

### Established Patterns
- All agents inherit from `BaseAgent` and call `self.call()` or directly use `self._client`
- ScriptAgent and SeoThumbnailAgent bypass `BaseAgent.call()` — they call `self._client.messages.create()` directly with `tools=` parameter. Migration must update these direct calls too.
- Config loaded from `config.yaml` via Pydantic `AppConfig` model
- Per-agent loguru logging with file rotation

### Integration Points
- `BaseAgent.__init__` — client creation, mock detection (needs full rewrite)
- `BaseAgent.call()` — API call method (needs OpenAI SDK equivalent)
- `ScriptAgent._call_claude()` / `SeoThumbnailAgent._generate_seo()` — direct tool_use calls (need response_format migration)
- `BaseAgent._log_call()` and `_append_cost_log()` — cost tracking (simplify to token-only)
- `requirements.txt` — add `openai>=1.0.0`, keep `anthropic` as optional
- `.env` template — add `LM_STUDIO_URL`, `YTAGENT_MOCK`

</code_context>

<specifics>
## Specific Ideas

No specific requirements — open to standard approaches

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 07-llm-backend-migration*
*Context gathered: 2026-04-10*
