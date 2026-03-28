# Phase 5: SEO & Thumbnails - Research

**Researched:** 2026-03-28
**Domain:** YouTube SEO metadata generation, thumbnail image generation, Pillow image composition, yt-dlp search, Claude tool_use structured output
**Confidence:** HIGH

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

**Agent Architecture**
- D-01: Single combined agent (`SeoThumbnailAgent`) — one agent handles both SEO metadata and thumbnail generation. One Claude API call produces all metadata + thumbnail image prompt. Non-Claude work (FLUX.1 image gen, Pillow post-processing) happens as sequential steps after the Claude call.
- D-02: Simplified pipeline — remove THUMBNAILED state. New flow: PRODUCED -> SEO_DONE -> PENDING_APPROVAL. Also remove FAILED_THUMBNAIL; collapse into FAILED_SEO. State machine transitions and orchestrator PIPELINE_STAGES must be updated.
- D-03: Pipeline order within agent: Claude generates SEO metadata (titles, description, tags, hashtags) + thumbnail image prompt in one tool_use call. Titles inform the thumbnail prompt naturally within the same context window.

**SEO Competitor Analysis**
- D-04: Fresh yt-dlp topic search — broad YouTube search for the video's topic keyword, not scoped to seed competitor channels. Captures what's actually ranking for this specific topic right now.
- D-05: Extract titles and descriptions from top 10 results. Skip tags — YouTube tags have been largely irrelevant to the algorithm since 2019. Titles reveal curiosity-gap patterns; first 150 chars of descriptions reveal keyword density strategies.
- D-06: Simple implementation — one `yt-dlp` search call with `--flat-playlist --dump-json`, extract title + description from top 10 results. No dependency on ResearchAgent's cached data.

**Title Generation**
- D-07: Mixed tone variants — Variant A is provocative curiosity-gap ("The $50B Lie Nobody Talks About"), Variant B is informational intrigue ("How One Decision Bankrupted a $50B Company"). Both <=70 chars per SEO-02.
- D-08: Two distinct tones per video — the Claude prompt instructs stylistic differentiation. Gives the approval UI (Phase 6) real optionality rather than two similar titles.
- D-09: Mixing styles across videos avoids pattern repetition that flags AI content. Human picks the best fit per-topic at the approval gate.

**Thumbnail Visual Style**
- D-10: Dark/dramatic aesthetic — deep blacks, dark blues as base. High contrast for feed pop. Matches Coffeezilla/investigative documentary tone.
- D-11: Topic-driven accent colors — red for crime/scandal, blue for tech/AI, green/gold for money/finance. Dark base stays consistent (brand recognition), accent varies (visual diversity).
- D-12: Centered bold text overlay — 3-5 words, bold white or yellow text with stroke/shadow. Centered placement maximizes readability at mobile thumbnail preview size (120x68 px).
- D-13: Pillow fallback thumbnail ($0 mode) — dark gradient background + bold white centered text + colored accent bar. Same aesthetic as FLUX.1 version, just without the AI-generated imagery. Follows auto-mock pattern (Phase 1 D-07).

### Claude's Discretion
- Exact Claude system prompt wording for SEO metadata + thumbnail prompt generation
- Tool_use schema design (fields, constraints, descriptions)
- yt-dlp search query construction from topic data
- FLUX.1 image prompt engineering from titles + script summary
- Description keyword optimization strategy
- Tag selection algorithm (broad niche vs. specific topic mix)
- Hashtag selection for Shorts
- Pillow fallback design details (gradient colors, accent bar placement, font sizing)
- Topic-to-accent-color mapping rules
- Thumbnail text extraction from titles (which 3-5 words to use)

