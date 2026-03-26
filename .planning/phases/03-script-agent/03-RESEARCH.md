# Phase 3: Script Agent - Research

**Researched:** 2026-03-25
**Domain:** Anthropic SDK tool_use, Claude prompt engineering for structured output, YouTube Shorts script structure, SQLite diversity enforcement
**Confidence:** HIGH

## Summary

Phase 3 builds a ScriptAgent that extends BaseAgent to generate YouTube Shorts scripts with structural diversity enforcement. All architectural decisions are already locked in CONTEXT.md (D-01 through D-15). Research confirms the existing codebase provides all necessary foundation — BaseAgent, ResearchAgent as reference, structure_log table, AppConfig, filesystem tools — and that the Anthropic SDK's tool_use mechanism is the correct approach for forcing structured JSON output.

The primary technical questions are: (1) how to use `tools` parameter correctly in the Anthropic SDK 0.84.0 (installed version), (2) how to implement the self-rejection loop without additional API calls, and (3) how to wire ScriptAgent into the existing orchestrator. Research answers all three with HIGH confidence from direct code inspection of the installed SDK and existing codebase.

**Primary recommendation:** Implement ScriptAgent with a single `call_with_tools()` extension to BaseAgent that accepts a `tools` list and processes `tool_use` content blocks, then build ScriptAgent.generate() around 3 retry attempts with deterministic pre/post checks.

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** Single-shot with tool_use — one Claude API call with a detailed system prompt and tool_use to force structured JSON output. No multi-turn refinement loop.
- **D-02:** FIRE-informed system prompt — the system prompt includes the YouTube FIRE model philosophy (content that spreads from core to adjacent audiences), not just mechanical structural rules. Gives Claude creative direction beyond formula.
- **D-03:** Context injection — each call receives the topic details (title, trend data, score rationale from queue) plus the last 5 hook_style/narrative_arc combos from structure_log. No competitor titles injected.
- **D-04:** Model from config — uses `agents.script_model` from AppConfig (currently `claude-opus-4-5`). No hardcoded model override.
- **D-05:** Line-by-line array structure — script output is a JSON object with a `lines` array where each element has `narration`, `b_roll`, and `section` (hook|setup|conflict|resolution|cta) fields. Tool_use schema enforces this structure.
- **D-06:** Include source context — script JSON includes `topic_title`, `trend_score`, and `source` (pytrends/yt-dlp/competitor) from the topic queue for traceability in the approval UI (Phase 6).
- **D-07:** Free-text B-roll directions — each line gets a free-text string describing the visual. No categorized type tags. Phase 4 interprets these into MoviePy visuals.
- **D-08:** Top-level metadata — JSON includes `topic_slug`, `hook_style`, `narrative_arc`, `word_count`, `cta_text` alongside the `lines` array.
- **D-09:** 4 narrative arcs — `mystery_reveal`, `underdog_rise`, `downfall`, `cause_and_effect`. Combined with 5 hook styles (shocking_stat, question, bold_claim, mini_story, controversy) = 20 unique combinations.
- **D-10:** Sliding window of 5 — never repeat a hook+narrative combo from the last 5 videos (queried from structure_log table). With 20 combos, there are always 15+ valid options.
- **D-11:** Belt and suspenders enforcement — excluded combos are injected into the Claude prompt (creative avoidance) AND validated via post-generation code check on the output JSON (hard guarantee). If code check fails, retry.
- **D-12:** Code heuristics for narrative tension — check for concrete signals: no conflict/contrast words, all neutral declarative statements, no setup-to-payoff structure. Fast, deterministic, no extra API cost.
- **D-13:** 3 retries total — 1 initial generation + 2 retries. Each retry includes the rejection reason in the prompt. After 3 failures, mark video as FAILED_SCRIPT. Matches pipeline retry pattern from Phase 1 D-11.
- **D-14:** Pattern matching for definitions — reject if first narration line matches patterns like "X is...", "X refers to...", "X means...", "The definition of...". Simple regex on the hook line.
- **D-15:** Log all rejections — each rejection is logged to the agent log file with: which rule triggered, the rejected script's hook line, and attempt number. Diagnostic data for tuning prompts over time.

