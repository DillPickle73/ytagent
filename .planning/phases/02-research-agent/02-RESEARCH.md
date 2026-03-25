# Phase 2: Research Agent - Research

**Researched:** 2026-03-24
**Domain:** YouTube competitor scraping, Google Trends, topic scoring, SQLite deduplication
**Confidence:** MEDIUM (yt-dlp API verified via docs; pytrends reliability independently confirmed as poor)

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

- **D-01:** Competitor channels defined as a seed list in `config.yaml` under a `competitors` section. User provides 5-15 channel URLs/handles. No dynamic discovery.
- **D-02:** "Top 20 videos" means top 20 across ALL seed channels combined, ranked by view velocity (views / days since publish). Not per-channel.
- **D-03:** Time window for competitor videos: last 30 days.
- **D-04:** Metadata extracted per video: title, view count, publish date. No tags, descriptions, or engagement metrics beyond views.
- **D-05:** Breakout score computed for each video — compare video's view velocity against that channel's recent average. Videos significantly above average (2-3x) indicate topics breaking out of core audience into adjacent niches. Informed by the YouTube FIRE model.
- **D-06:** Fail fast on pytrends — single attempt with short timeout (~10s). If it fails or returns empty, immediately fall to yt-dlp search. Log all failures per RSCH-06.
- **D-07:** yt-dlp search queries derived from competitor video titles (keyword extraction from already-scraped data). Self-reinforcing: no extra config needed.
- **D-08:** YouTube API `search.list` is the third fallback — stub the interface in M1 (returns empty when no credentials), lights up automatically when user adds YouTube API keys to `.env`.
- **D-09:** Claude-designed deterministic weighted formula. Factors: trend velocity, competitor view count, content gap, CPM-friendly keywords, breakout score. Weights baked into code, not user-configurable.
- **D-10:** Content gap = topic is trending (pytrends/yt-dlp) but NO competitor in the seed list published on it in the last 30 days. Simple presence/absence check.
- **D-11:** CPM-friendly keywords assessed via a keyword category list in `config.yaml` (e.g., finance, investing, AI, technology, business). Topics containing these keywords get a CPM boost in scoring.
- **D-12:** Keyword overlap deduplication — extract key terms from each topic, filter if new topic shares >60% of key terms with a published topic. Zero cost, no embeddings.
- **D-13:** 90-day expiry window on deduplication. Topics covered more than 90 days ago can be revisited if trending again.
- **D-14:** Published topics tracked in SQLite `topic_history` table (with topic keywords, publish date, video_id), NOT in a flat JSON file.

### Claude's Discretion

- Exact scoring formula weights (relative importance of each factor)
- Keyword extraction algorithm for dedup matching
- yt-dlp search query construction from competitor titles
- Breakout score threshold (what multiplier above channel average counts as "breakout")

### Deferred Ideas (OUT OF SCOPE)

- FIRE model for content creation — belongs in Phase 3 (Script Agent) and Phase 5 (SEO/Thumbnails)
- YouTube API search.list full implementation — stubbed in M1, full implementation in M2
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| RSCH-01 | Research agent uses yt-dlp to pull metadata from top 20 competitor videos in niche | yt-dlp Python API: `extract_info` with `skip_download=True`, channel URL + `/videos` suffix, `playlistend` option |
| RSCH-02 | Research agent uses pytrends for trending queries with fallback chain (yt-dlp search → YouTube API search.list as last resort) | pytrends `TrendReq` + `interest_over_time`; `ytsearchN:query` yt-dlp prefix for search fallback; YouTube API stub pattern from Phase 1 |
| RSCH-03 | Topics are scored on trend velocity, competitor view count, content gap, and CPM-friendly keywords | Deterministic formula; view_velocity = view_count / days_since_publish; content_gap = presence/absence check; CPM boost via keyword list |
| RSCH-04 | Research agent cross-references against published_topics.json to avoid repeating covered topics | D-14 overrides RSCH-04 wording: use SQLite `topic_history` table (already exists in schema.py), NOT a JSON file |
| RSCH-05 | Research agent outputs ranked topic queue (top 10) to data/topic_queue.json | `filesystem.py` pattern; output path is `data/{channel_id}/topic_queue.json` per D-02 success criteria |
| RSCH-06 | All pytrends failures are logged to data/logs/research.log with timestamps | BaseAgent log sink at `data/{channel_id}/logs/research.log`; loguru structured logging already wired |
</phase_requirements>