### Deferred Ideas (OUT OF SCOPE)
None — discussion stayed within phase scope.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| SEO-01 | SEO agent analyzes top 10 competitor videos on same topic via yt-dlp | D-04/D-05/D-06: yt-dlp ytsearch10: query, flat-playlist JSON, extract title+description |
| SEO-02 | SEO agent generates 2 title variants (curiosity-gap style, <=70 chars each) | D-07/D-08: Claude tool_use schema with max_length constraint; two distinct tones |
| SEO-03 | SEO agent generates keyword-rich description (first 150 chars optimized for search) with hashtags | Claude tool_use field with description string; hashtags embedded at end |
| SEO-04 | SEO agent generates 15 tags (mix of broad niche + specific topic) and 3 Shorts hashtags | Claude tool_use schema with tags array (minItems:15, maxItems:15) and hashtags array (minItems:3, maxItems:3) |
| SEO-05 | Metadata output saved to data/metadata/{topic_slug}.json | filesystem.py ensure_channel_dirs already creates metadata/ subdir |
| THMB-01 | Thumbnail agent generates a detailed image prompt from titles and script summary | Claude tool_use generates thumbnail_prompt field in same call as SEO metadata |
| THMB-02 | FLUX.1-schnell generates 1280x720 thumbnail image via HuggingFace free API | _generate_flux_still() pattern from ProductionAgent; output_size=(1280,720) |
| THMB-03 | Pillow post-processing adds 3-5 word title text overlay (large, bold, high contrast with stroke/shadow) | ImageDraw.text with stroke_width and shadow offset; extract 3-5 words from title_a |
| THMB-04 | Thumbnail text is readable at mobile thumbnail size (120x68 px preview) | Font size >=80px at 1280x720 ensures visibility at 120x68 scale (~1/10 reduction) |
| THMB-05 | Thumbnail saved to data/thumbnails/{topic_slug}.png | filesystem.py thumbnails/ subdir already defined |
</phase_requirements>

---

## Summary

Phase 5 builds a single `SeoThumbnailAgent` that consumes a produced video's script JSON and outputs two artifacts: a `metadata/{topic_slug}.json` with SEO-optimized metadata, and a `thumbnails/{topic_slug}.png` with a text-overlaid thumbnail image. The agent extends `BaseAgent`, uses a single Claude tool_use call to generate all text assets plus the thumbnail image prompt, then executes two sequential non-Claude steps (FLUX.1 image generation and Pillow post-processing).

The most significant infrastructure change in this phase is a state machine refactor: the THUMBNAILED and FAILED_THUMBNAIL states are removed, collapsing the two-stage pipeline (PRODUCED->THUMBNAILED->SEO_DONE) into a single transition (PRODUCED->SEO_DONE). This affects `state_machine.py`, `orchestrator.py` (PIPELINE_STAGES and STAGE_FAIL_MAP), and all tests that reference THUMBNAILED or FAILED_THUMBNAIL. The yt-dlp competitor search uses the same lazy-import pattern established in `research.py`.

The thumbnail Pillow workflow (dark gradient + text overlay with stroke/shadow) closely parallels the `_generate_pillow_fallback()` pattern in `production.py`, but targets 1280x720 (landscape) rather than 1080x1920 (portrait) and uses much larger fonts to ensure readability at 120x68 mobile preview size.

**Primary recommendation:** Follow the ScriptAgent pattern for Claude tool_use. Follow the ProductionAgent pattern for FLUX.1 and Pillow. Execute the state machine refactor as a distinct first task before adding the new agent.

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| anthropic | >=0.39.0 | Claude tool_use for structured SEO output | Already in project; BaseAgent wraps it |
| Pillow | 11.3.0 (installed) | Thumbnail image composition, text overlay | Already used in production.py; confirmed installed |
| huggingface_hub | 1.4.1 (installed) | FLUX.1-schnell image generation | Already used in production.py; confirmed installed |
| yt-dlp | >=2024.0 | YouTube search for competitor analysis | Already used in research.py (lazy import); NOT installed in current env — needs pip install |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| json (stdlib) | — | Serialize metadata JSON to disk | Always; metadata output format |
| pathlib (stdlib) | — | File path construction | Always; consistent with codebase |
| loguru | >=0.7 | Logging (already installed) | Always via BaseAgent pattern |

### Alternatives Considered
None — all libraries are locked by prior phase decisions or CLAUDE.md constraints.

**Version verification (confirmed installed in project Python env):**
- Pillow: 11.3.0
- huggingface_hub: 1.4.1
- anthropic: project requirement >=0.39.0
- yt-dlp: NOT INSTALLED in current env (but used via lazy import in research.py — same approach applies here)

**yt-dlp installation note:** `yt-dlp` is listed in requirements.txt but is not installed in the Python environment at `C:\Users\antps\AppData\Local\Programs\Python\Python310\python.exe`. Phase 5 must either include an install step or confirm the user's venv has it. The lazy-import pattern from `research.py` means missing yt-dlp at import time does not crash the module — it only fails at runtime when the competitor search method is invoked.

---

## Architecture Patterns