### Claude's Discretion
- Exact system prompt wording and FIRE model integration language
- Tension heuristic implementation details (which conflict/contrast words to check)
- How to extract topic details from the research queue JSON
- Tool_use schema field descriptions and constraints
- Definition pattern regex specifics (beyond the core patterns listed in D-14)

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SCRP-01 | Script agent takes #1 topic from queue and writes a <=60s Short script (<=145 words narration) | Topic queue format known from research_fixture.json. word_count field in output JSON. AppConfig.video.max_narration_words=145. |
| SCRP-02 | Scripts include a 3-5 second pattern-interrupt hook (rotating among 5 styles: shocking_stat, question, bold_claim, mini_story, controversy) | 5 hook_styles locked in D-09. Enforced via tool_use schema + combo exclusion from structure_log. |
| SCRP-03 | Scripts follow a 3-act narrative arc (setup -> conflict -> resolution) with editorial stance | 4 narrative arcs locked in D-09. `section` field on each line enforces structure. System prompt conveys FIRE model editorial stance. |
| SCRP-04 | Scripts include strong CTA in final 5 seconds | `cta_text` top-level field + `section: "cta"` on last line(s). Enforced in tool_use schema. |
| SCRP-05 | Script agent queries last 5 videos' structures from DB and enforces a different combination | SQL query on structure_log. Excluded combos injected into prompt + post-generation code check (D-10, D-11). |
| SCRP-06 | Hook style and narrative structure are logged to structure_log table for diversity tracking | INSERT into structure_log after successful generation. Table already exists in schema.py. |
| SCRP-07 | Script output includes B-roll direction notes for each line, saved to data/scripts/{topic_slug}.json | `b_roll` field on each `lines` element (D-07). File write via Path(f"data/{channel_id}/scripts/{topic_slug}.json"). |
| SCRP-08 | Script agent rejects scripts that start with definitions, reuse recent hook styles, or lack narrative tension | Three rejection rules: regex for definitions (D-14), combo check (D-11), tension heuristic (D-12). 3 retries (D-13). |
</phase_requirements>

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| anthropic | 0.84.0 (installed) | Claude API with tool_use | Already installed, tool_use forces structured JSON output without parsing ambiguity |
| sqlite3 | stdlib | structure_log queries | Already used throughout codebase |
| re | stdlib | Definition pattern rejection | Simple, deterministic, no dependencies |
| pathlib | stdlib | Script file output | Already used in all agents |
| loguru | >=0.7 (installed) | Rejection logging | Already used in BaseAgent |
| pydantic | >=2.0 (installed) | Any new config fields | Project-wide standard |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| json | stdlib | topic_queue.json reading, script JSON writing | Input/output serialization |
| pytest | 9.0.2 (installed) | Tests | All SCRP-* requirements need tests |

### Installation
No new packages needed. All dependencies already in the environment.

## Architecture Patterns

### Recommended Project Structure

New files this phase adds:

```
ytagent/
└── agents/
    ├── script.py                        # ScriptAgent class
    └── fixtures/
        └── script_fixture.json          # Mock fixture for no-API-key mode

tests/
└── agents/
    └── test_script.py                   # All SCRP-* tests
```

No new directories. `data/{channel_id}/scripts/` is already created by `ensure_channel_dirs()` in filesystem.py.

### Pattern 1: tool_use in Anthropic SDK 0.84.0

The installed SDK (0.84.0) uses `tools` parameter on `messages.create()`. Tool input arrives as a `tool_use` content block in the response, not as `.content[0].text`.

**Critical difference from BaseAgent.call():** BaseAgent.call() reads `response.content[0].text`. For tool_use, the input is in `response.content[0].input` (a dict). ScriptAgent needs a separate call method or must handle the content block type check.

