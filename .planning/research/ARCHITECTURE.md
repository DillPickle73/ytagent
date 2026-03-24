# Architecture Patterns

**Domain:** Autonomous multi-agent YouTube content production pipeline
**Researched:** 2026-03-23

## Recommended Architecture

### High-Level Overview

The system follows a **linear pipeline with feedback loops** pattern -- not a mesh or graph-based agent architecture. Each video flows through a deterministic sequence of stages, with a SQLite-backed state machine as the single source of truth. Agents are stateless workers; all state lives in the database and filesystem.

```
                    +-----------------+
                    | APScheduler     |
                    | (cron triggers) |
                    +-------+---------+
                            |
                    +-------v---------+
                    | Orchestrator    |  <--- Chat Mode (CLI directives)
                    | (state machine) |
                    +-------+---------+
                            |
          +-----------------+------------------+
          |                 |                  |
   +------v------+  +------v-------+  +-------v--------+
   | Periodic     |  | Pipeline     |  | Support        |
   | Jobs         |  | Stages       |  | Infrastructure |
   +------+------+  +------+-------+  +-------+--------+
          |                 |                  |
   - Research (48h)   QUEUED                - SQLite DB
   - Competitor (wk)  SCRIPTED              - Quota Tracker
   - Analytics (48h   PRODUCED              - Config/Env
     post-publish)    THUMBNAILED           - Logging
                      SEO_DONE              - Cost Tracker
                      PENDING_APPROVAL
                      APPROVED
                      PUBLISHED
                      MEASURED
```

### Component Boundaries

| Component | Responsibility | Communicates With | I/O Boundary |
|-----------|---------------|-------------------|--------------|
| **Orchestrator** | State machine transitions, scheduling, chat mode, directive propagation | All agents, DB, scheduler | Reads/writes DB; instantiates agents |
| **BaseAgent** | Claude API calling, retry logic, logging, cost tracking | Anthropic API, filesystem (logs) | Abstract base; no direct DB access |
| **ResearchAgent** | Topic discovery and scoring | yt-dlp, pytrends, DB (published topics) | Reads competitors config; writes `topic_queue.json` |
| **ScriptAgent** | Script generation with diversity enforcement | Claude API, DB (structure_log) | Reads topic queue; writes `scripts/{slug}.json` |
| **ProductionAgent** | Audio + video assembly | Kokoro TTS, MoviePy, fal.ai, Whisper | Reads script JSON; writes `renders/{slug}.mp4` |
| **SEOAgent** | Metadata generation | Claude API, yt-dlp (competitor analysis) | Reads script; writes `metadata/{slug}.json` |
| **ThumbnailAgent** | Thumbnail generation | Claude API, HuggingFace FLUX, Pillow | Reads SEO titles + script; writes `thumbnails/{slug}.png` |
| **ApprovalAgent** | Human review gate | Flask server, YouTube API (Phase 4+) | Reads all artifacts; writes approval decision to DB |
| **CompetitorAnalystAgent** | Weekly competitive intelligence | yt-dlp, Claude API | Reads competitor list; writes `insights/competitor_report.json` |
| **AnalyticsAgent** | Post-publish performance tracking | YouTube API, DB | Reads video IDs; writes metrics to DB + `insights/` |
| **QuotaTracker** | YouTube API budget enforcement | Filesystem (`quota_usage.json`) | Stateless guard -- called before every YT API call |
| **Tools Layer** | External API wrappers with rate limiting | External services | Each tool wraps exactly one external dependency |

### Critical Boundary Rule

Agents do NOT talk to each other directly. All inter-agent communication happens through:
1. **Filesystem artifacts** -- JSON files and media files in `data/`
2. **Database state** -- the `videos` table state column
3. **Orchestrator mediation** -- orchestrator reads output of agent N, passes relevant context to agent N+1

This is the correct pattern for this system. Do not introduce agent-to-agent messaging, event buses, or pub/sub. The pipeline is sequential and deterministic; adding indirection would create debugging nightmares with no benefit.

## Data Flow

### Primary Pipeline (per video)