---

## Summary

Phase 2 builds a ResearchAgent that extends BaseAgent and orchestrates three data sources: yt-dlp for competitor metadata, pytrends for trend signals (with yt-dlp search as fallback), and a YouTube API stub as third fallback. The agent scores and deduplicates topics, then writes a ranked top-10 queue to `data/{channel_id}/topic_queue.json`.

**Critical finding:** pytrends was archived by its maintainers on April 17, 2025 and is read-only. It still works (4.9.2 is current on PyPI) but is fragile — Google blocks automated requests and the library will not be maintained going forward. The fallback chain (D-06, D-07) is therefore load-bearing, not optional. The plan must treat pytrends as a best-effort first attempt, not a reliable data source.

**Critical finding:** yt-dlp's `extract_flat: 'in_playlist'` mode does NOT reliably return `view_count` for channel videos. The safe approach is to use `skip_download=True` (without `extract_flat`) for full metadata per video, or to fetch a flat list of video IDs then extract each individually. For a 30-day window across 5-15 channels, the volume is manageable without flat mode.

**Primary recommendation:** Use `yt_dlp.YoutubeDL({'skip_download': True, 'quiet': True})` with `extract_info(channel_url + '/videos', download=False)` for competitor scraping. Wrap pytrends in a try/except with a 10-second timeout; on any failure log and fall through to `ytsearch{N}:{query}` yt-dlp search.

---

## Standard Stack

### Core (all already in requirements.txt — no new installs needed)

| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| yt-dlp | 2026.3.17 (latest) | Competitor channel scraping + search fallback | Actively maintained; Python API via `yt_dlp.YoutubeDL`; handles auth, rate limits, anti-bot |
| pytrends | 4.9.2 (latest, archived) | Google Trends trend discovery | Only free option; archived but functional; fallback chain covers failure |
| sqlite3 | stdlib | `topic_history` deduplication, topic keywords | Already in schema.py; 90-day filter is a simple SQL WHERE |
| pydantic | 2.12.5 | Config validation for `competitors` + `research` sections | Already used project-wide |
| loguru | 0.7.3 | Failure logging per RSCH-06 | Already wired via BaseAgent |

### Supporting

| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| google-api-python-client | 2.192.0 | YouTube Data API search.list | Third fallback; stubbed in M1, auto-activates when `YOUTUBE_API_KEY` set in `.env` |
| python-dotenv | 1.2.1 | Read `YOUTUBE_API_KEY` from `.env` | Already used project-wide |

**Version verification (confirmed from PyPI registry 2026-03-24):**
- yt-dlp: 2026.3.17 (released 2026-03-17)
- pytrends: 4.9.2 (last release, archived 2025-04-17)
- All others already installed and confirmed above

**No new installs required.** Both yt-dlp and pytrends are already in `requirements.txt`. They are NOT currently installed in the dev Python 3.10.0 environment — `pip install -r requirements.txt` must be run before testing.

---

## Architecture Patterns

### Recommended Project Structure (additions to existing layout)

```
ytagent/
├── agents/
│   ├── base.py                    # unchanged
│   ├── research.py                # NEW: ResearchAgent
│   └── fixtures/
│       ├── base_fixture.json      # existing
│       └── research_fixture.json  # NEW: mock data for dev mode
├── config/
│   └── models.py                  # EXTEND: add CompetitorConfig, ResearchConfig
└── db/
    └── schema.py                  # topic_history table already exists

data/{channel_id}/
└── topic_queue.json               # NEW: output file

config.yaml                        # EXTEND: competitors + research sections

tests/agents/
└── test_research.py               # NEW: unit + integration tests
```

### Pattern 1: Extending BaseAgent

ResearchAgent does NOT call Claude — it scrapes external data. It extends BaseAgent for logging, channel_id isolation, and mock mode, but overrides `run()` rather than using `call()`.

```python
# ytagent/agents/research.py
class ResearchAgent(BaseAgent):
    name = "research"
    fixture_file = "research_fixture.json"

    def __init__(self, conn: sqlite3.Connection, config: AppConfig, channel_id: str = "default"):
        super().__init__(channel_id=channel_id)
        self.conn = conn
        self.config = config

    def run(self) -> list[dict]:
        """Return ranked top-10 topic list and write to topic_queue.json."""
        if self._mock:
            return self._load_fixture()["topics"]
        # ... real scraping pipeline
```

