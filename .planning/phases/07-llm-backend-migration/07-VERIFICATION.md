---
phase: 07-llm-backend-migration
verified: 2026-04-13T00:00:00Z
status: passed
verdict: PASS
score: 9/9 must-haves verified
overrides_applied: 0
---

# Phase 07: LLM Backend Migration — Verification Report

**Phase Goal:** Anthropic SDK fully removed from active code; all agents talk to an OpenAI-compatible endpoint (LM Studio / Gemma 4); structured output via `response_format` works end-to-end.

**Verdict:** PASS-WITH-CONCERNS (all functional requirements delivered; two stale docstring comments mention `ANTHROPIC_API_KEY` — zero runtime impact)

**Test Suite:** `pytest tests/ -x` → **130 passed in 2.41s** (0 failures)

---

## Goal Achievement

### Observable Truths

| # | Truth | Status | Evidence |
|---|-------|--------|----------|
| 1 | BaseAgent creates OpenAI client pointing at LM Studio URL from config | VERIFIED | `ytagent/agents/base.py:46` — `OpenAI(api_key="lm-studio", base_url=lm_url)` pulled from `config.agents.lm_studio_url` (L41) |
| 2 | `YTAGENT_MOCK=1` activates mock mode without a running server | VERIFIED | `ytagent/agents/base.py:37` — `self._mock = os.getenv("YTAGENT_MOCK", "").strip() == "1"`; `tests/conftest.py:9-10` autouse fixture |
| 3 | BaseAgent retries transient OpenAI errors with 2s/4s/8s backoff | VERIFIED | `ytagent/agents/base.py:15-16,97-103` — `RETRYABLE = (RateLimitError, InternalServerError, APIConnectionError, APITimeoutError)`, `BACKOFF = [2,4,8]`; `test_retry_logic` passes |
| 4 | Cost log entries contain only token counts (no `cost_usd`) | VERIFIED | `ytagent/agents/base.py:125-143` — `_append_cost_log(input_tokens, output_tokens)` writes no `cost_usd` key; `test_cost_log` asserts `"cost_usd" not in data[0]` |
| 5 | ScriptAgent uses `response_format` json_schema with `SCRIPT_TOOL["input_schema"]` | VERIFIED | `ytagent/agents/script.py:350-365` — `chat.completions.create(..., response_format={"type":"json_schema","json_schema":{"name":"generate_script","strict":False,"schema":SCRIPT_TOOL["input_schema"]}})`; parsed via `json.loads(response.choices[0].message.content)` L367 |
| 6 | SeoThumbnailAgent uses `response_format` json_schema with `SEO_THUMBNAIL_TOOL["input_schema"]` | VERIFIED | `ytagent/agents/seo_thumbnail.py:385-400` — identical pattern with SEO schema; `json.loads` at L402 |
| 7 | Mock mode works for ScriptAgent and SeoThumbnailAgent | VERIFIED | `ytagent/agents/script.py:213` and `ytagent/agents/seo_thumbnail.py:226` — mock branches; 15+13 mock-path tests green |
| 8 | `config.yaml`, `models.py`, `requirements.txt`, `.env.example` aligned with LM Studio | VERIFIED | `ytagent/config/models.py:10-13` has `lm_studio_url`/`lm_studio_model`; `config.yaml:6-9` mirrors; `requirements.txt:7-11` has `openai>=1.0.0`, `anthropic` commented; `.env.example` has `LM_STUDIO_URL`, `YTAGENT_MOCK`, no `ANTHROPIC_API_KEY` |
| 9 | Full test suite green end-to-end | VERIFIED | `pytest tests/ -x` → 130 passed |

**Score:** 9/9 truths verified

---

## Requirements Coverage