```python
# Source: installed SDK + base.py inspection
response = self._client.messages.create(
    model=self.model,
    max_tokens=4096,
    system=system_prompt,
    tools=[script_tool_definition],
    tool_choice={"type": "tool", "name": "generate_script"},
    messages=[{"role": "user", "content": user_message}],
)

# Content is a list — find the tool_use block
for block in response.content:
    if block.type == "tool_use":
        script_data = block.input  # already a dict, no json.loads needed
        break
```

`tool_choice={"type": "tool", "name": "generate_script"}` forces Claude to always call the tool (no text-only fallback). This is the correct pattern for mandatory structured output.

### Pattern 2: ScriptAgent extends BaseAgent

Follow the ResearchAgent pattern exactly. Constructor signature: `__init__(self, conn, config, channel_id)`. Override `name` and `fixture_file` at class level.

```python
class ScriptAgent(BaseAgent):
    name = "script"
    fixture_file = "script_fixture.json"

    def __init__(
        self,
        conn: sqlite3.Connection,
        config: AppConfig,
        channel_id: str = "default",
    ):
        super().__init__(channel_id=channel_id)
        self.conn = conn
        self.config = config
        # Override model from config (D-04)
        if not self._mock:
            self.model = config.agents.script_model
```

### Pattern 3: topic_queue.json consumption

Input is `data/{channel_id}/topic_queue.json`. Take index 0 from `topics` array. The top topic has fields: `title`, `score`, `score_breakdown`, `keywords`, `source`, `competitor_evidence`, `rank`.

```python
queue_path = Path(f"data/{self.channel_id}/topic_queue.json")
queue = json.loads(queue_path.read_text())
top_topic = queue["topics"][0]  # highest ranked

# Fields needed per D-03, D-06, D-08:
topic_title = top_topic["title"]
trend_score = top_topic["score"]
source = top_topic["source"]
score_breakdown = top_topic["score_breakdown"]

# Derive topic_slug from title
topic_slug = re.sub(r'[^a-z0-9]+', '-', topic_title.lower()).strip('-')
```

### Pattern 4: Querying structure_log for recent combos (SCRP-05)

```python
def _get_recent_combos(self, limit: int = 5) -> list[dict]:
    """Return the last N hook+narrative combos used for this channel."""
    rows = self.conn.execute(
        "SELECT hook_style, narrative FROM structure_log "
        "WHERE channel_id = ? "
        "ORDER BY ts DESC LIMIT ?",
        (self.channel_id, limit),
    ).fetchall()
    return [{"hook_style": r["hook_style"], "narrative": r["narrative"]} for r in rows]
```

Returns a list of dicts. Convert to excluded set for prompt injection: format as `"shocking_stat + mystery_reveal"` strings.

### Pattern 5: tool_use schema definition

The tool definition is a dict passed in the `tools` list. Input schema uses JSON Schema format. `enum` constraints enforce the 5 hook styles and 4 narrative arcs at the schema level.

```python
SCRIPT_TOOL = {
    "name": "generate_script",
    "description": "Generate a YouTube Shorts script with structured narration and B-roll notes.",
    "input_schema": {
        "type": "object",
        "required": [
            "topic_slug", "topic_title", "trend_score", "source",
            "hook_style", "narrative_arc", "word_count", "cta_text", "lines"
        ],
        "properties": {
            "topic_slug": {"type": "string"},
            "topic_title": {"type": "string"},
            "trend_score": {"type": "number"},
            "source": {"type": "string"},
            "hook_style": {
                "type": "string",
                "enum": ["shocking_stat", "question", "bold_claim", "mini_story", "controversy"]
            },
            "narrative_arc": {
                "type": "string",
                "enum": ["mystery_reveal", "underdog_rise", "downfall", "cause_and_effect"]
            },
            "word_count": {"type": "integer"},
            "cta_text": {"type": "string"},
            "lines": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["narration", "b_roll", "section"],
                    "properties": {
                        "narration": {"type": "string"},
                        "b_roll": {"type": "string"},
                        "section": {
                            "type": "string",
                            "enum": ["hook", "setup", "conflict", "resolution", "cta"]
                        }
                    }
                }
            }
        }
    }
}
```

### Pattern 6: generate() method with 3-attempt loop (D-13)

