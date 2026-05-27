"""ResearchAgent: competitor scraping, trend discovery, topic scoring, and deduplication.

Standalone helper functions are defined at module level so they can be tested
independently. ResearchAgent at the bottom orchestrates them into a pipeline.
"""

import json
import sqlite3
import re
from datetime import datetime, timedelta
from pathlib import Path
from loguru import logger
from pydantic import ValidationError
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

from ytagent.schemas import ScrapedVideo

# Retry transient network failures on the research data calls (item 6). Targets
# ConnectionError/TimeoutError and other OSError subclasses — which is what
# requests-based libs (pytrends, google-api-client) raise on transient faults.
# yt-dlp wraps some failures in its own DownloadError (not retried here); those
# still fall through to each function's `except Exception -> return []` net.
_NET_RETRY = retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=4),
    retry=retry_if_exception_type((ConnectionError, TimeoutError, OSError)),
    reraise=True,
)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

STOPWORDS = frozenset({
    "the", "a", "an", "is", "are", "was", "were", "be", "been", "being",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "shall", "can", "need", "dare", "ought",
    "used", "to", "of", "in", "for", "on", "with", "at", "by", "from",
    "as", "into", "through", "during", "before", "after", "above", "below",
    "between", "out", "off", "over", "under", "again", "further", "then",
    "once", "here", "there", "when", "where", "why", "how", "all", "both",
    "each", "few", "more", "most", "other", "some", "such", "no", "nor",
    "not", "only", "own", "same", "so", "than", "too", "very", "just",
    "but", "and", "or", "if", "that", "this", "these", "those", "what",
    "which", "who", "whom", "its", "his", "her", "their", "our", "your",
    "about", "up", "it", "he", "she", "they", "we", "you", "my",
})

# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


def extract_keywords(text: str, max_keywords: int = 10) -> list[str]:
    """Extract the most frequent content words from text.

    Lowercases, tokenises, removes STOPWORDS and short words (<=3 chars),
    counts frequency, returns top max_keywords sorted by (freq desc, alpha asc).
    """
    words = re.findall(r'[a-z0-9]+', text.lower())
    freq: dict[str, int] = {}
    for word in words:
        if len(word) > 3 and word not in STOPWORDS:
            freq[word] = freq.get(word, 0) + 1
    if not freq:
        return []
    # Sort by frequency descending, then alphabetically for ties
    sorted_words = sorted(freq.keys(), key=lambda w: (-freq[w], w))
    return sorted_words[:max_keywords]


def normalize_channel_url(url: str) -> str:
    """Ensure a YouTube channel URL ends with /videos so yt-dlp lists uploads.

    Per RESEARCH.md Pitfall 4: channel URLs without /videos return channel info,
    not the video playlist.
    """
    url = url.rstrip('/')
    if not url.endswith('/videos'):
        url = url + '/videos'
    return url


def scrape_channel_videos(channel_url: str, days: int = 30) -> list[dict]:
    """Scrape recent videos from a YouTube channel via yt-dlp.

    Returns list of dicts with keys: title, view_count, upload_date,
    video_id, channel. Only returns videos uploaded within `days` days.
    """
    import yt_dlp

    url = normalize_channel_url(channel_url)
    ydl_opts = {
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'ignoreerrors': True,
        'extract_flat': False,
        'playlistend': 50,
        'sleep_interval': 2,  # per RESEARCH.md open question 1
    }
    cutoff = datetime.utcnow() - timedelta(days=days)
    videos = []
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:

            @_NET_RETRY
            def _extract():
                return ydl.extract_info(url, download=False)

            info = _extract()
            if not info:
                return []
            for entry in (info.get('entries') or []):
                if not entry:
                    continue
                upload_raw = entry.get('upload_date', '')
                if upload_raw:
                    upload_dt = datetime.strptime(upload_raw, '%Y%m%d')
                    if upload_dt < cutoff:
                        continue
                # Item 4: drop malformed records (e.g. empty title, negative
                # view_count) instead of letting them flow into scoring/dedup.
                try:
                    rec = ScrapedVideo.model_validate({
                        'title': entry.get('title', ''),
                        'view_count': entry.get('view_count', 0) or 0,
                        'upload_date': upload_raw,
                        'video_id': entry.get('id', ''),
                        'channel': entry.get('uploader', ''),
                    }).model_dump()
                except ValidationError:
                    logger.warning(
                        f"[research] dropped malformed scrape record: "
                        f"{entry.get('title', '?')!r}"
                    )
                    continue
                videos.append(rec)
    except Exception as e:
        logger.warning(f"[research] Failed to scrape {channel_url}: {e}")
    return videos