```
1. Orchestrator picks top topic from topic_queue.json
   |
   v
2. Creates DB row: videos(state=QUEUED)
   |
   v
3. ScriptAgent.run(topic)
   - Reads: topic_queue.json, structure_log (last 5), user_directives.json
   - Writes: data/scripts/{slug}.json
   - DB: state -> SCRIPTED, structure_log INSERT
   |
   v
4. ProductionAgent.run(script)
   - Reads: data/scripts/{slug}.json
   - Calls: Kokoro TTS -> WAV, Whisper -> captions, MoviePy/fal.ai -> clips
   - Writes: data/renders/{slug}.mp4
   - DB: state -> PRODUCED
   |
   v
5. ThumbnailAgent.run(script_summary, titles_hint)
   - Reads: data/scripts/{slug}.json
   - Calls: Claude (prompt gen) -> HuggingFace FLUX -> Pillow
   - Writes: data/thumbnails/{slug}.png
   - DB: state -> THUMBNAILED
   |
   v
6. SEOAgent.run(script, competitor_data)
   - Reads: data/scripts/{slug}.json
   - Calls: yt-dlp (competitor titles), Claude (metadata gen)
   - Writes: data/metadata/{slug}.json
   - DB: state -> SEO_DONE
   |
   v
7. ApprovalAgent.serve(video_package)
   - Reads: render, metadata, thumbnail, script
   - Serves: Flask UI at localhost:5050
   - DB: state -> PENDING_APPROVAL (blocks here)
   |
   v  [Human approves]
8. DB: state -> APPROVED -> PUBLISHED (Phase 4: YouTube upload)
   |
   v  [48 hours later]
9. AnalyticsAgent.measure(video_id)
   - Reads: YouTube API metrics
   - DB: state -> MEASURED, metrics INSERT
```

### Feedback Loops (periodic, not per-video)

```
Research Loop (every 48h):
  ResearchAgent -> topic_queue.json -> feeds into step 1

Competitor Loop (weekly):
  CompetitorAnalystAgent -> competitor_report.json
    -> Orchestrator injects into ScriptAgent system prompt

Performance Loop (after 10 videos):
  AnalyticsAgent -> performance_summary.json
    -> Orchestrator injects into ResearchAgent + ScriptAgent prompts

Directive Loop (on user input):
  Chat Mode -> user_directives.json
    -> Orchestrator injects into affected agents' prompts
```

### Data Artifact Map

| Artifact | Written By | Read By | Format |
|----------|-----------|---------|--------|
| `topic_queue.json` | ResearchAgent | Orchestrator | JSON array of scored topics |
| `scripts/{slug}.json` | ScriptAgent | ProductionAgent, SEOAgent, ThumbnailAgent | JSON: narration, b-roll manifest, metadata |
| `renders/{slug}.mp4` | ProductionAgent | ApprovalAgent | MP4 1080x1920 |
| `metadata/{slug}.json` | SEOAgent | ApprovalAgent, YouTube upload | JSON: titles, description, tags, hashtags |
| `thumbnails/{slug}.png` | ThumbnailAgent | ApprovalAgent, YouTube upload | PNG 1280x720 |
| `user_directives.json` | Chat Mode | Orchestrator -> agents | JSON array with expiry timestamps |
| `competitor_report.json` | CompetitorAnalystAgent | Orchestrator -> ScriptAgent | JSON analysis |
| `performance_summary.json` | AnalyticsAgent | Orchestrator -> ResearchAgent, ScriptAgent | JSON insights |
| `pipeline.db` | All (via Orchestrator) | All (via Orchestrator) | SQLite |
| `quota_usage.json` | QuotaTracker | QuotaTracker | JSON counter + date |
| `api_costs.json` | BaseAgent | Monitoring/reporting | JSON append log |

## Patterns to Follow

### Pattern 1: State Machine with Filesystem Checkpointing

**What:** Every pipeline stage produces a filesystem artifact AND updates DB state. If the process crashes, the orchestrator can resume from the last completed state by checking what artifacts exist.

**When:** Always -- this is the core reliability pattern.

**Why:** Video production is expensive (API calls, TTS processing). You never want to redo work. A video at state=PRODUCED already has its render file; if SEO fails, you retry SEO without re-rendering.

```python
class Orchestrator:
    STATE_TRANSITIONS = {
        'QUEUED': ('SCRIPTED', 'script_agent'),
        'SCRIPTED': ('PRODUCED', 'production_agent'),
        'PRODUCED': ('THUMBNAILED', 'thumbnail_agent'),
        'THUMBNAILED': ('SEO_DONE', 'seo_agent'),
        'SEO_DONE': ('PENDING_APPROVAL', 'approval_agent'),
        'APPROVED': ('PUBLISHED', 'publish'),
        'PUBLISHED': ('MEASURED', 'analytics_agent'),
    }

    def advance(self, video_id: int):
        video = self.db.get_video(video_id)
        next_state, agent_name = self.STATE_TRANSITIONS[video.state]
        agent = self.agents[agent_name]
        try:
            agent.run(video)
            self.db.update_state(video_id, next_state)
        except Exception as e:
            self.db.update_state(video_id, f'FAILED_{video.state}',
                                error=str(e))
            if video.retry_count < 2:
                self.db.increment_retry(video_id)
                self.advance(video_id)  # retry
```