```python
def generate(self, video_id: int | None = None) -> dict:
    """Generate a script for the top queued topic. Returns script dict or raises."""
    top_topic = self._read_top_topic()
    recent_combos = self._get_recent_combos()
    excluded = {(c["hook_style"], c["narrative"]) for c in recent_combos}

    last_rejection_reason = None
    for attempt in range(3):  # 1 initial + 2 retries per D-13
        script = self._call_claude(top_topic, excluded, last_rejection_reason)
        ok, reason = self._validate(script, excluded)
        if ok:
            self._save(script, video_id)
            return script
        last_rejection_reason = reason
        logger.warning(
            f"[script] Attempt {attempt+1} rejected — rule={reason} "
            f"hook={script['lines'][0]['narration'][:60]!r}"
        )

    # All 3 attempts failed
    if video_id is not None:
        from ytagent.db.state_machine import PipelineState, advance_state
        advance_state(self.conn, video_id, PipelineState.FAILED_SCRIPT,
                      error=f"Script rejected 3 times: {last_rejection_reason}")
    raise RuntimeError(f"ScriptAgent: 3 generation attempts failed. Last: {last_rejection_reason}")
```

### Pattern 7: Three rejection rules (SCRP-08)

All checks are deterministic, no API calls:

```python
import re

DEFINITION_PATTERNS = re.compile(
    r'^\s*\w[\w\s]* (is|are|refers? to|means?|defined as)\b',
    re.IGNORECASE
)
THE_DEFINITION_PATTERN = re.compile(
    r'^\s*the (definition|meaning) of\b',
    re.IGNORECASE
)

CONTRAST_WORDS = frozenset({
    "but", "however", "yet", "although", "despite", "except", "while",
    "whereas", "until", "unless", "against", "versus", "vs", "shocking",
    "secret", "hidden", "truth", "expose", "caught", "banned", "failed",
    "collapsed", "crisis", "danger", "warning", "never", "only", "worst",
    "biggest", "nobody", "everyone", "suddenly", "overnight",
})

def _validate(self, script: dict, excluded: set) -> tuple[bool, str | None]:
    """Return (ok, rejection_reason). reason is None if valid."""
    lines = script.get("lines", [])
    if not lines:
        return False, "no_lines"

    # Rule 1: Definition hook (D-14)
    hook_narration = lines[0]["narration"]
    if DEFINITION_PATTERNS.search(hook_narration) or THE_DEFINITION_PATTERN.search(hook_narration):
        return False, "definition_hook"

    # Rule 2: Combo reuse (D-11)
    combo = (script.get("hook_style"), script.get("narrative_arc"))
    if combo in excluded:
        return False, "combo_reused"

    # Rule 3: Narrative tension (D-12)
    all_narration = " ".join(l["narration"] for l in lines).lower()
    words = set(all_narration.split())
    if not words & CONTRAST_WORDS:
        return False, "no_tension"

    # Rule 4: Word count (SCRP-01)
    total_words = sum(len(l["narration"].split()) for l in lines)
    if total_words > self.config.video.max_narration_words:
        return False, f"word_count_exceeded:{total_words}"

    return True, None
```

### Pattern 8: Logging structure_log on success (SCRP-06)

```python
def _log_structure(self, script: dict, video_id: int | None) -> None:
    self.conn.execute(
        "INSERT INTO structure_log (channel_id, video_id, hook_style, narrative) "
        "VALUES (?, ?, ?, ?)",
        (self.channel_id, video_id, script["hook_style"], script["narrative_arc"]),
    )
    self.conn.commit()
```

### Pattern 9: Script fixture for mock mode

The fixture must contain a valid script JSON matching the output schema, wrapped in the BaseAgent fixture envelope format (`content` + `usage` keys). However — since tool_use returns `block.input` (a dict), not text, the mock path needs special handling. The fixture should store the script dict directly, and the mock branch bypasses the tool_use extraction entirely.

