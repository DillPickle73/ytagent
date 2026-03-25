---
phase: 02-research-agent
plan: 02
subsystem: research-agent
tags: [research, yt-dlp, pytrends, scoring, dedup, topic-queue]

# Dependency graph
requires:
  - phase: 02-01
    provides: CompetitorConfig, ResearchConfig, AppConfig, topic_history schema with keywords, research_fixture.json
  - phase: 01-infrastructure
    provides: BaseAgent, init_db, load_config, filesystem tools
provides:
  - ResearchAgent class with full scraping/scoring/dedup/queue pipeline
  - All helper functions importable individually for unit testing
  - topic_queue.json written to data/{channel_id}/topic_queue.json
affects: [02-03-tests, 03-script-agent]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "Research helpers at module level: individually importable and testable without instantiating agent"
    - "Fallback chain: pytrends -> yt-dlp search -> YouTube API stub (returns [] when key absent)"
    - "Scoring formula: deterministic weighted sum with log-normalized view_velocity and clamped breakout"
    - "Dedup: keyword set overlap ratio vs topic_history within window_days, threshold configurable"
    - "Mock mode: BaseAgent._mock drives fixture return; ResearchAgent.run() checks self._mock first"

key-files:
  created:
    - ytagent/agents/research.py
  modified:
    - ytagent/agents/__init__.py

key-decisions:
  - "ResearchAgent combined with helpers in single file: cleaner imports, no circular dependency"
  - "score_topic uses log1p normalization for view_velocity to handle outlier channels without distorting low-velocity scores"
  - "fetch_trends logs timestamp on failure (RSCH-06 requirement: all pytrends failures logged with timestamps)"

patterns-established:
  - "Helpers-first pattern: module-level functions, agent class at bottom; enables isolated unit testing"

requirements-completed: [RSCH-01, RSCH-02, RSCH-03, RSCH-04, RSCH-05, RSCH-06]

# Metrics
duration: 5min
completed: 2026-03-25
---

# Phase 02 Plan 02: ResearchAgent Implementation Summary

**ResearchAgent with yt-dlp competitor scraping, pytrends fallback chain, deterministic weighted scoring (0.30/0.25/0.20/0.15/0.10), keyword deduplication against topic_history, and ranked topic_queue.json output**

## Performance

- **Duration:** ~5 min
- **Started:** 2026-03-25T23:03:12Z
- **Completed:** 2026-03-25T23:07:00Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- Created `ytagent/agents/research.py` with 10 module-level helper functions: STOPWORDS, extract_keywords, normalize_channel_url, scrape_channel_videos, compute_view_velocity, fetch_trends, search_youtube_ytdlp, search_youtube_api, score_topic, is_duplicate
- Implemented ResearchAgent class extending BaseAgent with 10-step run() pipeline
- Mock mode returns research_fixture.json and writes topic_queue.json to data/{channel_id}/
- Real mode: scrape competitors -> view velocities -> pytrends with fallback chain -> score -> dedup -> rank -> write
- Exported ResearchAgent from ytagent.agents package
- All 36 existing Phase 1 tests still pass

## Task Commits

1. **Task 1: Implement scraping helpers, fallback chain, and scoring functions** - `8f3e84a` (feat)
2. **Task 2: Implement ResearchAgent class with run() pipeline** - `54e1c65` (feat)

## Files Created/Modified

- `ytagent/agents/research.py` - Full ResearchAgent with all helpers (540+ lines)
- `ytagent/agents/__init__.py` - Added ResearchAgent export

## Decisions Made

- Combined helpers and ResearchAgent class in single file to avoid circular imports (base imports would loop if split)
- Used `log1p` normalization for view_velocity so zero-velocity topics score 0.0 cleanly and high outliers don't push all others to near-zero
- pytrends failure logging includes `datetime.utcnow().isoformat()` timestamp per RSCH-06 requirement

## Deviations from Plan

None - plan executed exactly as written.

## Known Stubs

- `search_youtube_api`: returns [] when YOUTUBE_API_KEY not set — intentional stub for $0 dev mode, wired in Plan 06 (YouTube integration phase)

## Issues Encountered

None.

## User Setup Required

None - mock mode works without any API keys.

## Next Phase Readiness

- Plan 02-03 (tests) can now write unit tests against all helper functions
- Script Agent (Phase 3) can import ResearchAgent and consume topic_queue.json
- No blockers

---
*Phase: 02-research-agent*
*Completed: 2026-03-25*