### Recommended File Layout
```
ytagent/agents/seo_thumbnail.py          # SeoThumbnailAgent class
ytagent/agents/fixtures/seo_thumbnail_fixture.json  # Mock mode fixture
tests/agents/test_seo_thumbnail.py       # Unit tests
```

State machine + orchestrator changes (existing files):
```
ytagent/db/state_machine.py              # Remove THUMBNAILED, FAILED_THUMBNAIL
ytagent/orchestrator.py                  # Collapse thumbnail+seo stubs to single SeoThumbnailAgent dispatch
tests/test_orchestrator.py               # Update for new pipeline shape
```

### Pattern 1: Claude tool_use for Structured Output (established — ScriptAgent)

The ScriptAgent sets the pattern: define a `TOOL: dict` constant at module level, pass it to `self.call()` via a `tools=` parameter, extract `tool_use` content blocks from the response.

**Critical implementation note:** `BaseAgent.call()` as currently implemented does NOT support `tools=` — it only passes `system` and `messages`. ScriptAgent extends BaseAgent but overrides the call flow to pass tools directly to `self._client.messages.create()`. Phase 5 must follow the same pattern: call `self._client.messages.create()` directly with `tools=[SEO_THUMBNAIL_TOOL]` and `tool_choice={"type": "tool", "name": "generate_seo_metadata"}`.

```python
# Source: ytagent/agents/script.py (established pattern)
SEO_THUMBNAIL_TOOL: dict = {
    "name": "generate_seo_metadata",
    "description": "Generate YouTube SEO metadata and thumbnail prompt...",
    "input_schema": {
        "type": "object",
        "required": ["title_a", "title_b", "description", "tags", "hashtags", "thumbnail_prompt", "thumbnail_text"],
        "properties": {
            "title_a": {"type": "string", "description": "Provocative curiosity-gap title, <=70 chars"},
            "title_b": {"type": "string", "description": "Informational intrigue title, <=70 chars"},
            "description": {"type": "string", "description": "Keyword-rich description; first 150 chars must be search-optimized"},
            "tags": {"type": "array", "items": {"type": "string"}, "minItems": 15, "maxItems": 15},
            "hashtags": {"type": "array", "items": {"type": "string"}, "minItems": 3, "maxItems": 3, "description": "Shorts hashtags, include #Shorts"},
            "thumbnail_prompt": {"type": "string", "description": "FLUX.1-schnell image generation prompt, dramatic cinematic style"},
            "thumbnail_text": {"type": "string", "description": "3-5 word bold text overlay for thumbnail"},
        }
    }
}
```

### Pattern 2: yt-dlp Competitor Search (established — ResearchAgent)

```python
# Source: ytagent/agents/research.py (lazy import pattern)
def _fetch_competitor_titles(self, topic_keyword: str) -> list[dict]:
    """Fetch top 10 YouTube search results for topic keyword."""
    import yt_dlp  # lazy import — mirrors research.py pattern

    ydl_opts = {
        "quiet": True,
        "extract_flat": True,
        "skip_download": True,
        "playlistend": 10,
    }
    query = f"ytsearch10:{topic_keyword}"
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        info = ydl.extract_info(query, download=False)
    entries = info.get("entries", []) if info else []
    return [
        {"title": e.get("title", ""), "description": e.get("description", "") or ""}
        for e in entries[:10]
        if e
    ]
```

**Key detail:** `--flat-playlist` / `extract_flat: True` returns metadata only (no video download). The `description` field may be None for some entries — guard with `or ""`.

### Pattern 3: FLUX.1 Image Generation (established — ProductionAgent)

```python
# Source: ytagent/agents/production.py _generate_flux_still()
def _generate_flux_thumbnail(self, prompt: str, output_path: Path) -> Path | None:
    token = os.getenv(self.config.production.hf_token_env)
    if not token:
        return None
    try:
        from huggingface_hub import InferenceClient
        client = InferenceClient(api_key=token)
        # Thumbnail is landscape 1280x720, not portrait 1080x1920
        image = client.text_to_image(
            prompt=prompt,
            model="black-forest-labs/FLUX.1-schnell",
            width=1280,
            height=720,
        )
        output_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(str(output_path))
        return output_path
    except Exception as e:
        logger.warning(f"[seo_thumbnail] FLUX.1 failed: {e} -- falling back to Pillow")
        return None
```