```json
{
  "content": {},
  "usage": {"input_tokens": 200, "output_tokens": 800},
  "script": {
    "topic_slug": "hidden-cost-of-ai-training",
    "topic_title": "The Hidden Cost of AI Training",
    "trend_score": 0.87,
    "source": "pytrends",
    "hook_style": "shocking_stat",
    "narrative_arc": "mystery_reveal",
    "word_count": 138,
    "cta_text": "Follow for more AI disruption stories",
    "lines": [
      {"narration": "90% of AI companies hide their dirtiest secret.", "b_roll": "Data center exterior, wide shot", "section": "hook"},
      {"narration": "It costs billions just to train one model.", "b_roll": "Server racks, close-up spinning fans", "section": "setup"},
      {"narration": "But that's not even the shocking part.", "b_roll": "Dollar bills burning animation", "section": "conflict"},
      {"narration": "The real cost is the water. 700,000 liters per conversation.", "b_roll": "Drought-cracked earth time-lapse", "section": "resolution"},
      {"narration": "Follow for more AI disruption stories.", "b_roll": "Channel logo fade in", "section": "cta"}
    ]
  }
}
```

The `_load_fixture()` method in mock mode should return the `script` key directly when the agent detects it's in script mode.

**Simpler approach:** Override `_generate_mock()` in ScriptAgent to load from a separate `script_fixture.json` that contains just the script dict (no envelope). The mock branch of `generate()` reads this directly, bypassing `BaseAgent.call()` entirely.

### Pattern 10: Orchestrator wiring

The orchestrator has a stub at `PIPELINE_STAGES[0]` (`QUEUED -> SCRIPTED`). To wire it:

```python
# In orchestrator.py, add import:
from ytagent.agents.script import ScriptAgent

# Replace stub logic for agent_name == "script":
if agent_name == "script":
    agent = ScriptAgent(conn=self.conn, config=self.config, channel_id=ch)
    agent.generate(video_id=video_id)
```

The state advance (`advance_state(self.conn, video_id, to_state)`) remains outside the agent — the orchestrator calls it after `generate()` returns successfully.

### Anti-Patterns to Avoid

- **Parsing JSON from text response:** Never use `json.loads(response.content[0].text)` for tool_use calls — the output is in `block.input`, already a dict.
- **Using BaseAgent.call() for tool_use:** BaseAgent.call() accesses `response.content[0].text` which doesn't exist in tool_use responses. ScriptAgent needs a separate `_call_with_tools()` method.
- **Prompting for JSON without tool_use:** Without `tool_choice`, Claude may generate text around the JSON or refuse to wrap output.
- **Calling Claude 3 times on rejection:** Rejection checks are deterministic (regex, set membership, word check). Each retry is a new generation, not a judge call.
- **Writing script before validation:** Always validate before writing to disk and before logging to structure_log.
- **Hardcoding model:** Always read from `self.config.agents.script_model` per D-04.

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Structured JSON from Claude | Custom parser/regex on text output | tool_use with input_schema | Schema enforces types, enums, required fields at API level |
| Combo uniqueness across videos | In-memory counter | structure_log SQLite query | Survives restarts, per-channel isolation, already built |
| File path construction | String concatenation | Path(f"data/{channel_id}/scripts/{slug}.json") | Already used throughout codebase |
| Channel directory creation | mkdir calls | ensure_channel_dirs() from filesystem.py | Already handles all subdirs including scripts/ |
| State transitions | Direct DB UPDATE | advance_state() from state_machine.py | Enforces valid transitions, logs to audit table |

**Key insight:** The tool_use + SQLite pattern eliminates the two hardest problems (structured output, stateful uniqueness) with zero custom infrastructure.

## Common Pitfalls

### Pitfall 1: tool_use content block type

**What goes wrong:** Code accesses `response.content[0].text` — raises AttributeError because tool_use blocks have `.input` not `.text`, and `.type == "tool_use"` not `"text"`.

**Why it happens:** BaseAgent.call() assumes text response. Script agent is the first in the project to use tool_use.

**How to avoid:** Always iterate `response.content` and check `block.type == "tool_use"` before accessing `block.input`.