### Pattern 2: yt-dlp Channel Scraping

Use `skip_download=True` (NOT `extract_flat`) to ensure `view_count` is available. Channel URL format for the videos tab: `https://www.youtube.com/@handle/videos` or `https://www.youtube.com/channel/{id}/videos`.

```python
# Source: yt-dlp docs + verified via GitHub issue #13879
import yt_dlp
from datetime import datetime, timedelta

def scrape_channel_videos(channel_url: str, days: int = 30) -> list[dict]:
    """Fetch recent video metadata from a channel."""
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'ignoreerrors': True,
        'extract_flat': False,          # MUST be False to get view_count
        'playlistend': 50,              # Fetch extra buffer; filter by date after
    }
    cutoff = datetime.utcnow() - timedelta(days=days)
    videos = []
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(channel_url, download=False)
        if not info:
            return []
        entries = info.get('entries', [])
        for entry in entries:
            if not entry:
                continue
            upload_raw = entry.get('upload_date', '')      # 'YYYYMMDD'
            if upload_raw:
                upload_dt = datetime.strptime(upload_raw, '%Y%m%d')
                if upload_dt < cutoff:
                    continue
            videos.append({
                'title': entry.get('title', ''),
                'view_count': entry.get('view_count', 0) or 0,
                'upload_date': upload_raw,
                'video_id': entry.get('id', ''),
                'channel': entry.get('uploader', ''),
            })
    return videos
```