**FLUX.1-schnell supports width/height parameters via InferenceClient.** The free HuggingFace tier may rate-limit; the Pillow fallback is always available.

### Pattern 4: Pillow Thumbnail Generation (new — extends production.py approach)

Thumbnail is 1280x720 (landscape), not 1080x1920. The dark gradient + centered text pattern from `_generate_pillow_fallback()` applies directly, with these differences:
- Canvas: `Image.new("RGB", (1280, 720))`
- Font size: minimum 80px to ensure readability at 120x68 (mobile preview scale is ~1/10.7)
- Text stroke: `draw.text()` does NOT natively support stroke in all Pillow versions. Use the workaround: draw the text at offsets (x±stroke, y±stroke) in the shadow color first, then draw the main text on top. OR use `font_size` + `stroke_width` parameter (available in Pillow >=8.0, confirmed available at 11.3.0).
- Accent bar: horizontal bar at bottom 15% of image in topic-driven color (red/blue/green/gold)

```python
# Source: Pillow 11.3.0 docs — stroke_width is a supported parameter in draw.text()
from PIL import Image, ImageDraw, ImageFont

def _generate_pillow_thumbnail(self, text: str, output_path: Path, accent_color: tuple) -> Path:
    W, H = 1280, 720
    img = Image.new("RGB", (W, H), (10, 10, 20))  # near-black base
    draw = ImageDraw.Draw(img)

    # Dark gradient (top darker, center slightly lighter)
    for y in range(H):
        t = y / H
        lum = int(10 + t * 20)
        draw.line([(0, y), (W, y)], fill=(lum, lum, lum + 10))

    # Accent bar at bottom
    bar_h = int(H * 0.08)
    draw.rectangle([(0, H - bar_h), (W, H)], fill=accent_color)

    # Bold centered text with stroke
    font = self._load_thumbnail_font(size=90)
    draw.text(
        (W // 2, H // 2),
        text.upper(),
        font=font,
        fill=(255, 255, 255),
        anchor="mm",
        stroke_width=4,
        stroke_fill=(0, 0, 0),
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(output_path), "PNG")
    return output_path
```

### Pattern 5: State Machine Refactor

**Before (current state_machine.py):**
```
QUEUED -> SCRIPTED -> PRODUCED -> THUMBNAILED -> SEO_DONE -> PENDING_APPROVAL
PRODUCED -> FAILED_THUMBNAIL (retry -> PRODUCED)
THUMBNAILED -> FAILED_SEO (retry -> THUMBNAILED)
```

**After (Phase 5 target):**
```
QUEUED -> SCRIPTED -> PRODUCED -> SEO_DONE -> PENDING_APPROVAL
PRODUCED -> FAILED_SEO (retry -> PRODUCED)
```

Changes required:
1. `PipelineState`: remove `THUMBNAILED`, `FAILED_THUMBNAIL`
2. `TRANSITIONS`: remove THUMBNAILED entries; update PRODUCED -> [SEO_DONE, FAILED_SEO]; update FAILED_SEO retry -> PRODUCED
3. `FAILED_STATES`: remove FAILED_THUMBNAIL
4. `STAGE_FAIL_MAP` in orchestrator.py: remove PRODUCED->FAILED_THUMBNAIL, THUMBNAILED->FAILED_SEO; add PRODUCED->FAILED_SEO
5. `PIPELINE_STAGES` in orchestrator.py: remove thumbnail and seo stubs; add single seo_thumbnail stage at PRODUCED->SEO_DONE
6. All tests referencing THUMBNAILED or FAILED_THUMBNAIL must be updated

### Pattern 6: Mock Mode and Fixture

Agent fixture for `$0 dev mode` (no API keys):

```python
# ytagent/agents/fixtures/seo_thumbnail_fixture.json
{
  "content": null,
  "usage": {"input_tokens": 0, "output_tokens": 0},
  "tool_input": {
    "title_a": "The $50B Lie Nobody Talks About",
    "title_b": "How One Decision Bankrupted a $50B Company",
    "description": "The hidden cost of AI training is shocking. Data centers consume 700,000 liters of water per conversation. Follow for more AI disruption stories. #Shorts #AINews #TechScandal",
    "tags": ["AI training cost", "artificial intelligence", "tech scandal", "data centers", "machine learning", "OpenAI", "Google AI", "water usage", "environmental impact", "tech news", "AI documentary", "hidden secrets", "technology", "AI water", "sustainability"],
    "hashtags": ["#Shorts", "#AINews", "#TechScandal"],
    "thumbnail_prompt": "Dramatic cinematic wide shot of massive data center at night, red warning lights, dark atmosphere, fog, high contrast, photorealistic",
    "thumbnail_text": "THE $50B LIE"
  },
  "mock": true
}
```

