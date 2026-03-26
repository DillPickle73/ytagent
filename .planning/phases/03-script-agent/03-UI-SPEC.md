---
phase: 3
slug: script-agent
status: draft
shadcn_initialized: false
preset: none
created: 2026-03-25
---

# Phase 3 — UI Design Contract

> Visual and interaction contract for Phase 3: Script Agent.
> This phase has no browser-rendered UI. The design contract governs CLI output, log formatting, and the structured JSON output contract that downstream phases (Phase 4 video assembly, Phase 6 approval UI) consume.

---

## Design System

| Property | Value |
|----------|-------|
| Tool | none |
| Preset | not applicable |
| Component library | none — Python CLI phase |
| Icon library | none |
| Font | monospace (terminal default) |

**Rationale:** Phase 3 is a Python backend agent. No web framework, no component library. The only visual surface is terminal output via `loguru` + `rich` (both installed). The shadcn gate does not apply. Registry safety gate is not applicable.

---

## Spacing Scale

Not applicable to terminal output. No pixel-based layout.

Exceptions: n/a — CLI phase only.

---

## Typography

Not applicable. Terminal output is monospace at system default size.

---

## Color

Not applicable as CSS. Terminal color is handled by `loguru` level coloring (auto) and `rich` markup where used.

| Level | Display Color | Usage |
|-------|--------------|-------|
| INFO | green | Successful generation, file saved, structure_log written |
| WARNING | yellow | Rejection event (rule triggered, attempt number) |
| ERROR | red | All 3 attempts exhausted, FAILED_SCRIPT state entered |
| DEBUG | dim | Claude API call details (model, tokens, cost) |

No custom color overrides. Use loguru default level colors throughout.

---

## Copywriting Contract

These are the exact log messages and CLI strings the executor must use. Consistency matters for grep-ability and future log parsing.

| Element | Copy |
|---------|------|
| Script saved confirmation | `[script] Saved script to data/{channel_id}/scripts/{topic_slug}.json` |
| Rejection log (per attempt) | `[script] Attempt {N} rejected — rule={rule_name} hook={first_60_chars_of_hook!r}` |
| Structure log confirmation | `[script] Logged structure: hook={hook_style} arc={narrative_arc} video_id={id}` |
| All attempts exhausted | `[script] 3 generation attempts failed. Last rejection: {rule_name}` |
| No topics in queue error | `[script] No topics in queue. Run research first.` |
| Mock mode notice | `[script] Mock mode — returning fixture script (no API key)` |
| Word count exceeded | `[script] Attempt {N} rejected — rule=word_count_exceeded:{actual_count} hook=...` |

**Rule name vocabulary** (used in rejection log, must be exact strings for test assertions):
- `definition_hook` — first narration line matches definition pattern
- `combo_reused` — hook+narrative combo appeared in last 5 structure_log rows
- `no_tension` — no contrast/conflict words found in full narration text
- `word_count_exceeded:{N}` — narration word count exceeds 145 (N = actual count)
- `no_lines` — lines array empty or missing

**Empty state:** When `topic_queue.json` does not exist or `topics` array is empty, raise with message: `"No topics in queue. Run research first."` Do not silently return None.

**Error state (FAILED_SCRIPT):** After 3 failures, `advance_state()` is called with `error=f"Script rejected 3 times: {last_rejection_reason}"`. This string is stored in the `videos` table `error` column and will surface in the Phase 6 approval UI. Keep it human-readable.

**No destructive actions** in Phase 3. No prompts, confirmations, or user interaction required.

---

## JSON Output Contract

The script JSON written to `data/{channel_id}/scripts/{topic_slug}.json` is a UI artifact — it is the primary input to Phase 6 approval UI (APPR-02 requirement: "script text" must be displayable). The schema is locked in CONTEXT.md D-05 through D-08.

### Top-level fields

| Field | Type | Constraint | Source |
|-------|------|-----------|--------|
| `topic_slug` | string | kebab-case, derived from title | Computed |
| `topic_title` | string | from topic_queue.json | Pass-through |
| `trend_score` | number | 0.0–10.0 | Pass-through |
| `source` | string | `pytrends` / `yt-dlp` / `competitor` | Pass-through |
| `hook_style` | string | enum: shocking_stat, question, bold_claim, mini_story, controversy | Claude tool_use |
| `narrative_arc` | string | enum: mystery_reveal, underdog_rise, downfall, cause_and_effect | Claude tool_use |
| `word_count` | integer | recomputed from lines, not Claude's estimate | Computed |
| `cta_text` | string | free text, matches last line narration | Claude tool_use |
| `lines` | array | min 4 elements, must contain hook + cta sections | Claude tool_use |

### Per-line fields

| Field | Type | Constraint |
|-------|------|-----------|
| `narration` | string | non-empty |
| `b_roll` | string | free text, non-empty |
| `section` | string | enum: hook, setup, conflict, resolution, cta |

### Validation rules (must all pass before file write)

1. `lines[0].section == "hook"`
2. At least one line with `section == "cta"`
3. `sum(len(l["narration"].split()) for l in lines) <= 145`
4. `hook_style` not in excluded combo set
5. `lines[0].narration` does not match definition regex
6. Full narration contains at least one word from CONTRAST_WORDS set

---

## Registry Safety

| Registry | Blocks Used | Safety Gate |
|----------|-------------|-------------|
| n/a — Python phase | none | not applicable |

---

## Checker Sign-Off

- [ ] Dimension 1 Copywriting: PASS
- [ ] Dimension 2 Visuals: PASS
- [ ] Dimension 3 Color: PASS
- [ ] Dimension 4 Typography: PASS
- [ ] Dimension 5 Spacing: PASS
- [ ] Dimension 6 Registry Safety: PASS

**Approval:** pending

---

## Pre-Population Sources

| Source | Decisions Used |
|--------|---------------|
| CONTEXT.md | D-05 (line structure), D-06 (source context), D-07 (b_roll free text), D-08 (top-level metadata), D-09 (enum values), D-12 (tension heuristic), D-13 (retry count), D-14 (definition patterns), D-15 (rejection logging) |
| RESEARCH.md | Pattern 7 (rule names), Pattern 6 (generate loop), Pattern 9 (fixture format), log message format |
| REQUIREMENTS.md | SCRP-01 (145 words), SCRP-02 (5 hook styles), SCRP-04 (CTA), SCRP-06 (structure_log), SCRP-07 (file path), SCRP-08 (rejection rules) |
| components.json | no — Python backend phase |
| User input | 0 — all fields pre-populated from upstream artifacts |