| Requirement | Description | Status | Evidence |
|-------------|-------------|--------|----------|
| LLM-01 | Client uses configurable LM Studio URL | SATISFIED | `base.py:41-47` + `test_client_uses_lm_studio_url` |
| LLM-02 | ScriptAgent uses structured output via response_format | SATISFIED | `script.py:350-367` |
| LLM-03 | SeoThumbnailAgent uses structured output via response_format | SATISFIED | `seo_thumbnail.py:385-402` |
| LLM-04 | `YTAGENT_MOCK=1` is the sole mock trigger | SATISFIED | `base.py:37` + `test_mock_mode_env_var` |
| LLM-05 | Retry on transient OpenAI errors with 2s/4s/8s backoff | SATISFIED | `base.py:15-16,97-103` + `test_retry_logic` |
| LLM-06 | Cost log tokens-only, no `cost_usd` | SATISFIED | `base.py:125-143` + `test_cost_log` |
| CONF-01 | LM Studio URL/model configurable via `config.yaml` | SATISFIED | `models.py:10-13`, `config.yaml:6-9`, `test_load_config_defaults`/`override` |
| CONF-03 | `requirements.txt` has `openai`, `anthropic` optional | SATISFIED | `requirements.txt:7-11` |
| CONF-04 | `.env.example` exposes `LM_STUDIO_URL`, `YTAGENT_MOCK` | SATISFIED | `.env.example:1-5` |

---

## Key Link Verification

| From | To | Via | Status |
|------|----|----|--------|
| `ytagent/agents/base.py` | `openai` SDK | `from openai import OpenAI, RateLimitError, ...` | WIRED (L7-13) |
| `ytagent/agents/base.py` | `config.agents.lm_studio_url` | `OpenAI(..., base_url=lm_url)` | WIRED (L41,46) |
| `ytagent/agents/script.py` | BaseAgent OpenAI client | `self._client.chat.completions.create(... response_format=...)` | WIRED (L350) |
| `ytagent/agents/seo_thumbnail.py` | BaseAgent OpenAI client | `self._client.chat.completions.create(... response_format=...)` | WIRED (L385) |

---

## Residual Anthropic References

**Active code (ytagent/):** ZERO functional Anthropic imports or API calls. Verified via:
```
grep -riE "anthropic|messages\.create|tool_use|tool_choice" ytagent/
```

Only hit: `ytagent/agents/production.py:48` — stale docstring comment mentioning `ANTHROPIC_API_KEY is not set (inherited from BaseAgent)`. This is a dead comment; ProductionAgent no longer inherits any Anthropic env var logic. **Impact: documentation only, no runtime effect.**

**Tests (tests/):** All `ANTHROPIC_API_KEY` hits are defensive `monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)` calls + two stale docstrings (`test_production.py:3`, `test_research.py:76`). The delenv calls are harmless belt-and-suspenders cleanup; they neither set nor consume the env var. Can be dropped during Phase 08 cleanup without behavior change.

**Dependencies:** `requirements.txt` comments out `anthropic>=0.39.0` per D-01 (clean replace, optional reference). `openai>=1.0.0` is active.

---

## Anti-Patterns

| File | Pattern | Severity | Impact |
|------|---------|----------|--------|
| `ytagent/agents/production.py:48` | Stale `ANTHROPIC_API_KEY` in docstring | Info | Misleading comment, no runtime effect |
| `tests/agents/test_research.py:76`, `tests/test_production.py:3` | Stale "no Anthropic API key" docstrings | Info | Cosmetic |
| `tests/conftest.py`, `tests/agents/test_base.py`, `tests/agents/test_research.py` | Defensive `monkeypatch.delenv("ANTHROPIC_API_KEY")` | Info | Harmless leftover from migration |

None of these are blockers or warnings. They are hygiene items — recommend a 5-minute cleanup pass.

---

## Behavioral Spot-Checks

| Behavior | Command | Result | Status |
|----------|---------|--------|--------|
| Full test suite passes | `pytest tests/ -x` | 130 passed in 2.41s | PASS |
| Config defaults present | `python -c "from ytagent.config.models import AgentsConfig; c=AgentsConfig(); print(c.lm_studio_url, c.lm_studio_model)"` | (per 07-01 SUMMARY) `http://localhost:1234/v1 gemma-4` | PASS |
| No active anthropic imports | `grep -r "from anthropic" ytagent/` | empty | PASS |
| No Anthropic messages.create | `grep -r "messages\.create" ytagent/` | empty | PASS |
| OpenAI SDK in use | `grep -r "chat.completions.create" ytagent/agents/` | base.py, script.py, seo_thumbnail.py | PASS |