The fixture structure differs slightly from `base_fixture.json` (which has `content` as a string). `SeoThumbnailAgent` must handle the mock path separately — load the fixture, extract `tool_input` directly, skip the Claude API parsing step.

### Anti-Patterns to Avoid
- **Calling BaseAgent.call() with tools:** BaseAgent.call() does not support the `tools` parameter. Call `self._client.messages.create()` directly with tools — same pattern as ScriptAgent.
- **Importing yt-dlp at module top level:** Causes ImportError in dev environments where yt-dlp is not installed. Use lazy import inside the method, guarded by try/except.
- **Hardcoded thumbnail size 1080x1920:** Thumbnail is landscape 1280x720, not portrait. Don't copy the production.py canvas size.
- **Relying on Pillow stroke via offset hack:** Pillow >=8.0 supports `stroke_width` and `stroke_fill` natively in `draw.text()`. Use it directly; the installed version (11.3.0) supports it.
- **Storing hashtags in description field:** Hashtags should be stored separately in the JSON AND appended to the description string. The approval UI (Phase 6) needs to display them distinctly.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Structured SEO JSON output from Claude | Custom JSON parsing from text response | Claude tool_use with `tool_choice` | Forces schema adherence; no regex fragility |
| Image text readability at small sizes | Custom anti-aliasing or font scaling logic | Pillow stroke_width parameter | Built-in; handles edge rendering correctly |
| YouTube search results | Custom HTTP scraping of youtube.com | yt-dlp `ytsearch10:` | Handles rate limiting, format changes, geo-blocking |
| FLUX.1-schnell API calls | Direct requests to HuggingFace REST | huggingface_hub InferenceClient | Handles auth, retries, image format decoding |
| Topic accent color mapping | ML classifier for topic category | Simple keyword matching dict | 5 categories (crime/scandal, tech/AI, money/finance, politics, default) is sufficient; no ML needed |

---

## Common Pitfalls

### Pitfall 1: yt-dlp description field is None for some entries
**What goes wrong:** `entry.get("description")` returns None (not empty string) for some videos in flat-playlist mode. Passing None to Claude as competitor data causes confusing output.
**Why it happens:** yt-dlp's flat extraction skips description fetching for some entries to save bandwidth.
**How to avoid:** Guard every description access with `or ""`: `e.get("description") or ""`
**Warning signs:** Claude produces titles/tags that don't reference competitor content at all.

### Pitfall 2: FLUX.1-schnell returns portrait image despite width/height params
**What goes wrong:** Some HuggingFace Inference API calls ignore explicit width/height and return a default square/portrait image.
**Why it happens:** Free tier rate limiting may short-circuit the request; some model versions ignore size hints.
**How to avoid:** After `client.text_to_image()`, check `image.size` and resize with Pillow to `(1280, 720)` before applying text overlay.
**Warning signs:** Thumbnail is 512x512 or 1024x576 after FLUX.1 generation.

### Pitfall 3: State machine tests fail on THUMBNAILED references
**What goes wrong:** Removing THUMBNAILED breaks existing test fixtures that create videos at THUMBNAILED state or assert transitions through it.
**Why it happens:** `test_orchestrator.py` has PIPELINE_STAGES tests; `tests/db/test_state_machine.py` may enumerate all states.
**How to avoid:** Do the state machine refactor as the first task (Wave 0/Plan 01) before adding any new agent code. Run full test suite after each state machine change.
**Warning signs:** `ValueError: 'THUMBNAILED' is not a valid PipelineState` in any existing test.

### Pitfall 4: Pillow anchor="mm" not supported on all font types
**What goes wrong:** `draw.text(..., anchor="mm")` raises `ValueError: anchor not supported for non-TrueType fonts`.
**Why it happens:** The `anchor` parameter requires a TrueType font. If `_load_thumbnail_font()` falls back to `ImageFont.load_default()`, anchor fails.
**How to avoid:** Use the same `_load_font()` fallback pattern from production.py. If using default font, compute manual center coordinates instead of anchor="mm".
**Warning signs:** `ValueError: anchor not supported for non-TrueType fonts` during Pillow thumbnail generation.