**Warning signs:** `AttributeError: 'ToolUseBlock' has no attribute 'text'`

### Pitfall 2: tool_choice not set

**What goes wrong:** Claude returns a text response instead of using the tool, especially when the prompt is ambiguous. The content block is `type="text"`, not `type="tool_use"`.

**Why it happens:** Without `tool_choice={"type": "tool", "name": "generate_script"}`, tool use is optional.

**How to avoid:** Always set `tool_choice` to force the specific tool.

**Warning signs:** Content block is text describing a script, not a tool call.

### Pitfall 3: word_count field vs actual count

**What goes wrong:** Claude-reported `word_count` in the tool output doesn't match the actual word count computed from narration lines.

**Why it happens:** Claude estimates word count; actual count depends on how words are split.

**How to avoid:** Always recompute word count from `sum(len(l["narration"].split()) for l in lines)` during validation. Use computed count in the saved JSON, not Claude's.

### Pitfall 4: Mock mode bypassing tool_use extraction

**What goes wrong:** Mock mode tries to process a fixture through the tool_use extraction path and fails because the fixture doesn't contain a real tool_use block.

**Why it happens:** BaseAgent._load_fixture() returns a dict with `content` and `usage`. The script agent's tool_use parsing code is different from BaseAgent.call().

**How to avoid:** Mock branch in ScriptAgent.generate() reads the fixture directly and returns the script dict without going through the tool_use extraction at all.

### Pitfall 5: structure_log written before validation completes

**What goes wrong:** A script that passes the combo check but fails the tension check gets logged to structure_log, polluting the diversity window.

**Why it happens:** Logging happens inline with saving before all checks run.

**How to avoid:** Only write to structure_log after ALL validation passes. The `_save()` method handles both the file write and the structure_log insert atomically.

### Pitfall 6: Orchestrator not passing video_id to generate()

**What goes wrong:** On 3-failure exhaustion, the agent can't call `advance_state(FAILED_SCRIPT)` because video_id is None.

**Why it happens:** Orchestrator stub didn't pass video_id to agent.

**How to avoid:** Orchestrator must pass `video_id` when calling `agent.generate(video_id=video_id)`.

### Pitfall 7: topic_queue.json missing or empty topics list

**What goes wrong:** `queue["topics"][0]` raises IndexError if research has not been run or returned no results.

**Why it happens:** Development sequence — running pipeline before research.

**How to avoid:** Check `len(topics) > 0` and raise descriptive error: `"No topics in queue. Run research first."`

## Code Examples

### Full tool_use call pattern (verified from SDK inspection)

```python
# Source: anthropic SDK 0.84.0 (installed), base.py pattern adaptation
def _call_with_tools(self, system: str, user_message: str, tools: list) -> dict:
    """Call Claude with tool_use and return the tool input dict."""
    if self._mock:
        return self._load_script_fixture()

    for attempt, delay in enumerate(BACKOFF):
        try:
            response = self._client.messages.create(
                model=self.model,
                max_tokens=self.config.agents.max_tokens,
                system=system,
                tools=tools,
                tool_choice={"type": "tool", "name": tools[0]["name"]},
                messages=[{"role": "user", "content": user_message}],
            )
            self._log_call(response)
            for block in response.content:
                if block.type == "tool_use":
                    return block.input
            raise ValueError("No tool_use block in response")
        except RETRYABLE as e:
            if attempt == len(BACKOFF) - 1:
                raise
            logger.warning(f"[script] Retry {attempt+1} after {delay}s: {e}")
            time.sleep(delay)
```

### Excluded combos formatted for prompt injection

```python
# Format excluded combos for prompt readability
def _format_excluded(self, excluded: set) -> str:
    if not excluded:
        return "None"
    return ", ".join(f"{h}+{n}" for h, n in sorted(excluded))
```

### Script file save

```python
def _save_script(self, script: dict, video_id: int | None) -> Path:
    out_dir = Path(f"data/{self.channel_id}/scripts")
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{script['topic_slug']}.json"
    with open(out_path, "w") as f:
        json.dump(script, f, indent=2)
    logger.info(f"[script] Saved script to {out_path}")
    return out_path
```