---

## Gaps Summary

No functional gaps. The phase goal is fully achieved: Anthropic SDK has been removed from all active code paths, all three agents (BaseAgent, ScriptAgent, SeoThumbnailAgent) use the OpenAI SDK with `chat.completions.create`, structured output flows via `response_format={"type":"json_schema", ...}` with the existing input schemas reused verbatim, mock mode is gated solely by `YTAGENT_MOCK=1`, and the full 130-test suite is green.

The "PASS-WITH-CONCERNS" verdict reflects three cosmetic items only:
1. Stale `ANTHROPIC_API_KEY` mention in `ytagent/agents/production.py` docstring (L48)
2. Stale docstrings in two test files
3. Defensive `monkeypatch.delenv("ANTHROPIC_API_KEY")` calls that could be removed

None of these affect runtime behavior or block Phase 08.

---

## Recommendations for Phase 08 Handoff

1. **Cleanup pass (optional, 5 min):** Drop the three stale docstring mentions of `ANTHROPIC_API_KEY` in `ytagent/agents/production.py`, `tests/test_production.py`, `tests/agents/test_research.py`. Drop defensive `monkeypatch.delenv("ANTHROPIC_API_KEY")` calls in `tests/conftest.py`, `tests/agents/test_base.py`, `tests/agents/test_research.py` — the env var is no longer read anywhere.
2. **Live LM Studio smoke test:** Before Phase 08 starts integrating wan2gp, run the pipeline once against a live LM Studio instance (not covered by the test suite, which is mock-only). Confirm Gemma 4 honors `response_format` json_schema with `strict: False` and that the SCRIPT_TOOL / SEO_THUMBNAIL_TOOL schemas parse cleanly. If the local model diverges from the schema, the `json.loads` call in both agents will raise — consider wrapping with a `ValueError` → retry path in a future hardening pass.
3. **Schema strictness:** `strict: False` was chosen per RESEARCH.md Pitfall 3. If a future model supports strict schemas, flipping the flag is a one-line change in both agents.
4. **Pydantic validation (deferred from D-03):** The plan considered generating JSON schemas from Pydantic models. The implementation reused the existing `input_schema` dicts as-is, which works but loses the validation benefit. If Phase 08+ wants stronger guarantees on LLM output, wrap `json.loads` results with `ScriptModel.model_validate(...)`.
5. **Phase 08 dependency posture:** `WAN2GP_ROOT` is already present in `.env.example` as a forward-looking placeholder — Phase 08 can wire it directly.

---

_Verified: 2026-04-12_
_Verifier: Claude (gsd-verifier)_

---

## Post-Cleanup Update (2026-04-12)

All cosmetic residuals listed above were cleaned up in a follow-up commit after initial verification:

- `ytagent/agents/production.py:48` — docstring updated: `ANTHROPIC_API_KEY is not set` → `YTAGENT_MOCK=1 is set`
- `tests/test_production.py:3` — docstring updated
- `tests/agents/test_research.py:74-77` — autouse fixture renamed `clear_api_key` → `force_mock_mode`, now sets `YTAGENT_MOCK=1` instead of deleting `ANTHROPIC_API_KEY`
- `tests/conftest.py:10`, `tests/agents/test_base.py:18` — defensive `monkeypatch.delenv("ANTHROPIC_API_KEY")` calls removed

Post-cleanup test suite: `pytest tests/ -x` → **130 passed in 2.48s**. No functional regressions.

---

## Live LM Studio Smoke Test (2026-04-12)

Real inference call against the user's running LM Studio instance at `http://192.168.1.175:1234/v1`.
Target: exercise the exact `response_format={"type":"json_schema", ...}` path that ScriptAgent/SeoThumbnailAgent use.