### Pitfall 5: Title length enforcement is post-generation validation, not pre-generation
**What goes wrong:** Claude generates titles over 70 characters despite the tool_use schema description saying "<=70 chars".
**Why it happens:** JSON Schema `maxLength` on string fields is not universally enforced by Claude — it's advisory. Claude may still produce longer titles.
**How to avoid:** Add a post-tool_use validation step that truncates at the last word boundary before 70 chars, logs a warning, and does NOT fail the pipeline over a minor length overage.
**Warning signs:** Title strings exceeding 70 characters in metadata JSON.

### Pitfall 6: yt-dlp rate-limited or geo-blocked during tests
**What goes wrong:** Live yt-dlp calls in unit tests cause intermittent failures and slow test suite.
**Why it happens:** YouTube actively rate-limits automated search requests.
**How to avoid:** Mock the `_fetch_competitor_titles()` method in tests. Never call yt-dlp live in the test suite. Follow the established mock mode pattern — competitor fetch should be a separate method that can be monkeypatched.
**Warning signs:** Tests pass locally but fail in CI; test durations exceed 30 seconds.

---

## Code Examples

### Metadata JSON output schema
```python
# data/{channel_id}/metadata/{topic_slug}.json
{
    "topic_slug": "hidden-cost-of-ai-training",
    "title_a": "The $50B Lie Nobody Talks About",        # provocative
    "title_b": "How One Decision Bankrupted a $50B Company",  # informational
    "description": "The hidden cost of AI training is shocking. Data centers...",
    "tags": ["AI training cost", "artificial intelligence", ...],  # exactly 15
    "hashtags": ["#Shorts", "#AINews", "#TechScandal"],            # exactly 3
    "thumbnail_prompt": "Dramatic cinematic wide shot...",
    "thumbnail_text": "THE $50B LIE",
    "thumbnail_path": "data/default/thumbnails/hidden-cost-of-ai-training.png",
    "competitor_titles_analyzed": 10,
    "mock": false
}
```

### SeoThumbnailAgent.generate() method signature
```python
def generate(self, video_id: int) -> dict:
    """Generate SEO metadata and thumbnail for a produced video.

    Reads script JSON, fetches competitor titles, calls Claude tool_use,
    generates thumbnail (FLUX.1 or Pillow fallback), saves outputs.

    Returns dict with: metadata_path, thumbnail_path, title_a, title_b, mock.
    Raises FileNotFoundError if script JSON is missing.
    """
```

### Topic-to-accent-color mapping
```python
# Simple keyword-based mapping; no ML required
_ACCENT_COLORS = {
    "crime": (180, 30, 30),      # deep red
    "scandal": (180, 30, 30),
    "fraud": (180, 30, 30),
    "murder": (180, 30, 30),
    "tech": (30, 80, 180),       # electric blue
    "ai": (30, 80, 180),
    "startup": (30, 80, 180),
    "crypto": (30, 180, 100),    # green
    "money": (30, 180, 100),
    "finance": (30, 180, 100),
    "billion": (30, 180, 100),
}
_DEFAULT_ACCENT = (120, 60, 180)  # purple fallback

def _get_accent_color(topic_slug: str) -> tuple:
    slug_lower = topic_slug.lower()
    for keyword, color in _ACCENT_COLORS.items():
        if keyword in slug_lower:
            return color
    return _DEFAULT_ACCENT
```

---

## State of the Art

| Old Approach | Current Approach | When Changed | Impact |
|--------------|------------------|--------------|--------|
| YouTube tags drive video discovery | Tags largely irrelevant; title/description/CTR drive ranking | ~2019 (confirmed D-05) | Don't over-engineer tag research; 15 reasonable tags is sufficient |
| Separate thumbnail and SEO agents (original pipeline design) | Single combined SeoThumbnailAgent | Phase 5 D-01 | Reduces Claude API calls; titles feed directly into thumbnail prompt |
| THUMBNAILED -> SEO_DONE two-step pipeline | PRODUCED -> SEO_DONE single step | Phase 5 D-02 | Simplifies state machine; one fewer state/failure surface |

---

## Open Questions

