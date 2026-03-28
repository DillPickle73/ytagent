---
phase: 5
slug: seo-thumbnails
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-28
---

# Phase 5 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x |
| **Config file** | none (discovered automatically) |
| **Quick run command** | `python -m pytest tests/agents/test_seo_thumbnail.py -x -q` |
| **Full suite command** | `python -m pytest -x -q` |
| **Estimated runtime** | ~15 seconds |

---

## Sampling Rate

- **After every task commit:** Run `python -m pytest tests/agents/test_seo_thumbnail.py -x -q`
- **After every plan wave:** Run `python -m pytest -x -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 15 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 05-01-01 | 01 | 1 | D-02 | unit | `pytest tests/db/test_state_machine.py -x` | Partial | ⬜ pending |
| 05-01-02 | 01 | 1 | D-02 | unit | `pytest tests/test_orchestrator.py -x` | Partial | ⬜ pending |
| 05-01-03 | 01 | 1 | SEO-01 | unit (mock) | `pytest tests/agents/test_seo_thumbnail.py::test_fetch_competitor_titles_mock -x` | ❌ W0 | ⬜ pending |
| 05-01-04 | 01 | 1 | SEO-02 | unit (fixture) | `pytest tests/agents/test_seo_thumbnail.py::test_title_length_validation -x` | ❌ W0 | ⬜ pending |
| 05-01-05 | 01 | 1 | SEO-03 | unit (fixture) | `pytest tests/agents/test_seo_thumbnail.py::test_description_format -x` | ❌ W0 | ⬜ pending |
| 05-01-06 | 01 | 1 | SEO-04 | unit (fixture) | `pytest tests/agents/test_seo_thumbnail.py::test_tag_and_hashtag_counts -x` | ❌ W0 | ⬜ pending |
| 05-01-07 | 01 | 1 | SEO-05 | unit | `pytest tests/agents/test_seo_thumbnail.py::test_metadata_output_path -x` | ❌ W0 | ⬜ pending |
| 05-02-01 | 02 | 1 | THMB-01 | unit (fixture) | `pytest tests/agents/test_seo_thumbnail.py::test_thumbnail_prompt_present -x` | ❌ W0 | ⬜ pending |
| 05-02-02 | 02 | 1 | THMB-02 | unit (mock hf) | `pytest tests/agents/test_seo_thumbnail.py::test_flux_thumbnail_size -x` | ❌ W0 | ⬜ pending |
| 05-02-03 | 02 | 1 | THMB-03 | unit | `pytest tests/agents/test_seo_thumbnail.py::test_pillow_thumbnail_generated -x` | ❌ W0 | ⬜ pending |
| 05-02-04 | 02 | 1 | THMB-04 | unit | `pytest tests/agents/test_seo_thumbnail.py::test_thumbnail_font_size -x` | ❌ W0 | ⬜ pending |
| 05-02-05 | 02 | 1 | THMB-05 | unit | `pytest tests/agents/test_seo_thumbnail.py::test_thumbnail_output_path -x` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/agents/test_seo_thumbnail.py` — stubs for all 10 SEO/THMB requirement tests
- [ ] `ytagent/agents/fixtures/seo_thumbnail_fixture.json` — mock mode fixture for SeoThumbnailAgent
- [ ] Install yt-dlp: `pip install yt-dlp` — required for live competitor search (mock mode works without)

*Existing test infrastructure (pytest, conftest) already in place from Phase 1-4.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| Thumbnail text readable at 120x68 px | THMB-04 | Visual readability is subjective | Generate thumbnail, resize to 120x68, visually confirm text is legible |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 15s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
