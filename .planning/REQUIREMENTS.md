# Requirements: YTAgent

**Defined:** 2026-04-08
**Core Value:** Produce content that YouTube's algorithm treats as authentic, human-directed content -- not AI slop

## v2.0 Requirements

Requirements for local-first pipeline migration. Each maps to roadmap phases.

### LLM Backend

- [x] **LLM-01**: BaseAgent uses OpenAI-compatible SDK targeting LM Studio at configurable URL
- [x] **LLM-02**: ScriptAgent produces structured JSON via response_format JSON Schema (replacing tool_use)
- [x] **LLM-03**: SeoThumbnailAgent produces structured JSON via response_format JSON Schema (replacing tool_use)
- [x] **LLM-04**: Mock mode activates via YTAGENT_MOCK=1 env var (works without any running server)
- [x] **LLM-05**: Retry with exponential backoff on transient OpenAI SDK errors
- [x] **LLM-06**: Cost tracking logs $0.00 for local inference with token counts

### Video Generation

- [ ] **VIDG-01**: wan2gp client wrapper manages session lifecycle (connect, generate, close)
- [ ] **VIDG-02**: ProductionAgent generates one ~10s LTX-2 video clip per script line via wan2gp
- [ ] **VIDG-03**: MoviePy concatenates video clips (replacing still-image compositing) with captions, SFX, CTA
- [ ] **VIDG-04**: Pillow fallback still works when wan2gp is unavailable (preserving $0 dev mode)
- [ ] **VIDG-05**: Video output at 720x1280 (9:16) portrait resolution

### VRAM Orchestration

- [ ] **VRAM-01**: All LLM tasks (script, SEO) complete before video generation starts
- [ ] **VRAM-02**: Orchestrator unloads LM Studio model before starting wan2gp session
- [ ] **VRAM-03**: Graceful fallback if automated unload fails (log warning, continue)

### Config & Dependencies

- [x] **CONF-01**: Config model includes LM Studio settings (url, model name)
- [ ] **CONF-02**: Config model includes wan2gp settings (root_path, model_type, resolution, frames, steps)
- [x] **CONF-03**: requirements.txt adds openai>=1.0.0, removes anthropic as hard dependency
- [x] **CONF-04**: .env template updated with LM_STUDIO_URL, WAN2GP_ROOT, YTAGENT_MOCK

## Future Requirements

Deferred to future release. Tracked but not in current roadmap.

### Upload & Distribution

- **UPLD-01**: YouTube upload with private->public privacy flow + AI disclosure label
- **UPLD-02**: OAuth setup script with browser-based consent flow + automatic token refresh

### Scheduling & Automation

- **SCHD-01**: APScheduler orchestration (video cycles, research refresh, competitor analysis)
- **SCHD-02**: Chat mode for user directives (topic focus, queue override, status review)

### Analytics & Feedback

- **ANAL-01**: Analytics agent with pre-YPP and post-YPP modes
- **ANAL-02**: Competitor analyst agent (weekly reports)
- **ANAL-03**: Performance feedback loop (after 10 videos, insights feed back into agents)

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature | Reason |
|---------|--------|
| Anthropic SDK removal from codebase | Keep as optional fallback; some users may prefer Claude |
| Multi-GPU support | Single consumer GPU target; unnecessary complexity |
| Real-time video generation progress UI | CLI logging sufficient; Flask UI is for approval only |
| wan2gp Gradio API integration | Gradio API is officially broken; Python API only |
| Image-to-video pipeline | Text-to-video sufficient for documentary B-roll; I2V adds complexity with marginal benefit |
| Resolution above 720x1280 | LTX-2 native output; upscaling adds generation time for no Shorts benefit |
| Simultaneous LLM + video generation | Requires multi-GPU or very high VRAM; sequential workflow chosen |

## Traceability

Which phases cover which requirements. Updated during roadmap creation.

| Requirement | Phase | Status |
|-------------|-------|--------|
| LLM-01 | Phase 7 | Complete |
| LLM-02 | Phase 7 | Complete |
| LLM-03 | Phase 7 | Complete |
| LLM-04 | Phase 7 | Complete |
| LLM-05 | Phase 7 | Complete |
| LLM-06 | Phase 7 | Complete |
| CONF-01 | Phase 7 | Complete |
| CONF-03 | Phase 7 | Complete |
| CONF-04 | Phase 7 | Complete |
| VIDG-01 | Phase 8 | Pending |
| VIDG-02 | Phase 8 | Pending |
| VIDG-03 | Phase 8 | Pending |
| VIDG-04 | Phase 8 | Pending |
| VIDG-05 | Phase 8 | Pending |
| CONF-02 | Phase 8 | Pending |
| VRAM-01 | Phase 9 | Pending |
| VRAM-02 | Phase 9 | Pending |
| VRAM-03 | Phase 9 | Pending |

**Coverage:**
- v2.0 requirements: 18 total
- Mapped to phases: 18
- Unmapped: 0 ✓

---
*Requirements defined: 2026-04-08*
*Last updated: 2026-04-08 after roadmap creation*