1. **yt-dlp not installed in current Python environment**
   - What we know: `yt-dlp` is in requirements.txt but absent from the active Python 3.10 env at `C:\Users\antps\AppData\Local\Programs\Python\Python310\python.exe`. `research.py` uses lazy imports so this has not surfaced as a crash.
   - What's unclear: Is the user running from a different venv for production? Or is yt-dlp simply not installed yet?
   - Recommendation: Wave 0 should include a `pip install yt-dlp` step. The lazy import means the agent won't crash in mock mode, but live competitor search will fail at runtime without it.

2. **ImageFont TrueType fallback behavior on this machine**
   - What we know: `ProductionConfig.caption_font` defaults to `C:/Windows/Fonts/arialbd.ttf` and production.py has a try/except fallback to `ImageFont.load_default()`.
   - What's unclear: If arialbd.ttf is missing, `anchor="mm"` will raise ValueError on the default font.
   - Recommendation: `_load_thumbnail_font()` should use the same try/except pattern from production.py, BUT use manual coordinate centering (not anchor="mm") when falling back to default font. Test this path explicitly.

3. **HuggingFace free tier FLUX.1-schnell width/height support**
   - What we know: `InferenceClient.text_to_image()` accepts `width` and `height` parameters. Phase 4 used it for 9:16 scene stills (1080x1920 implied).
   - What's unclear: Whether the free tier honors non-default aspect ratios for FLUX.1-schnell, or if it silently returns default 512x512/1024x1024.
   - Recommendation: Always resize/crop the returned image to exactly 1280x720 after generation. Don't rely on the API returning the correct dimensions.

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Python 3.10 | Runtime | Yes | 3.10.0 | — |
| Pillow | Thumbnail composition | Yes | 11.3.0 | — |
| huggingface_hub | FLUX.1-schnell generation | Yes | 1.4.1 | Pillow fallback |
| anthropic SDK | Claude tool_use | Yes (project dep) | >=0.39.0 | Mock fixture |
| yt-dlp | Competitor title search | No | Not installed | Mock mode skips live search; must install for production |
| C:/Windows/Fonts/arialbd.ttf | Bold thumbnail font | Likely yes (Windows 11) | — | ImageFont.load_default() |

**Missing dependencies with no fallback:**
- None that block execution in mock mode.

**Missing dependencies with fallback:**
- `yt-dlp`: Not installed. In mock mode the competitor fetch is bypassed entirely. For production use, run `pip install yt-dlp`. Include as Wave 0 environment check.

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest 8.x |
| Config file | none (discovered automatically) |
| Quick run command | `python -m pytest tests/agents/test_seo_thumbnail.py -x -q` |
| Full suite command | `python -m pytest -x -q` |

### Phase Requirements -> Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| SEO-01 | yt-dlp search returns list of title/description dicts | unit (mock yt-dlp) | `pytest tests/agents/test_seo_thumbnail.py::test_fetch_competitor_titles_mock -x` | No - Wave 0 |
| SEO-02 | Claude produces 2 title variants, both <=70 chars | unit (fixture) | `pytest tests/agents/test_seo_thumbnail.py::test_title_length_validation -x` | No - Wave 0 |
| SEO-03 | Description has >=150 chars, ends with hashtags | unit (fixture) | `pytest tests/agents/test_seo_thumbnail.py::test_description_format -x` | No - Wave 0 |
| SEO-04 | Metadata has exactly 15 tags, exactly 3 hashtags | unit (fixture) | `pytest tests/agents/test_seo_thumbnail.py::test_tag_and_hashtag_counts -x` | No - Wave 0 |
| SEO-05 | metadata JSON written to correct channel-namespaced path | unit | `pytest tests/agents/test_seo_thumbnail.py::test_metadata_output_path -x` | No - Wave 0 |
| THMB-01 | Thumbnail prompt field present and non-empty in Claude output | unit (fixture) | `pytest tests/agents/test_seo_thumbnail.py::test_thumbnail_prompt_present -x` | No - Wave 0 |
| THMB-02 | FLUX.1 call uses 1280x720; result saved as PNG | unit (mock hf) | `pytest tests/agents/test_seo_thumbnail.py::test_flux_thumbnail_size -x` | No - Wave 0 |
| THMB-03 | Pillow fallback generates 1280x720 PNG with non-zero text | unit | `pytest tests/agents/test_seo_thumbnail.py::test_pillow_thumbnail_generated -x` | No - Wave 0 |
| THMB-04 | Thumbnail text visible at 120x68 (font size >=80) | unit | `pytest tests/agents/test_seo_thumbnail.py::test_thumbnail_font_size -x` | No - Wave 0 |
| THMB-05 | Thumbnail PNG saved to data/{channel_id}/thumbnails/{slug}.png | unit | `pytest tests/agents/test_seo_thumbnail.py::test_thumbnail_output_path -x` | No - Wave 0 |
| D-02 | THUMBNAILED and FAILED_THUMBNAIL removed from PipelineState | unit | `pytest tests/db/ -x -q` | Partial - existing db tests need update |
| D-02 | PRODUCED -> SEO_DONE is a valid transition | unit | `pytest tests/db/test_state_machine.py -x` | Partial - update existing test |
| D-02 | Orchestrator pipeline has one seo_thumbnail stage, not two | unit | `pytest tests/test_orchestrator.py -x` | Partial - update existing test |