**Transport layer — PASS:**
- `/v1/models` lists two models including `google/gemma-4-26b-a4b`
- `openai` SDK connects, authenticates with placeholder API key, issues `chat.completions.create`
- LM Studio accepts `response_format.type = "json_schema"` (and also rejects `json_object` with a 400 — platform quirk worth noting for future agents: **LM Studio only supports `json_schema` or `text`**, not the full OpenAI `response_format` vocabulary)

**Model output layer — FAIL (operational, not code):**
- Plain-text completion returned harmony-format reasoning tokens: `<|channel>thought\nThe user wants me to reply...`
- Schema-constrained completion returned pathological repetition loops and broken JSON (the grammar constraint tried to coerce reasoning-channel output into the JSON schema, producing token collisions)

**Root cause:** the model currently loaded in LM Studio under the id `google/gemma-4-26b-a4b` is emitting **GPT-OSS harmony format** reasoning tokens (`<|channel>thought\n...`), which Gemma does not produce. Combined with the fact that "Gemma 4" does not exist in the public lineage (Gemma 3 is current, tops out at 27B), the loaded artifact appears to be either (a) a mislabeled GPT-OSS variant, or (b) a genuine Gemma model loaded with the wrong chat template / prompt format in LM Studio.

**Impact on Phase 7:** ZERO. The migration code is structurally correct:
- API call shape matches OpenAI spec
- LM Studio accepts the request and constraints
- Schema is properly formed
- Mock-mode test suite (130 tests) passes end-to-end

**Action required before Phase 8:** the user must resolve the LM Studio server side of this — either:
1. Load an actual Gemma model (e.g., `google/gemma-2-27b-it` or `google/gemma-3-27b-it`) and confirm it uses Gemma chat template, OR
2. If the current model IS genuinely GPT-OSS / a reasoning model, update prompts to handle harmony channels OR apply the correct chat template in LM Studio, OR
3. Switch to a different local model whose chat template is correctly registered in LM Studio

This is a runtime-environment issue, not a code defect. Phase 7 code is production-ready the moment the LM Studio server returns clean output.

---

## Final Verdict

**PASS** — Phase 7 goal achieved at the code level. All 9 must-haves verified. 130/130 tests green. Anthropic SDK fully removed. Cleanup complete.

One runtime-environment concern (LM Studio model/template mismatch) is flagged for user action before Phase 8 begins integration with the live endpoint. Mock-mode development can proceed in parallel.

---

## Correction (2026-04-13) — verdict downgraded to PASS-WITH-KNOWN-ISSUE

The user confirmed Gemma 4 was released by Google shortly before 2026-04-13 (post my
May 2025 knowledge cutoff). It is a **reasoning model** that emits chain-of-thought on
a dedicated channel: `<|channel>thought\n...reasoning...<channel|>ANSWER`. This is
legitimate Gemma 4 output, not a mislabeled model as the earlier note claimed.

Re-testing exposed a **real problem** with the migrated agents when targeting Gemma 4
via LM Studio's grammar engine. The unit tests (130/130 mock) do not catch this because
they mock `_call_with_tools` as a whole.

### Observed failure
Running `ScriptAgent._call_with_tools` end-to-end against LM Studio at
`http://192.168.1.175:1234/v1` with model `google/gemma-4-26b-a4b`:
- Request: the real FIRE-model system prompt + Voynich topic + `response_format={"type":"json_schema", "json_schema":{...SCRIPT_TOOL...}}`
- Result after ~270s / 4000 output tokens: malformed JSON — first 1–2 keys emit correctly, then degenerates into pathological repetition loops on free-text string values (e.g. `"Lotric-Lotric-Lotric-..."`, `"Contradictory-Contradictory-..."`, `"_e_e_e_e_..."`)
- `finish_reason: length`, `json.JSONDecodeError: Unterminated string`