### Pattern 2: Tools Layer as Adapter

**What:** Every external service (yt-dlp, Kokoro, MoviePy, fal.ai, YouTube API, HuggingFace) gets a thin wrapper in `tools/`. Agents never call external libraries directly.

**When:** Always. No exceptions.

**Why:** Testability (mock the tools layer), rate limiting (centralized), error handling (consistent retry logic), and swappability (replace fal.ai with another provider without touching agent code).

```python
# tools/kokoro_tts.py
class KokoroTTS:
    def __init__(self, voice: str = "af_heart"):
        self.voice = voice
        self._check_espeak_ng()  # fail fast if not installed

    def generate(self, text: str, output_path: str) -> str:
        """Generate WAV file. Returns path. Raises TTSError on failure."""
        # All error handling, logging, retries here
        # Agent just calls: self.tts.generate(narration, path)
```

### Pattern 3: Directive Injection via System Prompt Composition

**What:** The orchestrator composes each agent's system prompt dynamically by combining: (1) the agent's base prompt, (2) active user directives tagged for that agent, (3) performance insights (after 10 videos).

**When:** Every agent invocation.

**Why:** This is how the system adapts without code changes. User says "focus on AI regulation" -> directive stored -> research-agent and script-agent receive it in their next system prompt.

```python
class BaseAgent:
    def inject_context(self, directives: list, insights: dict):
        """Compose final system prompt from base + directives + insights."""
        parts = [self.base_system_prompt]
        if directives:
            parts.append("\n## Active Directives\n" +
                        "\n".join(f"- {d['text']}" for d in directives))
        if insights:
            parts.append(f"\n## Performance Insights\n{json.dumps(insights)}")
        self.system_prompt = "\n".join(parts)
```

### Pattern 4: Fail-Forward Pipeline

**What:** A single video failure never blocks the pipeline. Failed videos get marked `FAILED_{STAGE}` and the orchestrator moves to the next video in the queue. Failed videos can be retried later (up to 2 times automatically, then manual).

**When:** Always in the orchestrator loop.

**Why:** External APIs fail. TTS can error. Image generation can timeout. The system must keep producing content on schedule even when individual videos hit problems.

### Pattern 5: One Video at a Time

**What:** The pipeline processes exactly one video through all stages before starting the next. No parallel video processing.

**When:** Always (for Milestone 1 and likely beyond).

**Why:** Simplicity. The pipeline has shared resources (API quotas, filesystem paths, Flask server port). Parallelism adds massive complexity for minimal benefit at 3-4 videos/week.

## Anti-Patterns to Avoid

### Anti-Pattern 1: Agent-to-Agent Communication

**What:** Agents calling each other directly, or agents publishing events that other agents subscribe to.

**Why bad:** Creates hidden coupling, makes debugging impossible ("which agent called which?"), and is completely unnecessary for a linear pipeline. Event-driven architectures shine for unpredictable workflows; this pipeline is entirely predictable.

**Instead:** Orchestrator mediates all agent interactions through DB state and filesystem artifacts.

### Anti-Pattern 2: Storing State in Agent Instances

**What:** Keeping video data, pipeline state, or accumulated context in agent object attributes between runs.

**Why bad:** If the process restarts, all in-memory state is lost. Agents should be stateless workers that read from DB/filesystem and write back.

**Instead:** All state in SQLite + JSON files. Agents are instantiated fresh or treat each `run()` call as independent.

### Anti-Pattern 3: Monolithic Orchestrator

**What:** Putting agent logic, tool calls, and business rules all in `orchestrator.py`.

**Why bad:** The orchestrator becomes a 2000+ line god object that's impossible to test or modify.

**Instead:** Orchestrator is ONLY state machine transitions + scheduling + chat mode. All domain logic lives in agents. All external API interaction lives in tools.

### Anti-Pattern 4: Framework-Mediated LLM Calls

**What:** Using LangChain, CrewAI, AutoGen, or similar agent frameworks to manage Claude API calls.

**Why bad:** These frameworks add abstraction layers that obscure what's happening, make debugging harder, introduce their own bugs, and are often behind on supporting the latest API features. For a pipeline with 5-6 well-defined agent roles, direct Anthropic SDK calls are simpler and more reliable.

**Instead:** Direct `anthropic.Anthropic().messages.create()` calls in BaseAgent. Each agent is a plain Python class with a clear `run()` method.

### Anti-Pattern 5: Polling-Based State Transitions

**What:** Using a loop that repeatedly queries the DB to check if state has changed.

