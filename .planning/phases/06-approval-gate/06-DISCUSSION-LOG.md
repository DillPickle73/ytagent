# Phase 6: Approval Gate - Discussion Log

> **Audit trail only.** Do not use as input to planning, research, or execution agents.
> Decisions are captured in CONTEXT.md — this log preserves the alternatives considered.

**Date:** 2026-03-28
**Phase:** 06-approval-gate
**Areas discussed:** Review UI Layout, Rejection & Feedback Flow, Rating System UX, Notification & Polling

---

## Review UI Layout

### Page Structure

| Option | Description | Selected |
|--------|-------------|----------|
| Single scroll | Everything on one page: video player at top, metadata below | ✓ (Claude's discretion) |
| Two-column | Video player + thumbnail left, metadata right | |
| You decide | Claude picks best layout | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward single scroll — matches local-only CLI tool philosophy from PROJECT.md

### Title Selection

| Option | Description | Selected |
|--------|-------------|----------|
| Radio buttons | Two variants displayed side-by-side with radio selection | ✓ (Claude's discretion) |
| A/B cards | Each title in its own styled card, click to select | |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward radio buttons — clear, functional

### Description Editability

| Option | Description | Selected |
|--------|-------------|----------|
| Simple textarea | Pre-filled, user can tweak before approving | ✓ (Claude's discretion) |
| Just display | Read-only, editing via reject and re-generate | |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward simple textarea — APPR-02 explicitly says "editable description"

### Script Prominence

| Option | Description | Selected |
|--------|-------------|----------|
| Collapsible section | Script tucked away, video player is primary | ✓ (Claude's discretion) |
| Always visible | Full script shown below video | |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward collapsible — video player already shows the final result

---

## Rejection & Feedback Flow

### Re-queue Stage

| Option | Description | Selected |
|--------|-------------|----------|
| Script stage only | Always re-queues to QUEUED for full re-script | |
| User picks the stage | Dropdown: re-script, re-produce, or re-SEO | ✓ (Claude's discretion) |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward user picks stage — more useful when only thumbnail or SEO needs rework

### Feedback Format

| Option | Description | Selected |
|--------|-------------|----------|
| Free-text only | Single textarea for feedback | |
| Structured + free-text | Checkboxes for common issues plus free-text | ✓ (Claude's discretion) |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward structured + free-text — structured tags easier to inject into agent prompts

### Feedback Delivery to Agents

| Option | Description | Selected |
|--------|-------------|----------|
| DB injection | Agent queries rejection feedback from DB, includes in prompt | ✓ (Claude's discretion) |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Natural fit — agents already query DB for context

---

## Rating System UX

### Input Method

| Option | Description | Selected |
|--------|-------------|----------|
| Sliders | Visual, quick to set | |
| Number dropdowns | Simple `<select>` elements, no JS needed | ✓ (Claude's discretion) |
| Star/dot rating | Click Nth star out of 10 | |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward number dropdowns — simplest, no JS required, unambiguous

### When Required

| Option | Description | Selected |
|--------|-------------|----------|
| Approve only | Matches APPR-07 wording | ✓ (Claude's discretion) |
| Always required | Builds dataset of "bad" ratings too | |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward approve only — keeps reject/discard fast

### Injection into Agent Context

| Option | Description | Selected |
|--------|-------------|----------|
| Rolling average | Prompt includes average of last N ratings with guidance | ✓ (Claude's discretion) |
| Per-video history | Agent sees last 5 individual ratings with notes | |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward rolling average — concise prompt injection, doesn't bloat context

---

## Notification & Polling

### Browser Launch

| Option | Description | Selected |
|--------|-------------|----------|
| Auto-open | webbrowser.open() on PENDING_APPROVAL | |
| Notification only | plyer popup with link, user opens when ready | ✓ (Claude's discretion) |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward notification only — less intrusive

### Multiple Pending Videos

| Option | Description | Selected |
|--------|-------------|----------|
| One at a time | Single pending video view | |
| Queue view | List all PENDING_APPROVAL videos, click into each | ✓ (Claude's discretion) |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward queue view — handles real-world pileup with minimal extra work

### Server Lifecycle

| Option | Description | Selected |
|--------|-------------|----------|
| Persistent | Starts with orchestrator, stays running | ✓ (Claude's discretion) |
| On-demand | Spins up only when video reaches PENDING_APPROVAL | |
| You decide | Claude picks | ✓ (user selected) |

**User's choice:** You decide
**Notes:** Claude leans toward persistent — simpler, no lifecycle management

---

## Claude's Discretion

All 13 decisions (D-01 through D-13) were delegated to Claude's discretion by the user. Leanings documented in each section above and formalized in CONTEXT.md.

## Deferred Ideas

None — discussion stayed within phase scope.