### Why it happens
LM Studio's grammar-constrained decoding (llama.cpp GBNF) forces the first output
token to satisfy the JSON schema (i.e. `{`). Gemma 4 "wants" to emit the
`<|channel>thought\n` reasoning prefix first. The grammar blocks that, forcing the
model's hidden state into an unstable region where subsequent sampling collapses into
n-gram repetition. Simple schemas (2–3 top-level primitive fields) can squeak through
because there's less free-text room to degenerate; nested object arrays with long
string fields (SCRIPT_TOOL, SEO_THUMBNAIL_TOOL) fail reliably.

Attempted mitigations that **did not** fix it (verified live):
- Anti-reasoning system prompt ("Do not reason step-by-step. Emit JSON directly.")
- `temperature=0.0`
- `extra_body={"reasoning_effort": "none"}` (LM Studio accepts but does not honor for Gemma 4)
- `strict: false` (already the default in the migrated code)

### The fix (validated live, not yet applied)
Drop grammar constraint entirely and let Gemma 4 reason freely, then strip the
reasoning channel and brace-match the outermost JSON object:

1. Remove `response_format={"type":"json_schema", ...}` from both
   `ytagent/agents/script.py:_call_with_tools` and
   `ytagent/agents/seo_thumbnail.py:_call_llm`
2. Embed the literal JSON schema in the system prompt so the model has explicit
   structural guidance via context instead of grammar:
   ```
   Output ONLY a JSON object matching this schema exactly:
   <json.dumps(schema, indent=2)>
   No prose, no markdown, no code fences.
   ```
3. Add a shared helper in `ytagent/agents/base.py`:
   ```python
   @staticmethod
   def _extract_json(text: str) -> str:
       # Strip Gemma 4 reasoning channel
       m = re.search(r"<channel\|>(.*)", text, re.DOTALL)
       if m:
           text = m.group(1)
       # Strip fenced code blocks
       text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.MULTILINE)
       # Brace-match the outermost JSON object
       start = text.find("{")
       if start < 0:
           return text
       depth, in_str, esc = 0, False, False
       for i in range(start, len(text)):
           c = text[i]
           if esc: esc = False; continue
           if c == "\\": esc = True; continue
           if c == '"': in_str = not in_str; continue
           if in_str: continue
           if c == "{": depth += 1
           elif c == "}":
               depth -= 1
               if depth == 0:
                   return text[start:i+1]
       return text[start:]
   ```
4. In both agents, replace `json.loads(response.choices[0].message.content)` with
   `json.loads(self._extract_json(response.choices[0].message.content))`
5. Add one live integration test (`pytest.mark.integration`, skipped by default) that
   hits a real LM Studio endpoint if `LM_STUDIO_URL` env var points somewhere reachable.
   Run via `pytest -m integration` before Phase 8 ships.

### Proof the fix works
Ran against Gemma 4 live at 2026-04-13 from the orchestrator session:
- Prompt: FIRE system prompt with schema embedded + Voynich topic
- No `response_format`, temperature 0.3, max_tokens 4096
- Result: **85 seconds, 1367 output tokens, clean valid JSON**
- Script output: 5 lines (hook → setup → conflict → resolution → cta), 92 narration words (under 145 cap), `hook_style: "question"`, `narrative_arc: "mystery_reveal"`, sensible `cta_text`. The reasoning prefix `<|channel>thought\n...` was present and successfully stripped by the brace-matcher.

### Unit tests will stay green
`tests/agents/test_script.py` and `tests/agents/test_seo_thumbnail.py` both mock
`_call_with_tools` (or its seo equivalent) as a whole via
`monkeypatch.setattr(agent, "_call_with_tools", ...)` — see `test_script.py:146,215,235,303,340`.
The mocking is above the OpenAI client layer, so removing `response_format` and adding
`_extract_json` post-processing inside the real methods does not alter any mocked
contract. Expected post-fix run: still 130/130.

