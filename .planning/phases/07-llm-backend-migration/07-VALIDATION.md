---
phase: 7
slug: llm-backend-migration
status: draft
nyquist_compliant: false
wave_0_complete: false
created: 2026-04-10
---

# Phase 7 — Validation Strategy

> Per-phase validation contract for feedback sampling during execution.

---

## Test Infrastructure

| Property | Value |
|----------|-------|
| **Framework** | pytest 8.x |
| **Config file** | `pytest.ini` (testpaths=tests, pythonpath=.) |
| **Quick run command** | `pytest tests/agents/test_base.py -x` |
| **Full suite command** | `pytest tests/ -x` |
| **Estimated runtime** | ~5 seconds |

---

## Sampling Rate

- **After every task commit:** Run `pytest tests/agents/test_base.py -x`
- **After every plan wave:** Run `pytest tests/ -x`
- **Before `/gsd-verify-work`:** Full suite must be green
- **Max feedback latency:** 5 seconds

---

## Per-Task Verification Map

| Task ID | Plan | Wave | Requirement | Threat Ref | Secure Behavior | Test Type | Automated Command | File Exists | Status |
|---------|------|------|-------------|------------|-----------------|-----------|-------------------|-------------|--------|
| 07-01-01 | 01 | 1 | LLM-01 | — | N/A | unit | `pytest tests/agents/test_base.py::test_client_uses_lm_studio_url -x` | ❌ W0 | ⬜ pending |
| 07-01-02 | 01 | 1 | LLM-04 | — | N/A | unit | `pytest tests/agents/test_base.py::test_mock_mode_env_var -x` | ❌ W0 | ⬜ pending |
| 07-01-03 | 01 | 1 | LLM-05 | — | N/A | unit | `pytest tests/agents/test_base.py::test_retry_logic -x` | ✅ (needs update) | ⬜ pending |
| 07-01-04 | 01 | 1 | LLM-06 | — | N/A | unit | `pytest tests/agents/test_base.py::test_cost_log -x` | ✅ (needs update) | ⬜ pending |
| 07-02-01 | 02 | 2 | LLM-02 | — | N/A | unit | `pytest tests/agents/test_script.py -x -k mock` | ✅ (needs update) | ⬜ pending |
| 07-02-02 | 02 | 2 | LLM-03 | — | N/A | unit | `pytest tests/agents/test_seo_thumbnail.py -x -k mock` | ✅ (needs update) | ⬜ pending |
| 07-03-01 | 03 | 1 | CONF-01 | — | N/A | unit | `pytest tests/config/test_loader.py -x` | ✅ (needs update) | ⬜ pending |
| 07-03-02 | 03 | 1 | CONF-03 | — | N/A | manual | inspect `requirements.txt` | — | ⬜ pending |
| 07-03-03 | 03 | 1 | CONF-04 | — | N/A | manual | inspect `.env.example` | — | ⬜ pending |

*Status: ⬜ pending · ✅ green · ❌ red · ⚠️ flaky*

---

## Wave 0 Requirements

- [ ] `tests/agents/test_base.py` — add `test_client_uses_lm_studio_url`, `test_mock_mode_env_var` stubs (LLM-01, LLM-04)
- [ ] `tests/conftest.py` — add `autouse` fixture setting `YTAGENT_MOCK=1` and deleting `ANTHROPIC_API_KEY`

*Existing test files exist and need import/assertion updates, not new files — except the two new test functions above.*

---

## Manual-Only Verifications

| Behavior | Requirement | Why Manual | Test Instructions |
|----------|-------------|------------|-------------------|
| `requirements.txt` has `openai`, `anthropic` is commented | CONF-03 | File content inspection | Check `openai>=1.0.0` present, `anthropic` line commented or marked optional |
| `.env.example` has `LM_STUDIO_URL` and `YTAGENT_MOCK` | CONF-04 | File content inspection | Verify both env vars present with example values |

---

## Validation Sign-Off

- [ ] All tasks have `<automated>` verify or Wave 0 dependencies
- [ ] Sampling continuity: no 3 consecutive tasks without automated verify
- [ ] Wave 0 covers all MISSING references
- [ ] No watch-mode flags
- [ ] Feedback latency < 5s
- [ ] `nyquist_compliant: true` set in frontmatter

**Approval:** pending