## Environment Availability

Step 2.6: No new external dependencies. All required packages are already installed. The `anthropic` SDK (0.84.0) is installed and supports tool_use. No system-level tools needed for this phase.

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| anthropic | Claude API calls | Yes | 0.84.0 | Mock mode (auto-detected) |
| sqlite3 | structure_log queries | Yes | stdlib | None needed |
| pytest | Test suite | Yes | 9.0.2 | None needed |
| Python | Runtime | Yes | 3.10.0 | None needed |

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 9.0.2 |
| Config file | pytest.ini or setup.cfg (existing) |
| Quick run command | `python -m pytest tests/agents/test_script.py -q` |
| Full suite command | `python -m pytest tests/ -q` |

### Phase Requirements to Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SCRP-01 | Word count <= 145 enforced in validation | unit | `pytest tests/agents/test_script.py::test_word_count_rejected -x` | No — Wave 0 |
| SCRP-01 | Top topic read from topic_queue.json | unit | `pytest tests/agents/test_script.py::test_reads_top_topic -x` | No — Wave 0 |
| SCRP-02 | Hook style is one of 5 valid values | unit | `pytest tests/agents/test_script.py::test_hook_style_valid -x` | No — Wave 0 |
| SCRP-03 | Narrative arc is one of 4 valid values | unit | `pytest tests/agents/test_script.py::test_narrative_arc_valid -x` | No — Wave 0 |
| SCRP-04 | CTA line present in script (section=cta) | unit | `pytest tests/agents/test_script.py::test_cta_present -x` | No — Wave 0 |
| SCRP-05 | Combo from last 5 videos is rejected | unit | `pytest tests/agents/test_script.py::test_combo_reuse_rejected -x` | No — Wave 0 |
| SCRP-06 | structure_log written after success | unit | `pytest tests/agents/test_script.py::test_structure_log_written -x` | No — Wave 0 |
| SCRP-07 | Script JSON written to correct path | unit | `pytest tests/agents/test_script.py::test_script_file_written -x` | No — Wave 0 |
| SCRP-08 | Definition hook rejected | unit | `pytest tests/agents/test_script.py::test_definition_rejected -x` | No — Wave 0 |
| SCRP-08 | No-tension script rejected | unit | `pytest tests/agents/test_script.py::test_no_tension_rejected -x` | No — Wave 0 |
| SCRP-08 | After 3 failures, state = FAILED_SCRIPT | unit | `pytest tests/agents/test_script.py::test_three_failures_marks_failed -x` | No — Wave 0 |
| SCRP-08 | Rejection reason logged with attempt number | unit | `pytest tests/agents/test_script.py::test_rejection_logged -x` | No — Wave 0 |
| All | Mock mode returns fixture without API call | unit | `pytest tests/agents/test_script.py::test_mock_mode -x` | No — Wave 0 |
| All | Orchestrator wires script agent at QUEUED->SCRIPTED | integration | `pytest tests/test_orchestrator.py -x` | Yes (modify) |