def compute_view_velocity(video: dict) -> float:
    """Compute views per day since upload, flooring days at 1 to avoid ZeroDivisionError.

    Per D-02 and RESEARCH.md Pitfall 5.
    """
    upload_raw = video.get('upload_date', '')
    if not upload_raw:
        return 0.0
    upload_dt = datetime.strptime(upload_raw, '%Y%m%d')
    days = max((datetime.utcnow() - upload_dt).days, 1)  # floor at 1 per Pitfall 5
    return video.get('view_count', 0) / days


def fetch_trends(keywords: list[str], timeout_s: int = 10) -> list[str]:
    """Fetch trending keywords via pytrends. Returns [] on any failure.

    Per D-06, RESEARCH.md Pattern 3, and RSCH-06: all failures are caught,
    logged with timestamp context, and return empty list to trigger fallback chain.
    """
    try:
        from pytrends.request import TrendReq
        pytrends = TrendReq(hl='en-US', tz=360, timeout=(timeout_s, timeout_s))

        @_NET_RETRY
        def _fetch():
            pytrends.build_payload(keywords[:5], timeframe='today 1-m')
            return pytrends.interest_over_time()

        df = _fetch()
        if df.empty:
            logger.warning("[research] pytrends returned empty dataframe")
            return []
        return (
            df.drop(columns=['isPartial'], errors='ignore')
            .mean()
            .sort_values(ascending=False)
            .index.tolist()
        )
    except Exception as e:
        logger.warning(f"[research] pytrends failed at {datetime.utcnow().isoformat()}: {e}")
        return []


