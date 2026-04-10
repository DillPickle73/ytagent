# Phase 7: LLM Backend Migration - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-04-10
**Phase:** 07-llm-backend-migration
**Areas discussed:** SDK swap strategy, Mock mode redesign, Structured output migration, Config & cost tracking

---

## SDK Swap Strategy

| Option | Description | Selected |
|--------|-------------|----------|
| Dual-backend with runtime switch | BaseAgent detects config and creates Anthropic or OpenAI client. Both SDKs stay as active dependencies. | |
| OpenAI SDK only, Anthropic as dead code | Replace all active imports with openai. Anthropic SDK stays in requirements.txt but no agent imports it. | ✓ |
| OpenAI SDK primary, thin Anthropic adapter | BaseAgent uses OpenAI SDK interface. Small adapter wraps Anthropic SDK, selectable via config. | |

**User's choice:** OpenAI SDK only, Anthropic as dead code
**Notes:** Clean swap, no dual-backend complexity.

---

## Mock Mode Redesign

| Option | Description | Selected |
|--------|-------------|----------|
| Env var only | YTAGENT_MOCK=1 activates mock. Otherwise always tries LM Studio. | |
| Env var + auto-detect | YTAGENT_MOCK=1 forces mock. Also auto-falls to mock if LM Studio unreachable. | |
| Env var strict | YTAGENT_MOCK=1 for mock, otherwise requires LM Studio. Fail loud if down. | ✓ |

**User's choice:** "pick whatever is best" — deferred to Claude's Discretion
**Notes:** Leaning toward option 3 (env var strict, fail loud).

---

## Structured Output Migration

| Option | Description | Selected |
|--------|-------------|----------|
| Inline dicts | Keep schemas as module-level Python dicts, restructured for OpenAI response_format. | |
| Separate JSON Schema files | Extract to ytagent/agents/schemas/*.json. Agents load at import time. | |
| Pydantic models | Define output schemas as Pydantic models. Use model_json_schema() for response_format. | ✓ |

**User's choice:** "do whatever is best" — deferred to Claude's Discretion
**Notes:** Leaning toward Pydantic models — consistent with existing config pattern, single source of truth.

---

## Config & Cost Tracking

| Option | Description | Selected |
|--------|-------------|----------|
| Keep tracker, log $0.00 | Same api_costs.json structure, cost fields always 0, token counts logged. | |
| Simplify to token-only logging | Drop cost fields entirely. Just log token counts. | ✓ |

**User's choice:** Token-only logging
**Notes:** Config changes (LM Studio URL + model in config.yaml) were non-controversial — no options presented.

---

## Claude's Discretion

- Mock mode implementation details (exact error messages, health probe timing)
- Structured output approach (Pydantic model location, naming)
- Retry exception mapping for OpenAI SDK

## Deferred Ideas

None — discussion stayed within phase scope
