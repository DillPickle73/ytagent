---
phase: 07-llm-backend-migration
plan: 02
subsystem: llm-backend
tags: [llm, script-agent, seo-thumbnail-agent, openai-sdk, response-format, lm-studio]
requirements:
  - LLM-02
  - LLM-03
dependency_graph:
  requires:
    - 07-01 (BaseAgent on OpenAI SDK + lm_studio_url/model config)
  provides:
    - ScriptAgent using OpenAI response_format json_schema
    - SeoThumbnailAgent using OpenAI response_format json_schema
  affects:
    - ytagent/pipeline orchestrator (no code change; downstream callers unchanged)
tech_stack:
  added: []
  patterns:
    - "response_format={'type':'json_schema','json_schema':{'name':..,'strict':False,'schema':TOOL['input_schema']}}"
    - "json.loads(response.choices[0].message.content) to parse structured output"
    - "Reuse existing Anthropic tool input_schema dicts verbatim as JSON Schema"
key_files:
  created: []
  modified:
    - ytagent/agents/script.py
    - ytagent/agents/seo_thumbnail.py
    - tests/agents/test_script.py
decisions:
  - "Kept method names _call_with_tools / _call_claude to minimize test churn"
  - "strict: False per RESEARCH.md Pitfall 3 — local Gemma may not honor strict JSON Schema"
  - "SeoThumbnail fixture retained tool_input key — mock path was already shape-compatible with live json.loads result"
  - "Refreshed docstrings in both agent files to drop stale Claude/tool_use language"
metrics:
  duration_minutes: 3
  tasks_completed: 2
  files_modified: 3
  completed: "2026-04-12T00:00:00Z"
---

# Phase 7 Plan 2: ScriptAgent & SeoThumbnailAgent Migration Summary

Completed the LLM backend migration: both structured-output agents now call LM Studio via `chat.completions.create` with `response_format={"type":"json_schema", ...}` using the existing `SCRIPT_TOOL["input_schema"]` / `SEO_THUMBNAIL_TOOL["input_schema"]` dicts verbatim as JSON Schemas. No active Anthropic SDK code remains in `ytagent/agents/`.

## What Changed

### ScriptAgent (Task 1)

- `__init__` now calls `super().__init__(channel_id=channel_id, config=config)` so BaseAgent builds the OpenAI client with `lm_studio_url` / `lm_studio_model`. Removed the obsolete `self.model = config.agents.script_model` line (the field no longer exists after Plan 01).
- `_call_with_tools` rewritten: replaced `messages.create(system=..., tools=[SCRIPT_TOOL], tool_choice={...})` with `chat.completions.create(messages=[system_msg, user_msg], response_format={"type":"json_schema","json_schema":{"name":"generate_script","strict":False,"schema":SCRIPT_TOOL["input_schema"]}})`.
- Structured output is parsed via `json.loads(response.choices[0].message.content)` instead of `tool_use_block.input`.
- Retry loop (`BACKOFF` / `RETRYABLE`) unchanged — already points at OpenAI exceptions after Plan 01.
- Word-count recomputation step (Pitfall 3 mitigation) unchanged.

### SeoThumbnailAgent (Task 2)

- `__init__` now calls `super().__init__(channel_id=channel_id, config=config)` and drops `self.model = config.agents.script_model`.
- `_call_claude` rewritten with the same `response_format` json_schema pattern using `SEO_THUMBNAIL_TOOL["input_schema"]`. Returns `json.loads(response.choices[0].message.content)`.
- Mock path (`fixture["tool_input"]`) is shape-compatible with the live `json.loads` result, so no fixture update was required.
- Docstrings refreshed across both agent files so stale "Claude tool_use" language doesn't mislead future readers.

### Tests (Task 1)

- `tests/agents/test_script.py::_make_agent` now sets `os.environ["YTAGENT_MOCK"] = "1"` instead of popping `ANTHROPIC_API_KEY`. All 15 script tests pass; non-mock paths continue to work via `agent._mock = False` + `monkeypatch.setattr(agent, "_call_with_tools", ...)`.
- `tests/agents/test_seo_thumbnail.py` needed no changes — `conftest.py`'s autouse `YTAGENT_MOCK=1` fixture covers all tests.

## Verification

```
pytest tests/agents/test_script.py -x          -> 15 passed
pytest tests/agents/test_seo_thumbnail.py -x   -> 13 passed
pytest tests/ -x                               -> 130 passed
```

Grep sanity:
- `grep -r "from anthropic" ytagent/` → empty
- `grep -r "messages\.create" ytagent/agents/` → empty
- `grep -r "block\.type == .tool_use." ytagent/agents/` → empty
- Remaining "tool_use" mentions are stale-comment-free; docstrings now reference "response_format json_schema" / "LM Studio".

## Deviations from Plan

**[Rule 2 - Hygiene] Refreshed agent docstrings.** The plan only required migrating the API calls, but the file- and class-level docstrings in `script.py` and `seo_thumbnail.py` still described the code as "Claude tool_use." Left in place, they would mislead every future reader. Updated in the Task 2 commit alongside the behavioral change. No functional impact.

## Known Stubs

None. Both agents are fully wired against the OpenAI SDK targeting LM Studio. No Anthropic imports remain in active agent code.

## Commits

- `70260a5` feat(07-02): migrate ScriptAgent to OpenAI response_format
- `67b1fd8` feat(07-02): migrate SeoThumbnailAgent to OpenAI response_format

## Self-Check: PASSED

- FOUND: ytagent/agents/script.py (contains `chat.completions.create`, `response_format=`, `json.loads(response.choices[0].message.content)`, `"strict": False`, `SCRIPT_TOOL["input_schema"]`)
- FOUND: ytagent/agents/seo_thumbnail.py (contains same markers with `SEO_THUMBNAIL_TOOL["input_schema"]`)
- FOUND: tests/agents/test_script.py (`YTAGENT_MOCK` set in `_make_agent`)
- FOUND: commit 70260a5
- FOUND: commit 67b1fd8
- VERIFIED: `pytest tests/ -x` → 130 passed
- VERIFIED: no `self._client.messages.create` in ytagent/agents/
- VERIFIED: no `tool_choice` in ytagent/agents/
- VERIFIED: no `block.type == "tool_use"` in ytagent/agents/
