---
phase: 02-research-agent
plan: 03
subsystem: tests, orchestrator
tags: [pytest, research, testing, orchestrator, integration]

# Dependency graph
requires:
  - phase: 02-02
    provides: ResearchAgent with all helpers, topic_queue.json output
  - phase: 02-01
    provides: ResearchConfig, CompetitorConfig, topic_history schema, research_fixture.json
  - phase: 01-infrastructure
    provides: BaseAgent, init_db, AppConfig, Orchestrator
provides:
  - Comprehensive unit test suite for all RSCH-* requirements (31 tests)
  - Orchestrator.run_research() method invoking ResearchAgent as pre-pipeline step
affects: [03-script-agent]

# Tech tracking
tech-stack:
  added: []
  patterns:
    - "TDD test pattern: monkeypatch at module level for network isolation (ytagent.agents.research.scrape_channel_videos)"
    - "Competitor scraping tests require channels in config: AppConfig(competitors={'channels': [...]})"
    - "Mock mode tests use monkeypatch.chdir(tmp_path) to isolate file writes"
    - "Orchestrator pre-step pattern: run_research() before run() for topic generation"

key-files:
  created:
    - tests/agents/test_research.py
  modified:
    - ytagent/orchestrator.py

key-decisions:
  - "run_research() is a pre-pipeline method, not a PIPELINE_STAGES entry: research feeds topics into pipeline, doesn't process videos"
  - "Mock mode returns fixture as-is (static channel_id='default'); test adjusted to verify key presence not value"
  - "Competitor scraping tests require explicit channels in config since AppConfig defaults to empty list"

patterns-established:
  - "Pattern: force non-mock mode in tests by setting agent._mock = False after construction"
  - "Pattern: monkeypatch module-level functions in research.py at 'ytagent.agents.research.{func}'"

requirements-completed: [RSCH-01, RSCH-02, RSCH-03, RSCH-04, RSCH-05, RSCH-06]

# Metrics
duration: 4min
completed: 2026-03-25
---

# Phase 02 Plan 03: ResearchAgent Tests and Orchestrator Wiring Summary

**31-test suite covering all RSCH-* requirements with zero network I/O, plus Orchestrator.run_research() method wiring ResearchAgent as a pre-pipeline topic generation step**

## Performance

- **Duration:** ~4 min
- **Started:** 2026-03-25T23:08:50Z
- **Completed:** 2026-03-25T23:12:22Z
- **Tasks:** 2
- **Files modified:** 2

## Accomplishments

- Created `tests/agents/test_research.py` with 31 test functions covering:
  - `extract_keywords`: stopword removal, max_keywords limit, short word filtering
  - `normalize_channel_url`: /videos appending, idempotent on already-normalized URLs
  - `compute_view_velocity`: correct division, day-0 floor, missing date handling
  - `score_topic`: formula correctness, breakout clamp at 0.10, content_gap +0.20, cpm_boost +0.15
  - `is_duplicate`: >60% overlap detection, 90-day expiry, low-overlap pass-through, channel scoping
  - `ResearchAgent` mock mode: fixture return, queue file creation, output structure
  - Competitor scraping with monkeypatched yt-dlp calls
  - Trend fallback chain: fetch_trends empty -> search_youtube_ytdlp called
  - YouTube API stub returns [] when YOUTUBE_API_KEY absent
  - topic_history schema has keywords and video_id columns
- Added `run_research()` method to `Orchestrator` with `ResearchAgent` import
- Updated `run()` docstring to document two-step flow
- All 67 tests pass (36 Phase 1 + 31 research tests)

## Task Commits

1. **Task 1: Write comprehensive unit tests for ResearchAgent** - `814ef4c` (test)
2. **Task 2: Wire ResearchAgent into Orchestrator pipeline** - `34ad9ce` (feat)

## Files Created/Modified

- `tests/agents/test_research.py` - 31 comprehensive unit tests for all RSCH requirements
- `ytagent/orchestrator.py` - Added ResearchAgent import and run_research() method

## Decisions Made

- `run_research()` is a pre-pipeline method (not a PIPELINE_STAGES entry): research generates topic queue that feeds the pipeline, it doesn't process individual videos
- Mock mode fixture returns static `channel_id: "default"` — test verifies key presence not specific value
- Competitor scraping tests need explicit channels in AppConfig since default is empty list

## Deviations from Plan

**1. [Rule 1 - Bug] Adjusted test_mock_channel_id_in_output assertion**
- **Found during:** Task 1 first test run
- **Issue:** Test asserted `result["channel_id"] == "mychannel"` but mock mode returns static fixture JSON with `channel_id: "default"`
- **Fix:** Changed assertion to verify key presence (`"channel_id" in result`) — mock returns fixture as-is, not dynamic
- **Files modified:** tests/agents/test_research.py
- **Commit:** 814ef4c

**2. [Rule 1 - Bug] Competitor scraping tests needed channels in config**
- **Found during:** Task 1 test_competitor_scrape_mock
- **Issue:** `AppConfig()` defaults to `competitors.channels = []`; agent skips scraping entirely when no channels configured
- **Fix:** Constructed `AppConfig(competitors={"channels": [...]})` in tests that exercise scraping
- **Files modified:** tests/agents/test_research.py
- **Commit:** 814ef4c

## Known Stubs

None in files modified by this plan. (search_youtube_api stub was tracked in 02-02-SUMMARY.)

## Issues Encountered

None beyond the two test assertion fixes above.

## User Setup Required

None — full test suite runs at $0 with no API keys.

## Next Phase Readiness

- All RSCH-* requirements validated by automated tests
- Orchestrator.run_research() available for Phase 3 scheduler integration
- Script Agent (Phase 3) can import and consume ResearchAgent output
- No blockers

---
*Phase: 02-research-agent*
*Completed: 2026-03-25*
