---
phase: 2
slug: research-agent
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-03-24
---

# Phase 2 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x |
| **Config file** | `pyproject.toml` or `pytest.ini` (Wave 0 creates if missing) |
| **Quick run command** | `python -m pytest tests/agents/test_research.py -x -q` |
| **Full suite command** | `python -m pytest tests/ -x -q` |
| **Estimated runtime** | ~10 seconds |

---

## Sampling Rate

- **After every task commit:** Run `python -m pytest tests/agents/test_research.py -x -q`
- **After every plan wave:** Run `python -m pytest tests/ -x -q`
- **Before `/gsd:verify-work`:** Full suite must be green
- **Max feedback latency:** 10 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|-----------|-------------------|-------------|--------|
| 02-01-01 | 01 | 1 | RSCH-01 | unit | `python -m pytest tests/agents/test_research_competitor.py -x -q` | ❌ W0 | ⬜ pending |
| 02-01-02 | 01 | 1 | RSCH-02 | unit | `python -m pytest tests/agents/test_research_trends.py -x -q` | ❌ W0 | ⬜ pending |
| 02-01-03 | 01 | 1 | RSCH-03 | unit | `python -m pytest tests/agents/test_research_scoring.py -x -q` | ❌ W0 | ⬜ pending |
| 02-02-01 | 02 | 2 | RSCH-04 | unit | `python -m pytest tests/agents/test_research_dedup.py -x -q` | ❌ W0 | ⬜ pending |
| 02-02-02 | 02 | 2 | RSCH-05 | unit | `python -m pytest tests/agents/test_research_output.py -x -q` | ❌ W0 | ⬜ pending |
| 02-02-03 | 02 | 2 | RSCH-06 | unit | `python -m pytest tests/agents/test_research_fallback.py -x -q` | ❌ W0 | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/agents/test_research_competitor.py` — stubs for RSCH-01 (competitor scraping)
- [ ] `tests/agents/test_research_trends.py` — stubs for RSCH-02 (trend discovery + fallback)
- [ ] `tests/agents/test_research_scoring.py` — stubs for RSCH-03 (topic scoring)
- [ ] `tests/agents/test_research_dedup.py` — stubs for RSCH-04 (deduplication)
- [ ] `tests/agents/test_research_output.py` — stubs for RSCH-05 (output queue)
- [ ] `tests/agents/test_research_fallback.py` — stubs for RSCH-06 (fallback chain logging)
- [ ] `tests/conftest.py` — shared fixtures (extend existing if present)

*Existing Phase 1 test infrastructure may cover conftest — verify before creating.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| pytrends live fallback | RSCH-02 | Requires network + pytrends being down | 1. Disconnect network or block pytrends endpoint. 2. Run research agent. 3. Verify yt-dlp fallback triggers and logs failure. |
| yt-dlp live channel scraping | RSCH-01 | Rate limiting, network-dependent | 1. Configure seed channels in config.yaml. 2. Run research agent. 3. Verify metadata extracted for real videos. |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 10s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