**Why bad:** Wastes resources and adds latency. The orchestrator already knows when a state changes because it triggers the change.

**Instead:** Orchestrator drives transitions directly. The only "wait" is the approval gate (Flask server blocking until user acts), which is intentional.

## Suggested Build Order

The build order is dictated by dependency chains. You cannot test downstream components without upstream ones producing real artifacts.

### Layer 0: Infrastructure (must exist before any agent)

```
config.yaml parser + .env loading
SQLite schema (pipeline.db)
BaseAgent (Claude API wrapper with retry/logging)
QuotaTracker
Logging infrastructure
```

**Rationale:** Every agent and the orchestrator depend on config, DB, and the base agent class. Build and test these first in isolation.

### Layer 1: Research Pipeline (first agent to build)

```
tools/research_tools.py (yt-dlp wrapper + pytrends with fallback)
agents/research_agent.py
Orchestrator skeleton (just enough to trigger research)
```

**Rationale:** Research produces topic_queue.json, which is the input to everything else. Without topics, no other agent can run. This also validates the Claude API integration through BaseAgent.

### Layer 2: Content Production (depends on Layer 1 output)

```
tools/kokoro_tts.py
tools/video_editor.py (MoviePy fallback mode only)
agents/script_agent.py (needs structure_log table from Layer 0)
agents/production_agent.py
```

**Rationale:** Script depends on topic queue. Production depends on script output. TTS and video editor are tools that production_agent calls. Build TTS first (simpler), then video editor, then wire them into the production agent.

**Build order within layer:** kokoro_tts -> video_editor -> script_agent -> production_agent. Script agent is listed before production agent because you want to verify scripts are valid before trying to produce videos from them.

### Layer 3: Polish + Review (depends on Layer 2 artifacts)

```
tools/thumbnail_gen.py (HuggingFace FLUX + Pillow)
agents/thumbnail_agent.py
agents/seo_agent.py
tools/approval_server.py (Flask UI)
agents/approval_agent.py (local-only, no YouTube)
```

**Rationale:** Thumbnail and SEO need the script to exist. Approval needs all artifacts (render, metadata, thumbnail). These three are independent of each other and could theoretically be built in parallel, but thumbnail and SEO are simpler -- build them first to have artifacts ready for the approval UI.

### Layer 4: YouTube Integration (depends on approval flow)

```
setup_youtube_auth.py (OAuth flow)
tools/youtube_api.py (upload, privacy update, token refresh)
Full orchestrator with state machine + scheduling
Chat mode with directive propagation
```

**Rationale:** YouTube integration is the riskiest component (OAuth, quota limits, API errors). By this point you have a fully testable local pipeline. Adding YouTube is purely about the upload/publish step.

### Layer 5: Intelligence + Feedback (depends on published videos)

```
tools/fal_api.py (Kling integration)
agents/analytics_agent.py
agents/competitor_analyst_agent.py
Performance feedback loop
```

**Rationale:** Analytics requires published videos with real YouTube IDs. Competitor analysis is independent but lower priority. fal.ai integration is an enhancement to production, not a prerequisite. The feedback loop requires 10+ published videos to be meaningful.

### Dependency Graph

```
Layer 0: Infrastructure
  |
  v
Layer 1: Research Pipeline
  |
  v
Layer 2: Content Production
  |
  v
Layer 3: Polish + Review
  |
  v
Layer 4: YouTube Integration
  |
  v
Layer 5: Intelligence + Feedback

Cross-cutting dependencies:
- QuotaTracker: needed by Layer 4+
- Directive injection: needed by Layer 4+ (chat mode)
- Performance insights injection: needed by Layer 5
```

## State Management Patterns

### SQLite as State Machine

The `videos.state` column is the authoritative record of where each video is in the pipeline. State transitions follow these rules:

1. **Forward-only in normal flow:** QUEUED -> SCRIPTED -> ... -> MEASURED
2. **Failure branches:** Any state -> FAILED_{state} with error_details
3. **Rejection loops:** PENDING_APPROVAL -> back to QUEUED or SCRIPTED (with feedback)
4. **Retry logic:** FAILED_{state} -> retry same state (max 2 times), then stay failed

**Enforce valid transitions in code.** Do not allow arbitrary state jumps. A simple allowlist:

