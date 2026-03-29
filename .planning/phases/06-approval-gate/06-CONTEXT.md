# Phase 6: Approval Gate - Context

**Gathered:** 2026-03-28
**Status:** Ready for planning

<domain>
## Phase Boundary

Flask-based local web UI where the user reviews produced video packages (video, titles, description, thumbnail, script) and makes approve/reject/discard decisions with quality ratings that feed back into future content generation.

</domain>

<decisions>
## Implementation Decisions

### Claude's Discretion

All implementation decisions were delegated to Claude with the following leanings noted during discussion:

**Review UI Layout:**
- **D-01:** Single-scroll page layout — video player at top, metadata below. Fits the local-only CLI tool philosophy.
- **D-02:** Radio buttons for title variant selection — two variants displayed, user picks one before approving.
- **D-03:** Simple textarea for editable description — pre-filled with generated text, user can tweak before approving. Changes saved to metadata JSON.
- **D-04:** Collapsible script section — tucked away by default since the video player shows the final result.

**Rejection & Feedback Flow:**
- **D-05:** User picks the re-queue stage on reject — dropdown to choose: re-script (QUEUED), re-produce (SCRIPTED), or re-SEO (PRODUCED). Gives control when only one part needs rework.
- **D-06:** Structured checkboxes + free-text feedback — common issue tags (weak hook, bad pacing, wrong tone, poor visuals, SEO mismatch) plus free-text field. Structured data is easier to inject into agent prompts.
- **D-07:** DB injection for feedback — when an agent picks up a rejected video, it queries rejection feedback from DB and includes it in the Claude prompt as "previous attempt feedback."

**Rating System UX:**
- **D-08:** Number dropdown inputs for 1-10 ratings — simple `<select>` elements, no JS required, unambiguous values.
- **D-09:** Ratings required on approve only — matches APPR-07 wording ("rate before publishing"). Reject/discard stays fast.
- **D-10:** Rolling average injection — agent prompt includes rolling average of last N video ratings with guidance like "Focus on improving [lowest dimension]."

**Notification & Polling:**
- **D-11:** Notification only (no auto-browser-open) — plyer desktop popup with terminal bell fallback. User opens browser when ready.
- **D-12:** Queue view for multiple pending videos — list all PENDING_APPROVAL videos, click into each for review. Handles real-world case where videos pile up.
- **D-13:** Persistent Flask server — starts with orchestrator, stays running at localhost:{approval_port}. Always accessible, no lifecycle management.

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Infrastructure (Phase 1)
- `.planning/phases/01-infrastructure-foundation/01-CONTEXT.md` — D-02 (approval at ytagent/approval/), D-05 (ApprovalConfig), D-10 (state machine transitions), D-12 (one video at a time)
- `ytagent/config/models.py` — ApprovalConfig class (port: 5000)
- `ytagent/db/state_machine.py` — PipelineState enum with PENDING_APPROVAL, APPROVED, REJECTED, DISCARDED and transition map
- `ytagent/db/schema.py` — Current DB schema (videos, state_transitions tables). Will need new tables/columns for ratings and rejection feedback.
- `ytagent/orchestrator.py` — PIPELINE_STAGES auto-advances to PENDING_APPROVAL after SEO_DONE

### SEO & Thumbnails (Phase 5)
- `.planning/phases/05-seo-thumbnails/05-CONTEXT.md` — D-07/D-08 (two title variants with distinct tones), D-10-D-13 (thumbnail visual style)

### Requirements
- `.planning/REQUIREMENTS.md` — APPR-01 through APPR-08 define all acceptance criteria for this phase

</canonical_refs>

<code_context>
## Existing Code Insights

### Reusable Assets
- `ytagent/approval/__init__.py` — Empty package, ready for Flask app code
- `ytagent/config/models.py:ApprovalConfig` — Already has `port: int = 5000`
- `ytagent/db/state_machine.py` — Full transition map including PENDING_APPROVAL -> APPROVED/REJECTED/DISCARDED
- `ytagent/orchestrator.py` — Auto-advances to PENDING_APPROVAL, pauses pipeline there

### Established Patterns
- Auto-mock pattern (Phase 1, D-07): agents detect missing API keys, return fixture responses
- Agent dispatch pattern (Phase 3): query channel_id from DB, instantiate agent, call method
- File storage namespacing: `data/{channel_id}/renders/`, `metadata/`, `thumbnails/`
- Pydantic config validation: all config sections validated on load

### Integration Points
- `ytagent/approval/` — Flask app.py, templates/, static/ go here
- `ytagent/db/schema.py` — Needs new table(s) for ratings and rejection feedback
- `ytagent/orchestrator.py` — Needs to start Flask server alongside pipeline processing
- `config.yaml` — approval section already defined (port)

</code_context>

<specifics>
## Specific Ideas

No specific requirements — open to standard approaches. All decisions delegated to Claude's discretion with leanings documented above. Planner and researcher have full flexibility within APPR-01 through APPR-08 requirements.

</specifics>

<deferred>
## Deferred Ideas

None — discussion stayed within phase scope

</deferred>

---

*Phase: 06-approval-gate*
*Context gathered: 2026-03-28*