def search_youtube_ytdlp(query: str, max_results: int = 10) -> list[dict]:
    """Search YouTube via yt-dlp using the ytsearch{N}:{query} prefix.

    Per D-07, RESEARCH.md Pattern 4. Used as fallback when pytrends fails.
    """
    try:
        import yt_dlp
        ydl_opts = {
            'quiet': True,
            'no_warnings': True,
            'skip_download': True,
            'ignoreerrors': True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:

            @_NET_RETRY
            def _extract():
                return ydl.extract_info(f'ytsearch{max_results}:{query}', download=False)

            info = _extract()
            if not info:
                return []
            out = []
            for e in (info.get('entries') or []):
                if not e:
                    continue
                try:
                    out.append(ScrapedVideo.model_validate({
                        'title': e.get('title', ''),
                        'view_count': e.get('view_count', 0) or 0,
                        'upload_date': e.get('upload_date', ''),
                    }).model_dump())
                except ValidationError:
                    logger.warning(
                        f"[research] dropped malformed search record: {e.get('title', '?')!r}"
                    )
            return out
    except Exception as e:
        logger.warning(f"[research] yt-dlp search failed for '{query}': {e}")
        return []


def search_youtube_api(query: str, max_results: int = 10) -> list[dict]:
    """Search YouTube via the official Data API v3.

    Per D-08: returns [] (stub) when YOUTUBE_API_KEY is not set so that
    development at $0 works without network access.
    """
    import os
    api_key = os.getenv('YOUTUBE_API_KEY')
    if not api_key:
        logger.info("[research] YouTube API stub: no YOUTUBE_API_KEY set, returning empty")
        return []
    try:
        from googleapiclient.discovery import build
        youtube = build('youtube', 'v3', developerKey=api_key)
        request = youtube.search().list(
            q=query, part='snippet', type='video', maxResults=max_results
        )

        @_NET_RETRY
        def _execute():
            return request.execute()

        response = _execute()
        out = []
        for item in response.get('items', []):
            snippet = item.get('snippet', {})
            try:
                out.append(ScrapedVideo.model_validate({
                    'title': snippet.get('title', ''),
                    'view_count': 0,  # search.list doesn't return view counts
                    'upload_date': snippet.get('publishedAt', '')[:10].replace('-', ''),
                }).model_dump())
            except ValidationError:
                logger.warning(
                    f"[research] dropped malformed API record: {snippet.get('title', '?')!r}"
                )
        return out
    except Exception as e:
        logger.warning(f"[research] YouTube API search failed for '{query}': {e}")
        return []


def score_topic(
    trend_velocity_raw: float,
    view_velocity_raw: float,
    max_view_velocity: float,
    is_content_gap: bool,
    has_cpm_keyword: bool,
    breakout_ratio: float,
) -> tuple[float, dict]:
    """Score a topic using the deterministic weighted formula.

    Weights: trend_velocity=0.30, view_velocity=0.25, content_gap=0.20,
             cpm_boost=0.15, breakout_score=0.10

    Returns (total_score, breakdown_dict).
    """
    import math

    # Normalize trend_velocity to [0, 1] -- pytrends returns 0-100
    trend_velocity_score = min(trend_velocity_raw / 100.0, 1.0)

    # Normalize view_velocity via log scale relative to max
    if max_view_velocity > 0 and view_velocity_raw > 0:
        view_velocity_score = min(
            math.log1p(view_velocity_raw) / math.log1p(max_view_velocity), 1.0
        )
    else:
        view_velocity_score = 0.0

    # Content gap: binary
    content_gap_score = 1.0 if is_content_gap else 0.0

    # CPM boost: binary
    cpm_boost_score = 1.0 if has_cpm_keyword else 0.0

    # Breakout: clamped at 3x, normalized
    breakout_score = min(breakout_ratio, 3.0) / 3.0

    total = (
        0.30 * trend_velocity_score
        + 0.25 * view_velocity_score
        + 0.20 * content_gap_score
        + 0.15 * cpm_boost_score
        + 0.10 * breakout_score
    )

    breakdown = {
        "trend_velocity": round(0.30 * trend_velocity_score, 4),
        "competitor_view_count": round(0.25 * view_velocity_score, 4),
        "content_gap": round(0.20 * content_gap_score, 4),
        "cpm_boost": round(0.15 * cpm_boost_score, 4),
        "breakout_score": round(0.10 * breakout_score, 4),
    }

    return round(total, 4), breakdown


def is_duplicate(
    conn: sqlite3.Connection,
    topic_keywords: list[str],
    channel_id: str,
    overlap_threshold: float = 0.6,
    window_days: int = 90,
) -> bool:
    """Check if a topic overlaps >threshold with any topic published in the last window_days.

    Per D-12, D-13, D-14, and RESEARCH.md Pattern 5.
    Overlap = |intersection| / max(|topic_set|, 1)
    """
    cutoff = (datetime.utcnow() - timedelta(days=window_days)).strftime('%Y-%m-%d')
    rows = conn.execute(
        "SELECT keywords FROM topic_history WHERE channel_id=? AND published_at >= ?",
        (channel_id, cutoff),
    ).fetchall()
    topic_set = set(topic_keywords)
    if not topic_set:
        return False
    for row in rows:
        existing = set(json.loads(row['keywords'] or '[]'))
        overlap = len(topic_set & existing) / max(len(topic_set), 1)
        if overlap > overlap_threshold:
            return True
    return False


# ---------------------------------------------------------------------------
# ResearchAgent class
# ---------------------------------------------------------------------------

from ytagent.stages.base import BaseAgent
from ytagent.config.models import AppConfig


class ResearchAgent(BaseAgent):
    """Research agent: scrapes competitors, discovers trends, scores and ranks topics.

    Does not call Claude API. Extends BaseAgent for mock mode, logging, and channel_id.
    Pipeline: scrape -> view velocity -> trends (with fallback) -> score -> dedup -> rank -> write
    """

    name = "research"
    fixture_file = "research_fixture.json"
    prompt_version = "v1"

    def __init__(
        self,
        conn: sqlite3.Connection,
        config: AppConfig,
        channel_id: str = "default",
    ):
        super().__init__(channel_id=channel_id)
        self.conn = conn
        self.config = config

    def run(self) -> dict:
        """Execute the full research pipeline. Returns the topic queue dict.

        Pipeline:
        1. If mock mode, return fixture data
        2. Scrape competitor channels (yt-dlp)
        3. Compute view velocities, find top 20
        4. Extract trending keywords from top video titles
        5. Discover trends (pytrends -> yt-dlp search -> YouTube API fallback)
        6. Build candidate topic list from trends + competitor breakouts
        7. Score all candidates
        8. Deduplicate against topic_history
        9. Rank and take top N
        10. Write to data/{channel_id}/topic_queue.json
        """
        if self._mock:
            fixture = self._load_fixture()
            self._write_queue(fixture)
            return fixture

        # Step 1: Scrape all competitor channels
        all_videos = []
        for channel_url in self.config.competitors.channels:
            videos = scrape_channel_videos(
                channel_url,
                days=self.config.research.time_window_days,
            )
            all_videos.extend(videos)
            logger.info(f"[research] Scraped {len(videos)} videos from {channel_url}")

        if not all_videos:
            logger.warning("[research] No competitor videos found")
            empty_queue = self._empty_queue()
            self._write_queue(empty_queue)
            return empty_queue

        # Step 2: Compute view velocities, get top 20 per D-02
        for v in all_videos:
            v['view_velocity'] = compute_view_velocity(v)
        all_videos.sort(key=lambda v: v['view_velocity'], reverse=True)
        top_videos = all_videos[:20]
        max_velocity = top_videos[0]['view_velocity'] if top_videos else 1.0

        # Step 3: Compute per-channel averages for breakout scoring (D-05)
        channel_velocities: dict[str, list[float]] = {}
        for v in all_videos:
            ch = v.get('channel', 'unknown')
            channel_velocities.setdefault(ch, []).append(v['view_velocity'])
        channel_avg = {
            ch: sum(vels) / max(len(vels), 1)
            for ch, vels in channel_velocities.items()
        }

        # Step 4: Extract trending keywords from top video titles
        all_titles_text = ' '.join(v['title'] for v in top_videos)
        trending_keywords = extract_keywords(all_titles_text, max_keywords=15)

        # Step 5: Discover trends via fallback chain (D-06, D-07, D-08)
        trend_results = fetch_trends(
            trending_keywords[:5],
            timeout_s=self.config.research.pytrends_timeout_s,
        )

        # Item 5: cap the fallback fan-out. Without a cap the chain can fire up
        # to 6 network searches; useful trend discovery finishes well under that,
        # and beyond it we're just re-querying near-duplicate terms.
        max_search_calls = self.config.research.max_search_calls
        search_calls = 0
        trend_search_videos = []
        if not trend_results:
            # Fallback 1: yt-dlp search (D-07)
            for kw in trending_keywords[:3]:
                if search_calls >= max_search_calls:
                    break
                trend_search_videos.extend(search_youtube_ytdlp(kw, max_results=5))
                search_calls += 1

            if not trend_search_videos:
                # Fallback 2: YouTube API stub (D-08)
                for kw in trending_keywords[:3]:
                    if search_calls >= max_search_calls:
                        break
                    trend_search_videos.extend(search_youtube_api(kw, max_results=5))
                    search_calls += 1

        # Item 5: research is "partial" when the primary trend signal (pytrends)
        # failed AND the fallback searches also yielded nothing — we still have
        # competitor data, but no independent trend confirmation. Downstream/
        # observability can treat partial queues with lower confidence.
        partial = (not trend_results) and (not trend_search_videos)

        # Step 6: Build candidate topics
        # Candidates come from: top competitor videos (as topics) + trend search results
        cpm_keywords_lower = [k.lower() for k in self.config.research.cpm_keywords]
        competitor_titles = {v['title'].lower() for v in all_videos}

        candidates = []

        # From top competitor videos -- topics that are working
        for v in top_videos:
            title = v['title']
            kws = extract_keywords(title)
            ch_avg = channel_avg.get(v.get('channel', ''), max_velocity)
            breakout_ratio = v['view_velocity'] / max(ch_avg, 1.0)

            # Content gap: False for competitor topics (they already cover it)
            is_gap = False
            has_cpm = any(ck in ' '.join(kws) for ck in cpm_keywords_lower)

            # Trend velocity from pytrends results (if available)
            trend_vel = 0.0
            if trend_results:
                for kw in kws:
                    if kw in trend_results:
                        # Position-based score: first keyword = 100, decreasing
                        idx = trend_results.index(kw)
                        trend_vel = max(trend_vel, 100.0 - (idx * 20))

            total_score, breakdown = score_topic(
                trend_velocity_raw=trend_vel,
                view_velocity_raw=v['view_velocity'],
                max_view_velocity=max_velocity,
                is_content_gap=is_gap,
                has_cpm_keyword=has_cpm,
                breakout_ratio=breakout_ratio,
            )

            candidates.append({
                'title': title,
                'score': total_score,
                'score_breakdown': breakdown,
                'keywords': kws,
                'source': 'competitor',
                'view_velocity': v['view_velocity'],
                'competitor_evidence': [{
                    'title': title,
                    'view_velocity': round(v['view_velocity'], 1),
                    'channel': v.get('channel', 'unknown'),
                }],
            })

        # From trend search results -- topics trending but possibly not covered
        for v in trend_search_videos:
            title = v['title']
            kws = extract_keywords(title)

            # Content gap check (D-10): trending but no competitor published on it
            is_gap = not any(
                kw in ct for kw in kws for ct in competitor_titles
            )
            has_cpm = any(ck in ' '.join(kws) for ck in cpm_keywords_lower)

            vv = compute_view_velocity(v) if v.get('upload_date') else 0.0

            total_score, breakdown = score_topic(
                trend_velocity_raw=50.0,  # mid-range default for search results
                view_velocity_raw=vv,
                max_view_velocity=max_velocity,
                is_content_gap=is_gap,
                has_cpm_keyword=has_cpm,
                breakout_ratio=0.0,  # no channel context for search results
            )

            candidates.append({
                'title': title,
                'score': total_score,
                'score_breakdown': breakdown,
                'keywords': kws,
                'source': 'ytdlp_search',
                'view_velocity': vv,
                'competitor_evidence': [],
            })

        # Step 7: Deduplicate against topic_history (D-12, D-13, D-14)
        deduplicated = []
        for c in candidates:
            if not is_duplicate(
                self.conn,
                c['keywords'],
                self.channel_id,
                overlap_threshold=self.config.research.dedup_overlap_threshold,
                window_days=self.config.research.dedup_window_days,
            ):
                deduplicated.append(c)
            else:
                logger.info(f"[research] Dedup filtered: {c['title']}")

        # Step 8: Rank by score descending, take top N
        deduplicated.sort(key=lambda c: c['score'], reverse=True)
        top_n = self.config.research.top_n
        ranked = deduplicated[:top_n]

        # Step 9: Build output queue
        queue = {
            'channel_id': self.channel_id,
            'generated_at': datetime.utcnow().isoformat() + 'Z',
            'partial': partial,
            'topics': [
                {
                    'rank': i + 1,
                    'title': t['title'],
                    'score': t['score'],
                    'score_breakdown': t['score_breakdown'],
                    'keywords': t['keywords'],
                    'source': t['source'],
                    'competitor_evidence': t['competitor_evidence'],
                }
                for i, t in enumerate(ranked)
            ],
        }

        # Step 10: Write to file
        self._write_queue(queue)
        logger.info(f"[research] Generated topic queue with {len(ranked)} topics")
        return queue

    def _write_queue(self, queue: dict) -> Path:
        """Write topic queue JSON to data/{channel_id}/topic_queue.json."""
        out_dir = Path(f"data/{self.channel_id}")
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / "topic_queue.json"
        with open(out_path, 'w') as f:
            json.dump(queue, f, indent=2)
        logger.info(f"[research] Wrote topic queue to {out_path}")
        return out_path

    def _empty_queue(self) -> dict:
        """Return an empty queue structure. An empty queue is partial by
        definition — research found no usable topics this run."""
        return {
            'channel_id': self.channel_id,
            'generated_at': datetime.utcnow().isoformat() + 'Z',
            'partial': True,
            'topics': [],
        }
