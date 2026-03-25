# Phase 2: Research Agent - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-24
**Phase:** 02-research-agent
**Areas discussed:** Competitor channels, Fallback chain design, Topic scoring weights, Topic deduplication

---

## Competitor Channels

| Option | Description | Selected |
|--------|-------------|----------|
| Config seed list | User provides 5-15 channel URLs/handles in config.yaml | ✓ |
| Hardcoded defaults + config override | Ship with default documentary channels, overridable in config | |
| You decide | Claude picks | |

**User's choice:** Config seed list
**Notes:** User knows their niche best; explicit control preferred.

| Option | Description | Selected |
|--------|-------------|----------|
| Across all channels | Pull from all seeds, rank globally by views/recency for top 20 | ✓ |
| Per channel, then merge | Top N per channel, merge into pool | |
| You decide | Claude picks | |

**User's choice:** Across all channels

| Option | Description | Selected |
|--------|-------------|----------|
| Titles + views + dates | Stick with RSCH-01 spec. Lean data, fast scraping | ✓ |
| Add tags + description | Also pull tags and descriptions for keyword analysis | |
| Add engagement metrics | Also pull likes, comments count | |

**User's choice:** Titles + views + dates

| Option | Description | Selected |
|--------|-------------|----------|
| Last 30 days | Standard trend analysis window | ✓ |
| Last 7 days | Very fresh signals only | |
| Last 90 days | Broader historical view | |
| You decide | Claude picks | |

**User's choice:** Last 30 days

### FIRE Model Discussion
User provided detailed explanation of YouTube's recommendation algorithm (FIRE/wildfire analogy): videos spread from core audience → casual → niche → adjacent niches → broader. Key insight: breakout videos (performing above channel average) indicate topics breaking into adjacent niches — strong signal for topic research.

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, breakout score | Compare video velocity vs channel average. 2-3x above = breakout | ✓ |
| View velocity only | Simpler, just views/days_since_publish | |
| You decide | Claude picks | |

**User's choice:** Yes, breakout score

---

## Fallback Chain Design

| Option | Description | Selected |
|--------|-------------|----------|
| Fail fast, next source | Single pytrends attempt, 10s timeout, immediate fallback to yt-dlp | ✓ |
| Retry then fallback | 3 retries with backoff before falling to next source | |
| Parallel, merge results | Hit pytrends AND yt-dlp simultaneously, merge | |

**User's choice:** Fail fast, next source

| Option | Description | Selected |
|--------|-------------|----------|
| Stub it, implement M2 | Define interface, return empty without credentials. Lights up when keys added to .env | ✓ |
| Skip entirely for now | Only pytrends → yt-dlp for M1 | |
| Implement fully | Full YouTube API search with mock mode | |

**User's choice:** Stub it, implement M2
**Notes:** User asked for clarification on how stubbing works. Confirmed: add keys to .env later, code detects and switches from mock to live automatically.

| Option | Description | Selected |
|--------|-------------|----------|
| From competitor titles | Extract keywords from already-scraped competitor data | ✓ |
| From config keywords | User defines niche keywords in config.yaml | |
| Both, merged | Config + competitor-derived keywords | |

**User's choice:** From competitor titles

---

## Topic Scoring Weights

| Option | Description | Selected |
|--------|-------------|----------|
| Claude-designed formula | Deterministic weighted formula, weights baked in code | ✓ |
| Configurable weights | Expose weights in config.yaml for user tuning | |
| Claude ranks via API call | LLM ranks topics per cycle (costs tokens) | |

**User's choice:** Claude-designed formula

| Option | Description | Selected |
|--------|-------------|----------|
| Trending + no recent competitor video | Presence/absence check: trending but uncovered = gap | ✓ |
| Low saturation ratio | Count competitor videos vs search demand | |
| You decide | Claude picks | |

**User's choice:** Trending + no recent competitor video

| Option | Description | Selected |
|--------|-------------|----------|
| Keyword category list | Config list of high-CPM categories, topics with matches get boost | ✓ |
| Skip CPM scoring for now | Drop factor, add in M2 with analytics data | |
| You decide | Claude picks | |

**User's choice:** Keyword category list

---

## Topic Deduplication

| Option | Description | Selected |
|--------|-------------|----------|
| Keyword overlap | >60% key term overlap = duplicate. Zero cost | ✓ |
| Exact title match only | Only identical titles filtered | |
| Claude judges similarity | LLM semantic dedup (costs tokens) | |
| You decide | Claude picks | |

**User's choice:** Keyword overlap

| Option | Description | Selected |
|--------|-------------|----------|
| Yes, 90-day window | Topics older than 90 days can be revisited if trending again | ✓ |
| No expiry | Permanent blacklist once covered | |
| You decide | Claude picks | |

**User's choice:** Yes, 90-day window

| Option | Description | Selected |
|--------|-------------|----------|
| SQLite topic_history table | Use existing DB, add topic_history table with SQL-native 90-day filter | ✓ |
| JSON file per RSCH-04 spec | Flat published_topics.json file | |
| You decide | Claude picks | |

**User's choice:** SQLite topic_history table

---

## Claude's Discretion

- Exact scoring formula weights
- Keyword extraction algorithm for dedup
- yt-dlp search query construction from competitor titles
- Breakout score threshold

## Deferred Ideas

- FIRE model applied to content creation (Phase 3 Script Agent, Phase 5 SEO/Thumbnails)
- YouTube API search.list full implementation (Milestone 2)