```python
VALID_TRANSITIONS = {
    'QUEUED': ['SCRIPTED', 'FAILED_QUEUED'],
    'SCRIPTED': ['PRODUCED', 'FAILED_SCRIPTED'],
    'PRODUCED': ['THUMBNAILED', 'FAILED_PRODUCED'],
    'THUMBNAILED': ['SEO_DONE', 'FAILED_THUMBNAILED'],
    'SEO_DONE': ['PENDING_APPROVAL', 'FAILED_SEO_DONE'],
    'PENDING_APPROVAL': ['APPROVED', 'QUEUED', 'SCRIPTED'],  # approve or reject-to-stage
    'APPROVED': ['PUBLISHED', 'FAILED_APPROVED'],
    'PUBLISHED': ['MEASURED', 'FAILED_PUBLISHED'],
}
```

### Filesystem as Checkpoint

Every stage that produces an artifact writes it to disk before updating DB state. This means:

- If process crashes after writing file but before DB update: orchestrator sees old state, re-runs stage, overwrites file (idempotent)
- If process crashes after DB update: orchestrator sees new state, skips to next stage, file already exists

This is crash-safe without transactions or WAL mode (though WAL mode is recommended for SQLite anyway).

### JSON Files as Shared State

Certain data is shared across pipeline runs (not per-video):
- `topic_queue.json` -- refreshed by research agent, consumed by orchestrator
- `user_directives.json` -- written by chat mode, read by orchestrator for injection
- `quota_usage.json` -- read/written by quota tracker

These use a simple read-modify-write pattern. Since only one pipeline runs at a time, there are no concurrency issues.

## Directory Structure

```
ytagent/
  agents/
    __init__.py
    base.py              # BaseAgent class
    research.py
    competitor.py
    script.py
    production.py
    seo.py
    thumbnail.py
    approval.py          # Flask approval UI
    upload.py
    analytics.py
  tools/
    __init__.py
    kokoro_tts.py
    video_editor.py      # MoviePy wrapper
    whisper_captions.py
    fal_video.py
    thumbnail_gen.py     # HuggingFace FLUX + Pillow
    youtube_api.py
    research_tools.py    # yt-dlp + pytrends wrappers
  core/
    __init__.py
    config.py            # Pydantic config models
    database.py          # SQLite wrapper + migrations
    state.py             # State machine definitions + transitions
    orchestrator.py      # APScheduler setup + state machine driver
    quota.py             # YouTube API quota tracker
  prompts/
    research.txt
    script.txt
    seo.txt
    thumbnail.txt
    competitor.txt
  migrations/
    001_initial.sql
    002_analytics.sql
  templates/             # Flask HTML templates
    approval.html
  static/                # Flask static assets
  data/                  # Generated artifacts (gitignored)
    scripts/
    renders/
    thumbnails/
    metadata/
    insights/
  config.yaml
  .env
  requirements.txt
  main.py                # Entry point
```

## Scalability Considerations

| Concern | At 3-4 videos/week | At 10+ videos/week | At multi-channel |
|---------|--------------------|--------------------|-----------------|
| Pipeline throughput | Serial processing, no issue | Still serial, may need longer cycle_hours reduction | Need per-channel DB + config |
| API costs | ~$2-5/week (Claude + fal.ai) | ~$10-15/week | Linear scaling per channel |
| YouTube quota | ~6,400 units/week (4 uploads) | ~16,000 units/week (exceeds daily limit) | Separate OAuth per channel |
| SQLite | More than adequate | More than adequate | One DB per channel, or add channel_id column |
| Disk storage | ~50MB/week (renders) | ~150MB/week | Separate data directories |
| Scheduling | APScheduler in-process | APScheduler in-process | May need process-per-channel |

**The architecture does not need to change until multi-channel.** SQLite, serial processing, and filesystem artifacts handle single-channel at any realistic posting cadence.

## Confidence Assessment

| Area | Confidence | Notes |
|------|------------|-------|
| Pipeline pattern (linear + state machine) | HIGH | Well-established pattern for content pipelines; matches spec exactly |
| Agent boundaries | HIGH | Spec defines clear per-agent responsibilities |
| Build order | HIGH | Driven by obvious dependency chains |
| State management in SQLite | HIGH | Standard pattern; spec provides schema |
| Tools layer separation | HIGH | Standard adapter pattern |
| No-framework approach | MEDIUM | Correct for this use case, but agent frameworks evolve fast; verified this is the spec's explicit design choice |
| Scalability projections | LOW | Based on training data estimates; actual API costs and quota usage need validation |

## Sources

- Project spec: `YTAgent_Prompt_Final.md` (primary architectural source)
- PROJECT.md (constraints and decisions)
- Architecture patterns: pipeline state machine, adapter pattern, and stateless worker patterns are well-documented in software engineering literature
- Confidence note: Web search was unavailable during this research session. Architecture recommendations are based on the detailed spec plus established software patterns. No external sources could be verified.
