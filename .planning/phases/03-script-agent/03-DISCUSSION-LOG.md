# Phase 3: Script Agent - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md -- this log preserves the alternatives considered.

**Date:** 2026-03-25
**Phase:** 03-script-agent
**Areas discussed:** Prompt strategy, Script JSON format, Diversity enforcement, Self-rejection rules

---

## Prompt Strategy

### Q1: How should the Script Agent interact with Claude?

| Option | Description | Selected |
|--------|-------------|----------|
| Single-shot + tool_use | One call with detailed system prompt and tool_use for structured JSON. Simplest, cheapest. | ✓ |
| Two-pass: draft then critique | First call generates draft, second evaluates against SCRP rules. 2x API cost. | |
| Multi-turn refinement loop | Generate, critique, revise loop (up to 3 rounds). 3-6x cost. | |

**User's choice:** Single-shot + tool_use (Recommended)
**Notes:** None

### Q2: Should the system prompt include FIRE model philosophy?

| Option | Description | Selected |
|--------|-------------|----------|
| FIRE-informed | System prompt explains FIRE model for creative direction beyond structural rules. | ✓ |
| Mechanical rules only | Purely structural: word limits, hook styles, arc requirements. | |

**User's choice:** FIRE-informed (Recommended)
**Notes:** Carries forward Phase 2 deferred idea about FIRE model for content creation.

### Q3: What context should be injected into each call?

| Option | Description | Selected |
|--------|-------------|----------|
| Topic + last 5 structures | Topic details from queue plus last 5 hook/narrative combos from structure_log. | ✓ |
| Topic + structures + competitor titles | Also include competitor video titles on same topic. | |
| Minimal: topic only | Just topic slug and basic info. | |

**User's choice:** Topic + last 5 structures (Recommended)
**Notes:** None

### Q4: Model selection?

| Option | Description | Selected |
|--------|-------------|----------|
| Use config default | Use agents.script_model from config (claude-opus-4-5). | ✓ |
| You decide | Claude picks based on cost/quality tradeoff. | |

**User's choice:** Use config default (Recommended)
**Notes:** None

---

## Script JSON Format

### Q1: How should the script JSON structure narration and B-roll?

| Option | Description | Selected |
|--------|-------------|----------|
| Line-by-line array | Each element has narration, b_roll, section fields. Easy for Phase 4 to iterate. | ✓ |
| Section-based grouping | Group by narrative section, each containing multiple lines. | |

**User's choice:** Line-by-line array (Recommended)
**Notes:** User viewed the JSON preview and selected.

### Q2: Should script JSON include topic research context?

| Option | Description | Selected |
|--------|-------------|----------|
| Include source context | Add topic_title, trend_score, source from queue. Useful for approval UI. | ✓ |
| Minimal -- script only | Just script content, no topic metadata. | |
| You decide | Claude picks during implementation. | |

**User's choice:** Include source context (Recommended)
**Notes:** None

### Q3: B-roll direction style?

| Option | Description | Selected |
|--------|-------------|----------|
| Free-text description | Each line gets a free-text B-roll direction string. Most flexible. | ✓ |
| Categorized + description | B-roll includes a type tag plus description. | |
| You decide | Claude picks during implementation. | |

**User's choice:** Free-text description (Recommended)
**Notes:** None

---

## Diversity Enforcement

### Q1: How many narrative arc types?

| Option | Description | Selected |
|--------|-------------|----------|
| 4 arcs | mystery_reveal, underdog_rise, downfall, cause_and_effect. 20 combos with 5 hooks. | ✓ |
| 3 arcs | 15 combos. Simpler but repeats sooner. | |
| 5+ arcs | 25+ combos. More variety but may dilute focus. | |

**User's choice:** 4 arcs (Recommended)
**Notes:** User viewed the combination matrix preview.

### Q2: How to handle combo exhaustion?

| Option | Description | Selected |
|--------|-------------|----------|
| Avoid last 5 only | Sliding window: never repeat from last 5 videos. 15+ valid options always available. | ✓ |
| Weighted random from all unused | Track all historical combos, weight toward least-used. | |
| You decide | Claude picks enforcement algorithm. | |

**User's choice:** Avoid last 5 only (Recommended)
**Notes:** None

### Q3: Where to enforce exclusions?

| Option | Description | Selected |
|--------|-------------|----------|
| Both: prompt + code check | Inject exclusions into prompt AND validate output JSON. Belt and suspenders. | ✓ |
| Prompt-only | Trust Claude to follow exclusion list. | |
| Code check only | Reject and retry if output matches recent combo. | |

**User's choice:** Both: prompt + code check (Recommended)
**Notes:** None

---

## Self-Rejection Rules

### Q1: How to evaluate 'lacks narrative tension'?

| Option | Description | Selected |
|--------|-------------|----------|
| Code heuristics | Check for conflict/contrast words, neutral statements, setup-payoff structure. Fast, deterministic. | ✓ |
| Claude self-evaluation | Second API call to rate tension 1-10. More nuanced but doubles cost. | |
| Prompt-only prevention | Emphasize tension in system prompt, no post-check. | |

**User's choice:** Code heuristics (Recommended)
**Notes:** None

### Q2: How many retries?

| Option | Description | Selected |
|--------|-------------|----------|
| 3 retries | 1 initial + 2 retries. Matches Phase 1 pipeline retry pattern. | ✓ |
| 2 retries | 1 initial + 1 retry. More aggressive failure. | |
| 5 retries | 1 initial + 4 retries. More generous. | |

**User's choice:** 3 retries (Recommended)
**Notes:** None

### Q3: What counts as 'starts with a definition'?

| Option | Description | Selected |
|--------|-------------|----------|
| Pattern matching | Reject if first line matches "X is...", "X refers to...", "X means...", "The definition of...". | ✓ |
| Broader check | Also reject "In the world of...", "When it comes to...", "Let me explain...". | |
| You decide | Claude defines patterns during implementation. | |

**User's choice:** Pattern matching (Recommended)
**Notes:** None

### Q4: Log rejection reasons?

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, log rejections | Log each rejection: rule triggered, rejected hook line, attempt number. | ✓ |
| No, retry silently | Only record final success or FAILED_SCRIPT state. | |

**User's choice:** Yes, log rejections (Recommended)
**Notes:** None

---

## Claude's Discretion

- Exact system prompt wording and FIRE model integration language
- Tension heuristic implementation details
- Topic detail extraction from research queue JSON
- Tool_use schema field descriptions and constraints
- Definition pattern regex specifics

## Deferred Ideas

None -- discussion stayed within phase scope.