### Sampling Rate
- **Per task commit:** `python -m pytest tests/agents/test_seo_thumbnail.py -x -q`
- **Per wave merge:** `python -m pytest -x -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/agents/test_seo_thumbnail.py` — all new SEO/thumbnail tests (10 new tests listed above)
- [ ] `ytagent/agents/fixtures/seo_thumbnail_fixture.json` — mock mode fixture
- [ ] Install yt-dlp: `pip install yt-dlp` — required for live competitor search (mock mode works without it)

---

## Project Constraints (from CLAUDE.md)

| Constraint | Implication for Phase 5 |
|------------|------------------------|
| Python >=3.10, <3.13 | Use `X \| None` union syntax; confirmed on 3.10.0 |
| No Visual Studio — use `node:sqlite` (Node context only) | Python stdlib sqlite3 already in use; no change |
| Platform: Windows 11 native | Font path `C:/Windows/Fonts/arialbd.ttf` is valid; use forward slashes |
| $0 dev/testing | Mock mode mandatory — Pillow fallback thumbnail when no HF_TOKEN; fixture when no ANTHROPIC_API_KEY |
| No AI frameworks (LangChain, CrewAI) | Direct anthropic SDK calls only; tool_use via self._client.messages.create() |
| No ImageMagick | Pillow only for text rendering — already established in production.py |
| Cost: ~$1.74/video for AI clips (production) | FLUX.1 thumbnail is incremental cost — only when HF_TOKEN set |
| TextClip uses Pillow backend | Only relevant to video production; thumbnail is static PNG via Pillow directly |

---

## Sources

### Primary (HIGH confidence)
- `ytagent/agents/script.py` — Tool_use pattern, SCRIPT_TOOL schema structure
- `ytagent/agents/production.py` — FLUX.1 generation, Pillow fallback, lazy import pattern, _load_font(), _generate_pillow_fallback()
- `ytagent/agents/base.py` — BaseAgent API, mock mode detection, cost logging
- `ytagent/db/state_machine.py` — Current THUMBNAILED/FAILED_THUMBNAIL state definitions
- `ytagent/orchestrator.py` — PIPELINE_STAGES, thumbnail/seo stubs to refactor
- `ytagent/tools/filesystem.py` — ensure_channel_dirs, thumbnails/ and metadata/ subdirs confirmed
- `ytagent/agents/fixtures/script_fixture.json` — Input contract for SeoThumbnailAgent
- `ytagent/config/models.py` — ProductionConfig.hf_token_env reuse confirmed
- Pillow 11.3.0 installed in project env — stroke_width/stroke_fill confirmed available in draw.text()
- huggingface_hub 1.4.1 installed — InferenceClient.text_to_image() confirmed available

### Secondary (MEDIUM confidence)
- CLAUDE.md Technology Stack — version recommendations, Windows constraints, lazy import patterns
- Phase 4 CONTEXT.md D-10/D-11 — FLUX.1 and Pillow fallback design decisions

### Tertiary (LOW confidence)
- yt-dlp flat-playlist description field availability — known from Phase 2 research; unverified whether description is reliably returned in ytsearch mode vs channel playlist mode

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all libraries confirmed installed or in existing codebase
- Architecture: HIGH — pattern reuse from ScriptAgent and ProductionAgent is straightforward
- Pitfalls: HIGH — derived from actual codebase behavior, not speculation
- State machine refactor: HIGH — current code fully read; changes are mechanical

**Research date:** 2026-03-28
**Valid until:** 2026-04-28 (yt-dlp and HuggingFace API may change; Pillow is stable)