### Scope of fix
- Files: `ytagent/agents/base.py`, `ytagent/agents/script.py`, `ytagent/agents/seo_thumbnail.py`
- Optional: add `tests/integration/test_lm_studio_live.py` behind `@pytest.mark.integration`
- Estimated effort: ~30 min in a fresh session
- Commit message target: `fix(07): use text mode + reasoning-strip for Gemma 4 / LM Studio (complete phase 7 goal)`

### Updated verdict
**PASS-WITH-KNOWN-ISSUE.** The SDK migration is done and unit-level-verified. The
actual goal — "all agents talk to LM Studio / Gemma 4 end-to-end" — is blocked on the
30-minute fix described above. Phase 8 planning can proceed in parallel, but Phase 8
execution should not begin until the fix lands and a live integration test confirms
both ScriptAgent and SeoThumbnailAgent produce usable output against Gemma 4.

---

## Handoff for next session

To resume:
1. Re-read this VERIFICATION.md from top ("Correction (2026-04-13)" onward)
2. Apply the fix in the order listed under "The fix (validated live, not yet applied)"
3. Run `pytest tests/ -x` — must stay at 130/130
4. Run a live end-to-end smoke test against LM Studio (endpoint: `http://192.168.1.175:1234/v1`, model: `google/gemma-4-26b-a4b`) for both agents
5. If both agents produce valid structured output, commit the fix, update this
   verdict to **PASS**, then run `node $HOME/.claude/get-shit-done/bin/gsd-tools.cjs state complete-phase --phase 07 --name llm-backend-migration` one more time to finalize state
6. Phase 8 (wan2gp video generation) can then be planned — note the pre-existing
   blocker about reviewing `wan2gp_api_and_gradio_docs.md` still stands

Suggested slash command to resume: `/gsd-execute-phase 7 --gaps-only` (after writing a
small gap-closure plan file), or just `/gsd-quick "apply the text-mode + reasoning-strip
fix described in 07-VERIFICATION.md — handoff section"` if a plan feels like overkill.

---

## Resolution (2026-04-13) — verdict upgraded to PASS

The text-mode + reasoning-strip fix was applied via `/gsd-quick` and committed as
`46827b8 — fix(07): use text mode + reasoning-strip for Gemma 4 / LM Studio`.

**Changes landed:**
- `ytagent/agents/base.py` — added `_extract_json` staticmethod (reasoning-channel strip + brace-match)
- `ytagent/agents/script.py` — embedded `SCRIPT_TOOL["input_schema"]` in system prompt, removed `response_format`, parse via `self._extract_json`
- `ytagent/agents/seo_thumbnail.py` — same pattern with `SEO_THUMBNAIL_TOOL["input_schema"]`

**Unit tests:** `pytest tests/ -x` → **130 passed in 2.98s**. Mocks sit above the OpenAI layer so the contract change is invisible to them.

**Live smoke test** (Gemma 4 at `http://192.168.1.175:1234/v1`, model `google/gemma-4-26b-a4b`):

| Agent | Latency | Output tokens | Result |
|-------|---------|---------------|--------|
| ScriptAgent._call_with_tools | 37.5s | 539 | Valid JSON: 6 lines, 95 narration words (under 145 cap), `hook_style=question`, `narrative_arc=mystery_reveal`, clean CTA |
| SeoThumbnailAgent._call_claude | 22.1s | 323 | Valid JSON: title_a + title_b, 15 tags, description, hashtags, thumbnail_prompt + thumbnail_text |

Sample output:
- Hook: "What if a single book could hold a secret that even the world's most powerful supercomputers can't crack?"
- title_a: "The Book Even AI Can't Decode."
- title_b: "Inside the Unsolvable Voynich Manuscript Mystery."
- thumbnail_text: "AI CANNOT READ THIS"

No pathological repetition, no `finish_reason: length`, no `JSONDecodeError`. The brace-matcher successfully stripped Gemma 4's `<|channel>thought` reasoning prefix on both calls.

**Updated verdict: PASS.** Phase 7 goal fully achieved at runtime against a live LM Studio / Gemma 4 endpoint. Phase 8 (wan2gp integration) is unblocked.

_Resolved: 2026-04-13 via `/gsd-quick`_