**Note on view_count for Shorts:** As of March 2025, yt-dlp returns "engaged views" for Shorts (lower than displayed on YouTube). This is a known upstream issue (#13122, PR open). For velocity scoring, use the yt-dlp value consistently — relative comparisons remain valid.

### Pattern 3: pytrends with Fail-Fast

```python
# Source: pytrends README + GitHub (archived 2025-04-17)
import signal
from pytrends.request import TrendReq

def fetch_trends(keywords: list[str], timeout_s: int = 10) -> list[str]:
    """Attempt pytrends fetch. Returns keyword list sorted by recent interest, or []."""
    try:
        pytrends = TrendReq(hl='en-US', tz=360, timeout=(timeout_s, timeout_s))
        pytrends.build_payload(keywords[:5], timeframe='today 1-m')  # max 5 kws
        df = pytrends.interest_over_time()
        if df.empty:
            return []
        return df.drop(columns=['isPartial']).mean().sort_values(ascending=False).index.tolist()
    except Exception as e:
        logger.warning(f"[research] pytrends failed: {e}")
        return []
```

### Pattern 4: yt-dlp Search Fallback

```python
# Source: yt-dlp documentation (ytsearchN: prefix)
def search_youtube(query: str, max_results: int = 10) -> list[dict]:
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'ignoreerrors': True,
    }
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(f'ytsearch{max_results}:{query}', download=False)
        if not info:
            return []
        return [
            {
                'title': e.get('title', ''),
                'view_count': e.get('view_count', 0) or 0,
                'upload_date': e.get('upload_date', ''),
            }
            for e in info.get('entries', []) if e
        ]
```

### Pattern 5: Deduplication via SQLite

The `topic_history` table already exists in `schema.py`. It needs `keywords` column added for overlap checking (D-12). The 90-day window is a SQL filter (D-13).

```python
# topic_history schema extension needed:
# ALTER TABLE topic_history ADD COLUMN keywords TEXT;
# (or redefine in schema.py for fresh installs — preferred)

def is_duplicate(conn, topic_keywords: list[str], channel_id: str, overlap_threshold: float = 0.6) -> bool:
    cutoff = (datetime.utcnow() - timedelta(days=90)).strftime('%Y-%m-%d')
    rows = conn.execute(
        "SELECT keywords FROM topic_history WHERE channel_id=? AND published_at >= ?",
        (channel_id, cutoff)
    ).fetchall()
    topic_set = set(topic_keywords)
    for row in rows:
        existing = set(json.loads(row['keywords'] or '[]'))
        if len(topic_set & existing) / max(len(topic_set), 1) > overlap_threshold:
            return True
    return False
```

### Pattern 6: Config Extension

```yaml
# config.yaml additions
competitors:
  channels:
    - "https://www.youtube.com/@ExampleChannel"
    # 5-15 entries per D-01

research:
  time_window_days: 30
  top_n: 10
  cpm_keywords:
    - finance
    - investing
    - AI
    - technology
    - business
  dedup_window_days: 90
  dedup_overlap_threshold: 0.60
  pytrends_timeout_s: 10
```

```python
# ytagent/config/models.py additions
class CompetitorConfig(BaseModel):
    channels: list[str] = []

class ResearchConfig(BaseModel):
    time_window_days: int = 30
    top_n: int = 10
    cpm_keywords: list[str] = []
    dedup_window_days: int = 90
    dedup_overlap_threshold: float = 0.60
    pytrends_timeout_s: int = 10

class AppConfig(BaseModel):
    # ... existing fields ...
    competitors: CompetitorConfig = CompetitorConfig()
    research: ResearchConfig = ResearchConfig()
```

### Pattern 7: topic_queue.json Output Schema

```json
{
  "channel_id": "default",
  "generated_at": "2026-03-24T10:00:00Z",
  "topics": [
    {
      "rank": 1,
      "title": "Topic Display Name",
      "score": 0.87,
      "score_breakdown": {
        "trend_velocity": 0.30,
        "competitor_view_count": 0.20,
        "content_gap": 0.20,
        "cpm_boost": 0.10,
        "breakout_score": 0.07
      },
      "keywords": ["keyword1", "keyword2"],
      "source": "pytrends|ytdlp_search|competitor",
      "competitor_evidence": [
        {"title": "Competitor Video Title", "view_velocity": 1234.5, "channel": "@Channel"}
      ]
    }
  ]
}
```

### Anti-Patterns to Avoid

- **Using `extract_flat: True` for channel scraping:** Does not reliably return `view_count`. Use `skip_download=True` without `extract_flat` instead.
- **Relying on pytrends as primary:** It fails silently or raises HTTP 429. Always log failures and fall through.
- **Channel URL without `/videos` suffix:** Using `https://youtube.com/@handle` may redirect to the channel home tab, not the videos listing. Append `/videos` or use the full playlist URL.
- **Storing dedup history in flat JSON:** D-14 explicitly overrides RSCH-04's reference to `published_topics.json`. Use the SQLite `topic_history` table only.
- **Keywords as a config-only list:** The `topic_history` table needs a `keywords` TEXT column (JSON-serialized list) to support overlap deduplication at query time.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| YouTube scraping + anti-bot | Custom HTTP scraper | yt-dlp Python API | Handles cookies, rate limits, format changes, User-Agent rotation |
| Google Trends data | Reverse-engineer Trends API | pytrends (with fallback) | The undocumented API endpoints change; pytrends tracks them |
| Keyword search on YouTube | YouTube HTML parsing | `ytsearchN:query` yt-dlp prefix | Built-in; handles pagination, returns structured metadata |
| Config validation | Manual dict parsing | pydantic BaseModel | Type coercion, default values, error messages for free |

**Key insight:** YouTube's anti-scraping mechanisms evolve constantly. yt-dlp maintains countermeasures as a community project — custom scrapers become stale within weeks.

---

## Common Pitfalls

### Pitfall 1: pytrends Returns 429 / Empty DataFrame Silently

**What goes wrong:** `pytrends.interest_over_time()` returns an empty DataFrame with no exception when Google rate-limits. Code that checks `if df is None` misses this.
**Why it happens:** pytrends uses requests under the hood; Google returns a valid HTTP 200 with empty data on soft blocks.
**How to avoid:** Check both `df.empty` AND that exception handling wraps the entire pytrends block. Treat empty df as a failure and log it (RSCH-06).
**Warning signs:** Logs show pytrends calls succeeding but topic list is empty.

### Pitfall 2: extract_flat Omits view_count

**What goes wrong:** Channel scraping returns 0 or None for all view counts when using `'extract_flat': 'in_playlist'`.
**Why it happens:** Flat mode does not do a full page extraction per video — it only returns playlist-level metadata. `view_count` requires a full extraction.
**How to avoid:** Set `extract_flat: False` (or omit the key entirely). Use `skip_download=True` to prevent actual downloads.
**Warning signs:** All view_velocity scores are 0; breakout score formula divides by zero.

### Pitfall 3: topic_history Schema Missing keywords Column

**What goes wrong:** Deduplication query can't filter by keyword overlap because the column doesn't exist.
**Why it happens:** Phase 1 schema created `topic_history` with `topic_slug` but no `keywords` column (confirmed in schema.py).
**How to avoid:** Phase 2 must extend the schema — add `keywords TEXT` column to `CREATE_TOPIC_HISTORY`. On existing databases, use `ALTER TABLE topic_history ADD COLUMN keywords TEXT`. For fresh installs, update the CREATE statement.
**Warning signs:** `OperationalError: no such column: keywords` at runtime.

### Pitfall 4: Channel URL Format Inconsistency

**What goes wrong:** yt-dlp receives `https://youtube.com/@handle` and navigates to the channel home tab (community posts, mixed content) instead of the videos listing.
**Why it happens:** YouTube's channel home vs videos tab distinction; yt-dlp follows the redirect.
**How to avoid:** Normalize channel URLs in config loading. Append `/videos` if URL ends with `/@handle` or `/channel/{id}`. Example: `https://www.youtube.com/@MKBHD/videos`.
**Warning signs:** `entries` list contains non-video content types, or fewer videos than expected.

### Pitfall 5: View Velocity Division by Zero on Day-0 Videos

**What goes wrong:** A video published today has 0 days since publish → `view_count / 0 = ZeroDivisionError`.
**Why it happens:** `days_since_publish = (now - upload_date).days` returns 0 for same-day uploads.
**How to avoid:** Floor `days_since_publish` at 1. `max(days_since_publish, 1)`.
**Warning signs:** ZeroDivisionError in scoring pipeline; or inflated velocity for today's videos.

### Pitfall 6: pytrends `build_payload` Limit of 5 Keywords

**What goes wrong:** Passing more than 5 keywords to `build_payload` raises a ValueError.
**Why it happens:** Google Trends UI and API both cap keyword comparisons at 5.
**How to avoid:** Slice `kw_list[:5]` before calling `build_payload`. If more keywords need checking, batch into multiple calls.
**Warning signs:** `ValueError: Must have between 1 and 5 keywords`.

---

## Schema Changes Required

The `topic_history` table in `schema.py` currently has:
```sql
CREATE TABLE IF NOT EXISTS topic_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id  TEXT    NOT NULL DEFAULT 'default',
    topic_slug  TEXT    NOT NULL,
    published_at TEXT
)
```

Phase 2 requires two additional columns:
```sql
-- keywords: JSON-serialized list of extracted keyword strings for overlap deduplication
-- video_id: FK to videos table (nullable — topic may be queued but not yet published)
ALTER TABLE topic_history ADD COLUMN keywords TEXT;
ALTER TABLE topic_history ADD COLUMN video_id INTEGER REFERENCES videos(id);
```

**Recommendation:** Update `CREATE_TOPIC_HISTORY` in `schema.py` directly (not via ALTER) since Phase 1 tests use `:memory:` databases that rebuild on each test run. For any existing on-disk DB, provide a migration step.

---

## Scoring Formula (Claude's Discretion — Recommended Implementation)

Deterministic weighted sum, all components normalized to [0, 1]:

```
score = (
    0.30 * trend_velocity_score     # pytrends avg interest / 100
    + 0.25 * view_velocity_score    # log-scaled vs. percentile of scraped videos
    + 0.20 * content_gap_score      # 1.0 if gap, 0.0 if not
    + 0.15 * cpm_boost_score        # 1.0 if any CPM keyword matched, 0.0 otherwise
    + 0.10 * breakout_score         # min(channel_velocity / channel_avg_velocity, 3.0) / 3.0
)
```

**Weights rationale:**
- Trend velocity (0.30): Primary signal — current demand
- Competitor view velocity (0.25): Proven appeal in market
- Content gap (0.20): Opportunity signal — no competition from seed channels
- CPM boost (0.15): Monetization value — topics with high advertiser demand
- Breakout score (0.10): Recency signal — topic is actively spreading

**Breakout threshold:** 2.0x channel average = meaningful breakout (maps to 0.67 score); 3x+ = capped at 1.0.

**Keyword extraction (dedup):** Lowercase, strip stopwords, use words >3 chars, take top 10 by frequency. No NLTK dependency — pure string ops with a hardcoded stopword set.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python | Runtime | ✓ | 3.10.0 | — |
| pytest | Testing | ✓ | 9.0.2 | — |
| pydantic | Config models | ✓ | 2.12.5 | — |
| loguru | Logging | ✓ | 0.7.3 | — |
| yt-dlp | RSCH-01, RSCH-02 | ✗ (not installed) | 2026.3.17 on PyPI | None — must install |
| pytrends | RSCH-02 (primary) | ✗ (not installed) | 4.9.2 on PyPI | yt-dlp search fallback (D-07) |
| google-api-python-client | RSCH-02 (3rd fallback) | ✓ (installed) | 2.192.0 | Stub mode |
| anthropic | BaseAgent | ✓ | 0.84.0 | Mock mode (no key needed) |

**Missing dependencies with no fallback:**
- `yt-dlp` — core to RSCH-01 and RSCH-02 fallback. Must run `pip install yt-dlp>=2024.0` before any live execution.

**Missing dependencies with fallback:**
- `pytrends` — RSCH-02 primary trigger. Has yt-dlp fallback. Still needs installing for primary path: `pip install pytrends>=4.9.0`.

**Wave 0 task:** Install yt-dlp and pytrends into the dev environment.

---

## Validation Architecture

### Test Framework

| Property | Value |
|----------|-------|
| Framework | pytest 9.0.2 |
| Config file | none (inline discovery) |
| Quick run command | `pytest tests/agents/test_research.py -x -q` |
| Full suite command | `pytest -x -q` |

### Phase Requirements → Test Map

| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| RSCH-01 | yt-dlp scrapes top 20 competitor videos by view velocity | unit (mock yt-dlp) | `pytest tests/agents/test_research.py::test_competitor_scrape -x` | ❌ Wave 0 |
| RSCH-02 | pytrends fails → yt-dlp search fallback | unit (mock both) | `pytest tests/agents/test_research.py::test_trend_fallback -x` | ❌ Wave 0 |
| RSCH-02 | yt-dlp search fallback works when pytrends empty | unit | `pytest tests/agents/test_research.py::test_ytdlp_search_fallback -x` | ❌ Wave 0 |
| RSCH-02 | YouTube API stub returns empty list (no key) | unit | `pytest tests/agents/test_research.py::test_youtube_api_stub -x` | ❌ Wave 0 |
| RSCH-03 | Topic scoring formula produces expected score given known inputs | unit | `pytest tests/agents/test_research.py::test_scoring_formula -x` | ❌ Wave 0 |
| RSCH-03 | Breakout score clamps at 1.0 for 3x+ velocity | unit | `pytest tests/agents/test_research.py::test_breakout_clamp -x` | ❌ Wave 0 |
| RSCH-04 | Topics within 90 days with >60% keyword overlap are excluded | unit | `pytest tests/agents/test_research.py::test_deduplication -x` | ❌ Wave 0 |
| RSCH-04 | Topics older than 90 days pass deduplication even with high overlap | unit | `pytest tests/agents/test_research.py::test_dedup_90day_expiry -x` | ❌ Wave 0 |
| RSCH-05 | Output JSON has `topics` list of length ≤ 10, sorted by score desc | unit | `pytest tests/agents/test_research.py::test_queue_output -x` | ❌ Wave 0 |
| RSCH-05 | Output file written to `data/{channel_id}/topic_queue.json` | unit | `pytest tests/agents/test_research.py::test_queue_file_path -x` | ❌ Wave 0 |
| RSCH-06 | pytrends failure logged with timestamp to research.log | unit | `pytest tests/agents/test_research.py::test_pytrends_failure_log -x` | ❌ Wave 0 |
| schema | topic_history.keywords column exists after init_db | unit | `pytest tests/db/test_schema.py::test_topic_history_has_keywords -x` | ❌ Wave 0 |
| mock | ResearchAgent._mock=True returns fixture without network I/O | unit | `pytest tests/agents/test_research.py::test_mock_mode -x` | ❌ Wave 0 |

### Sampling Rate

- **Per task commit:** `pytest tests/agents/test_research.py -x -q`
- **Per wave merge:** `pytest -x -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps

- [ ] `tests/agents/test_research.py` — all RSCH-* tests above
- [ ] `ytagent/agents/fixtures/research_fixture.json` — mock fixture for dev/test mode
- [ ] Schema extension test: `tests/db/test_schema.py::test_topic_history_has_keywords`
- [ ] Dependencies: `pip install yt-dlp>=2024.0 pytrends>=4.9.0`

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| pytrends maintained | pytrends archived (read-only) | April 17, 2025 | Fallback chain is mandatory, not optional |
| yt-dlp `extract_flat` for view_count | `skip_download=True` without flat | Ongoing since ~2024 | Channel scraping must avoid `extract_flat` |
| youtube-dl (original) | yt-dlp (fork, actively maintained) | 2021 | Use yt-dlp, not youtube-dl |

**Deprecated/outdated:**
- `youtube-dl`: Unmaintained. yt-dlp is the active fork with YouTube anti-bot updates.
- `pytrends` primary-only usage: Archived. Always pair with fallback.

---

## Open Questions

1. **yt-dlp rate limiting / IP blocks during development**
   - What we know: yt-dlp includes retry logic and respects backoff headers
   - What's unclear: Whether scraping 5-15 channels in rapid succession triggers soft blocks
   - Recommendation: Add `sleep_interval: 2` to yt-dlp opts; scrape channels sequentially not concurrently

2. **pytrends timeout reliability on Windows**
   - What we know: `TrendReq(timeout=(10, 10))` sets connect+read timeout
   - What's unclear: Whether Windows firewall or proxy settings interfere
   - Recommendation: Wrap entire pytrends block in `try/except Exception` (not just `requests.exceptions`) to catch any Windows-specific SSL/proxy errors

3. **topic_history keywords column migration**
   - What we know: Phase 1 tests use `:memory:` DB; on-disk DB at `data/ytagent.db` may exist from Phase 1 testing
   - What's unclear: Whether an on-disk DB exists that needs migration
   - Recommendation: Plan Wave 0 to update `schema.py` CREATE statement AND provide one-time ALTER TABLE script for existing DBs

---

## Project Constraints (from CLAUDE.md)

- Python >=3.10, <3.13 — confirmed, dev environment is 3.10.0
- Use `node:sqlite` (Node only) — not applicable here (Python project)
- Windows 11 native — no Docker, Unix paths only in Python `Path()` calls
- No API keys in dev — ResearchAgent must work in mock mode without yt-dlp/pytrends installed
- `$0 dev/testing` — no paid APIs; pytrends (free), yt-dlp (free), YouTube API stub (free tier)
- BaseAgent auto-mock pattern — ResearchAgent must extend BaseAgent and short-circuit to fixture when `_mock=True`
- Flat package layout (Phase 1 D-01) — no new subpackages; `research.py` lives at `ytagent/agents/research.py`
- Per-agent log file pattern — `data/{channel_id}/logs/research.log` via BaseAgent sink

---

## Sources

### Primary (HIGH confidence)
- yt-dlp GitHub repository — `extract_info` API, `ytsearchN:` prefix, `skip_download` option, `playlistend` option
- yt-dlp GitHub issue #13122 — view_count discrepancy for Shorts (engaged views vs reels count)
- yt-dlp GitHub issue #13879 — `extract_flat` not returning view_count for some sources
- schema.py (project file) — confirmed `topic_history` table structure, missing `keywords` column
- base.py (project file) — confirmed BaseAgent mock pattern, log sink setup
- PyPI registry — confirmed yt-dlp 2026.3.17, pytrends 4.9.2

### Secondary (MEDIUM confidence)
- pytrends GitHub (archived) — confirmed archived April 17, 2025; `TrendReq` + `build_payload` + `interest_over_time` API still valid; 5-keyword limit documented
- notes.nicolasdeville.com — yt-dlp channel extraction options; `extract_flat: 'in_playlist'` + `simulate: True` pattern (confirmed with official docs caveat on view_count)
- REQUIREMENTS.md (project file) — RSCH-04 references `published_topics.json` but D-14 in CONTEXT.md overrides to SQLite

### Tertiary (LOW confidence, flagged)
- WebSearch: pytrends alternatives (trendspyg, official Google Trends alpha API) — not researched deeply; project decision (D-06) stays with pytrends + yt-dlp fallback

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries confirmed in PyPI registry; no new libraries needed
- Architecture: MEDIUM — patterns derived from yt-dlp docs + verified issues; exact `extract_flat` behavior needs runtime validation
- Pitfalls: HIGH — view_count/extract_flat issue confirmed in two separate yt-dlp GitHub issues; pytrends archival confirmed

**Research date:** 2026-03-24
**Valid until:** 2026-04-24 (yt-dlp releases frequently; re-verify if plan execution is delayed >30 days)