### Sampling Rate
- **Per task commit:** `python -m pytest tests/agents/test_script.py -q`
- **Per wave merge:** `python -m pytest tests/ -q`
- **Phase gate:** Full suite green (currently 67 tests) before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/agents/test_script.py` — all SCRP-* requirements (new file)
- [ ] `ytagent/agents/fixtures/script_fixture.json` — mock fixture for ScriptAgent
- [ ] `ytagent/agents/script.py` — the ScriptAgent itself

*(No missing framework config or shared fixtures — conftest.py with `conn` and `channel_id` fixtures already covers everything ScriptAgent tests need.)*

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| Prompt for JSON, parse from text | tool_use with input_schema | Anthropic SDK ~0.20+ | No parsing ambiguity, schema-enforced types |
| LangChain structured output | Direct tool_use | Project decision | Less abstraction, more control |
| Single validation judge call | Deterministic code heuristics | D-12 decision | No extra API cost, fully testable |

## Open Questions

1. **Model override in mock mode**
   - What we know: `self.model` is set in `BaseAgent.__init__()` before ScriptAgent can override it
   - What's unclear: Whether setting `self.model = config.agents.script_model` in ScriptAgent.__init__() after `super().__init__()` works correctly when `self._mock = True` (mock mode ignores the model anyway, so it's harmless)
   - Recommendation: Set unconditionally after super().__init__(). In mock mode the model field is never used.

2. **topic_queue.json path when run from different working directories**
   - What we know: ResearchAgent uses `Path(f"data/{self.channel_id}")` as relative path. All Phase 1/2 agents use this pattern.
   - What's unclear: Whether tests that use `tmp_path` need to monkeypatch the path or change cwd
   - Recommendation: Tests should monkeypatch `Path` or write a fixture topic_queue.json to `tmp_path` and patch the read path, following the ResearchAgent test pattern for `_write_queue`.

3. **word_count computation: split() vs tokenizer**
   - What we know: D-01 says <=145 words. `str.split()` is the standard approximation.
   - What's unclear: Whether YouTube's 160 WPM calculation matches Python's `split()` word count for narration text with punctuation.
   - Recommendation: Use `len(narration.split())` consistently throughout — same method for generation prompt instruction and validation check. Document the approximation in the code comment.

## Sources

### Primary (HIGH confidence)
- `ytagent/agents/base.py` — BaseAgent implementation, BACKOFF constants, fixture loading, cost logging
- `ytagent/agents/research.py` — ResearchAgent pattern (constructor, mock mode, file writing)
- `ytagent/db/schema.py` — structure_log table columns verified: hook_style, narrative, video_id, channel_id
- `ytagent/db/state_machine.py` — PipelineState.FAILED_SCRIPT, advance_state() signature
- `ytagent/config/models.py` — AppConfig.agents.script_model, AppConfig.agents.max_tokens, AppConfig.video.max_narration_words
- `ytagent/tools/filesystem.py` — ensure_channel_dirs() creates scripts/ subdir
- `ytagent/orchestrator.py` — PIPELINE_STAGES[0] stub confirmed at QUEUED->SCRIPTED
- `ytagent/agents/fixtures/research_fixture.json` — topic_queue.json format verified
- anthropic SDK 0.84.0 (installed) — tool_use content block type confirmed via version check
- pytest 9.0.2 (installed) — test framework confirmed
- Python 3.10.0 (installed) — runtime confirmed, `X | None` union syntax supported

### Secondary (MEDIUM confidence)
- `.planning/phases/03-script-agent/03-CONTEXT.md` — All D-xx decisions, validated against codebase
- `CLAUDE.md` Technology Stack — Anthropic SDK tool_use support confirmed in installed version

### Tertiary (LOW confidence)
- None. All findings verified directly against installed code and codebase.

## Project Constraints (from CLAUDE.md)

| Constraint | Impact on Phase 3 |
|------------|-------------------|
| Python >=3.10, <3.13 | `X \| None` union syntax is valid (3.10+). No issues. |
| No Visual Studio / native compilation | No new packages with C extensions. Pure Python only. |
| node:sqlite not relevant | This is Python. Use stdlib sqlite3. |
| Unix paths in shell commands | All Path() usage is already cross-platform. |
| anthropic SDK direct calls | No LangChain. ScriptAgent._call_with_tools() calls self._client.messages.create() directly. |
| $0 dev mode | No new paid API calls in dev (mock mode auto-activates). |
| Auto-mock when no API key | ScriptAgent mock branch returns fixture without calling Claude. |
| GSD workflow enforcement | Phase implemented via /gsd:execute-phase. |

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all packages verified installed, no new dependencies needed
- Architecture patterns: HIGH — tool_use API verified in installed SDK, patterns derived from existing codebase
- Pitfalls: HIGH — derived from direct code inspection and known SDK behaviors
- Test map: HIGH — test patterns match exactly what exists in test_research.py and test_base.py

**Research date:** 2026-03-25
**Valid until:** 2026-04-25 (stable dependencies, no fast-moving ecosystem changes)
