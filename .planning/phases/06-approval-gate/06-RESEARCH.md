# Phase 6: Approval Gate - Research

**Researched:** 2026-03-28
**Domain:** Flask local web UI, SQLite schema extension, desktop notifications (plyer), HTTP video serving
**Confidence:** HIGH

## Summary

Phase 6 builds a Flask-based human-in-the-loop approval gate that sits at the end of the pipeline after SEO_DONE. The system is almost entirely pre-decided: the UI-SPEC (06-UI-SPEC.md) defines every route, interaction contract, copy, color, and typography rule. The state machine already has PENDING_APPROVAL, APPROVED, REJECTED, DISCARDED states and transitions. The code target (`ytagent/approval/`) is an empty package ready to receive `app.py` and Jinja2 templates.

The three novel problems this phase must solve are: (1) extending the DB schema with two new tables for ratings and rejection feedback, (2) serving local MP4/PNG files over HTTP with proper byte-range support for the `<video>` element, and (3) firing a plyer desktop notification on Windows 11 when a video reaches PENDING_APPROVAL. Everything else — routing, form submission, state transitions, flash messages — follows standard Flask patterns already proven in the ecosystem.

The UI-SPEC is authoritative and must be followed exactly. No design decisions remain open. The planner should treat the UI-SPEC as a locked specification equivalent to a CONTEXT.md decision.

**Primary recommendation:** Build `ytagent/approval/app.py` as a Flask application factory (create_app pattern), add two new DB tables in schema.py, implement byte-range video serving, and wire the plyer notification into the orchestrator's post-advance-state path.

---

<user_constraints>
## User Constraints (from CONTEXT.md)

### Locked Decisions

All implementation decisions were delegated to Claude with the following leanings noted during discussion:

**Review UI Layout:**
- D-01: Single-scroll page layout — video player at top, metadata below. Fits the local-only CLI tool philosophy.
- D-02: Radio buttons for title variant selection — two variants displayed, user picks one before approving.
- D-03: Simple textarea for editable description — pre-filled with generated text, user can tweak before approving. Changes saved to metadata JSON.
- D-04: Collapsible script section — tucked away by default since the video player shows the final result.

**Rejection & Feedback Flow:**
- D-05: User picks the re-queue stage on reject — dropdown to choose: re-script (QUEUED), re-produce (SCRIPTED), or re-SEO (PRODUCED).
- D-06: Structured checkboxes + free-text feedback — issue tags: weak_hook, bad_pacing, wrong_tone, poor_visuals, seo_mismatch.
- D-07: DB injection for feedback — rejected video agents query rejection feedback from DB and include it in Claude prompt.

**Rating System UX:**
- D-08: Number dropdown inputs for 1-10 ratings — `<select>` elements, no JS required.
- D-09: Ratings required on approve only — reject/discard stays fast.
- D-10: Rolling average injection — agent prompt includes rolling average of last N video ratings.

**Notification & Polling:**
- D-11: Notification only (no auto-browser-open) — plyer desktop popup with terminal bell fallback.
- D-12: Queue view for multiple pending videos — list all PENDING_APPROVAL videos.
- D-13: Persistent Flask server — starts with orchestrator, stays running at localhost:{approval_port}.

### Claude's Discretion

No areas explicitly left open — all decisions from discussion are documented above.

### Deferred Ideas (OUT OF SCOPE)

None — discussion stayed within phase scope.
</user_constraints>

---

<phase_requirements>
## Phase Requirements

| ID | Description | Research Support |
|----|-------------|------------------|
| APPR-01 | Flask server starts at localhost:{approval_port} displaying video package | Flask application factory pattern; ApprovalConfig.port=5000 already in config.yaml |
| APPR-02 | UI shows: video player, both title variants, editable description, thumbnail, script text | UI-SPEC defines exact HTML structure for /review/<video_id> route |
| APPR-03 | Approve button advances pipeline state and logs selected title to DB | advance_state() already handles PENDING_APPROVAL -> APPROVED; need to store selected_title on videos row or new column |
| APPR-04 | Reject button saves written feedback and re-queues to specified stage | New rejection_feedback table; advance_state to REJECTED then re-advance to QUEUED/SCRIPTED/PRODUCED |
| APPR-05 | Discard button kills video without re-queuing | advance_state to DISCARDED; no further transition needed |
| APPR-06 | Terminal notification when approval is ready (plyer popup + bell fallback) | plyer.notification.notify() on Windows; called from orchestrator after advancing to PENDING_APPROVAL |
| APPR-07 | Approval UI requires rating before approving: hook (1-10), retention (1-10), uniqueness (1-10) | New video_ratings table; server-side validation before state transition |
| APPR-08 | Ratings stored in DB and injected into future agent context | video_ratings table queried by script/SEO agents; rolling average computed at query time |
</phase_requirements>

---

## Standard Stack

### Core
| Library | Version | Purpose | Why Standard |
|---------|---------|---------|--------------|
| Flask | >=3.0 | Web framework for approval UI | Already in requirements.txt; official choice per CLAUDE.md |
| Jinja2 | (Flask dependency) | HTML templating | Bundled with Flask; inline CSS per UI-SPEC zero-CDN requirement |
| sqlite3 | stdlib | DB access for ratings/feedback | Already used throughout project; no new dependency |
| plyer | >=2.1.0 | Desktop notifications | Already in requirements.txt; plyer.notification.notify() |

### Supporting
| Library | Version | Purpose | When to Use |
|---------|---------|---------|-------------|
| loguru | >=0.7 | Logging within Flask routes | Already used throughout; log approve/reject/discard actions |
| pathlib | stdlib | Resolve local file paths for media serving | Already used; needed for /media/<path> route validation |

### Alternatives Considered
| Instead of | Could Use | Tradeoff |
|------------|-----------|----------|
| Plain HTML + inline CSS | Bootstrap/Tailwind | UI-SPEC mandates zero external assets; no CDN allowed |
| plyer | win11toast | win11toast is better on Win11 but adds a dependency not in requirements.txt; plyer is already declared |
| Flask test_client | pytest-flask plugin | test_client built into Flask is sufficient; pytest-flask adds no value for this project's test scope |

**Installation:** All dependencies already declared in requirements.txt. No new packages needed.

---

## Architecture Patterns

### Recommended Project Structure
```
ytagent/approval/
├── __init__.py          # Already exists (empty)
├── app.py               # Flask application factory (create_app)
└── templates/
    ├── base.html        # Shared layout: style block, flash messages
    ├── queue.html       # GET / — list PENDING_APPROVAL videos
    └── review.html      # GET /review/<video_id> — full review form
```

No `static/` directory — all CSS is inlined in `base.html` per UI-SPEC zero-CDN requirement.

### Pattern 1: Flask Application Factory
**What:** `create_app(conn, config)` returns a configured Flask app. Receives db connection and AppConfig at construction time. Stores them on `app.config` for access within route handlers.
**When to use:** Always — allows test_client() injection in tests without global state.
**Example:**
```python
# Source: https://flask.palletsprojects.com/en/stable/patterns/appfactories/
def create_app(conn: sqlite3.Connection, config: AppConfig) -> Flask:
    app = Flask(__name__, template_folder="templates")
    app.secret_key = "ytagent-approval-local"  # local-only, not security-sensitive
    app.config["CONN"] = conn
    app.config["APP_CONFIG"] = config

    @app.route("/")
    def queue():
        ...

    return app
```

### Pattern 2: Flask test_client for unit tests
**What:** `app.test_client()` makes HTTP requests to routes without a live server. Use the application factory pattern so tests inject an in-memory DB connection.
**When to use:** All route tests.
**Example:**
```python
# Source: https://flask.palletsprojects.com/en/stable/testing/
@pytest.fixture
def approval_app(conn):
    from ytagent.approval.app import create_app
    from ytagent.config.models import AppConfig
    app = create_app(conn, AppConfig())
    app.config["TESTING"] = True
    return app

@pytest.fixture
def client(approval_app):
    return approval_app.test_client()
```

### Pattern 3: Byte-range video serving
**What:** HTML5 `<video>` elements require the server to honour HTTP Range requests for seeking. Plain `send_file()` returns 200 with full content — seeking breaks. Must handle the `Range` header and return 206 Partial Content.
**When to use:** `/media/<path:filepath>` route for `.mp4` files.
**Example:**
```python
# Source: https://www.pythontutorials.net/blog/streaming-video-files-using-flask/
@app.route("/media/<path:filepath>")
def media(filepath):
    full_path = Path("data") / filepath
    # Validate path stays within data/
    full_path = full_path.resolve()
    data_root = Path("data").resolve()
    if not str(full_path).startswith(str(data_root)):
        abort(403)
    range_header = request.headers.get("Range")
    if range_header:
        # Parse "bytes=start-end" and return 206 Partial Content
        ...
    return send_file(full_path, mimetype="video/mp4")
```

### Pattern 4: Flash messages in Jinja2 (no CDN)
**What:** Flask `flash()` + `get_flashed_messages()` in base template. Styled with inline CSS.
**When to use:** After every approve/reject/discard POST redirect.
**Example:**
```jinja2
{# Source: https://flask.palletsprojects.com/en/stable/patterns/flashing/ #}
{% with messages = get_flashed_messages() %}
  {% if messages %}
    <div style="background:#22c55e; color:#1a1a1a; padding:8px 16px; margin-bottom:16px;">
      {% for msg in messages %}{{ msg }}{% endfor %}
    </div>
  {% endif %}
{% endwith %}
```

### Pattern 5: Plyer desktop notification with bell fallback
**What:** Attempt `plyer.notification.notify()` and catch any exception (plyer can fail silently on some Windows configurations). Always emit a terminal bell as fallback.
**When to use:** In orchestrator after `advance_state(video_id, PENDING_APPROVAL)`.
**Example:**
```python
def notify_approval_ready(topic_slug: str) -> None:
    print("\a", end="", flush=True)  # terminal bell — always fires
    try:
        from plyer import notification
        notification.notify(
            title="YTAgent: Review Ready",
            message=f"Video '{topic_slug}' is waiting for approval.",
            app_name="YTAgent",
            timeout=10,
        )
    except Exception as exc:  # noqa: BLE001
        logger.debug(f"[notify] plyer notification failed: {exc}")
```

### Pattern 6: Re-queue on reject
**What:** The REJECTED state transition in the existing state machine only allows REJECTED -> QUEUED. But D-05 requires re-queuing to SCRIPTED or PRODUCED as well. This means the reject flow must: (1) advance to REJECTED, (2) immediately advance again to the user-chosen target state.
**When to use:** `/reject/<video_id>` POST handler.

The existing TRANSITIONS dict has `REJECTED: [QUEUED]` — this covers QUEUED only. To allow SCRIPTED and PRODUCED targets, the transitions dict needs extending OR the reject handler bypasses the state machine guard using direct SQL. The cleaner option is to extend TRANSITIONS.

### Anti-Patterns to Avoid
- **Storing db connection in Flask `g`:** This project's db connection is created at startup and shared — use `app.config["CONN"]` not Flask's per-request `g`.
- **Using `send_file` without path traversal guard:** `/media/<path:filepath>` could serve any file if not validated. Always resolve and check prefix against `data/`.
- **Blocking the Flask thread with plyer:** Call `notify_approval_ready()` from orchestrator before returning, not inside a Flask route. Flask is single-threaded in dev mode.
- **Requiring ratings on reject/discard forms:** D-09 is explicit — ratings only on approve.
- **Inline `<script>` for the reject panel toggle:** UI-SPEC says "minimal JS class toggle" or `<details open>`. Prefer `<details>` HTML element to keep the page JS-free.

---

## DB Schema Extensions Required

Two new tables are needed. Neither touches existing tables (no migration of existing data).

### Table: video_ratings
```sql
CREATE TABLE IF NOT EXISTS video_ratings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id        INTEGER NOT NULL REFERENCES videos(id),
    channel_id      TEXT    NOT NULL,
    rating_hook     INTEGER NOT NULL CHECK (rating_hook BETWEEN 1 AND 10),
    rating_retention INTEGER NOT NULL CHECK (rating_retention BETWEEN 1 AND 10),
    rating_uniqueness INTEGER NOT NULL CHECK (rating_uniqueness BETWEEN 1 AND 10),
    ts              TEXT    NOT NULL DEFAULT (datetime('now'))
)
```

### Table: rejection_feedback
```sql
CREATE TABLE IF NOT EXISTS rejection_feedback (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id    INTEGER NOT NULL REFERENCES videos(id),
    channel_id  TEXT    NOT NULL,
    requeue_to  TEXT    NOT NULL,   -- 'QUEUED', 'SCRIPTED', or 'PRODUCED'
    issues      TEXT,               -- JSON array of issue tag strings
    freetext    TEXT,
    ts          TEXT    NOT NULL DEFAULT (datetime('now'))
)
```

Both tables follow the existing schema conventions: channel_id column, AUTOINCREMENT pk, datetime('now') default for ts, FOREIGN KEY to videos(id).

### videos table: selected_title column
APPR-03 requires logging the selected title to DB. The existing `videos` table has no title column. Options:
1. Add `selected_title TEXT` column to videos table (ALTER TABLE in schema migration, or add to CREATE_VIDEOS and delete/recreate DB for dev)
2. Store in metadata JSON (already at `data/{channel_id}/metadata/{slug}.json`)

Recommendation: Add `selected_title TEXT` column to videos table via ALTER TABLE migration. The metadata JSON approach is fragile if the file path changes. A DB column is queryable and explicit.

---

## Don't Hand-Roll

| Problem | Don't Build | Use Instead | Why |
|---------|-------------|-------------|-----|
| Session-based flash messages | Custom cookie/localStorage flash system | Flask `flash()` + `get_flashed_messages()` | Built into Flask; single-request lifetime is exactly what post-redirect-get needs |
| File type detection for media route | Custom MIME type map | `send_file()` with explicit `mimetype="video/mp4"` / `"image/png"` | Flask handles Content-Type headers; only two types needed |
| Rolling average computation | Pandas/numpy | SQL AVG() in SELECT query | One-liner SQL; no library overhead |
| Form validation | WTForms or pydantic | Server-side Python checks on POST data | Three fields, simple integer range check — WTForms adds 0 value here |

**Key insight:** This phase has almost no novel algorithmic work. Every non-trivial piece (state machine, DB, config) is already built. The planner's task is wiring, not inventing.

---

## State Machine Gap: REJECTED -> SCRIPTED/PRODUCED

The existing TRANSITIONS dict only allows `REJECTED -> [QUEUED]`. D-05 requires re-queuing to SCRIPTED or PRODUCED. This is a required change to `state_machine.py`.

**Change needed:**
```python
# In state_machine.py TRANSITIONS dict
PipelineState.REJECTED: [PipelineState.QUEUED, PipelineState.SCRIPTED, PipelineState.PRODUCED],
```

This is a one-line change but must be in the plan as an explicit task — otherwise the reject flow will raise `ValueError: Invalid transition REJECTED -> SCRIPTED`.

---

## Context Injection for Ratings and Rejection Feedback (APPR-08, D-07, D-10)

Both the ScriptAgent and SeoThumbnailAgent need access to historical ratings and rejection feedback. The plan must include changes to these agents to query the new tables.

### Rolling average query (for D-10)
```sql
SELECT
    AVG(rating_hook)       AS avg_hook,
    AVG(rating_retention)  AS avg_retention,
    AVG(rating_uniqueness) AS avg_uniqueness
FROM video_ratings
WHERE channel_id = ?
ORDER BY ts DESC
LIMIT 10
```

### Rejection feedback query (for D-07)
```sql
SELECT requeue_to, issues, freetext
FROM rejection_feedback
WHERE video_id = ?
ORDER BY ts DESC
LIMIT 1
```

Agents should call these helpers at the top of their `generate()`/`generate_metadata()` methods and append the result to their system prompt context block. When no data exists yet (first few videos), the query returns NULL/empty — agents must handle this gracefully (inject nothing rather than crashing).

---

## Common Pitfalls

### Pitfall 1: HTML5 video seeking broken
**What goes wrong:** `<video>` element can't seek past the initially buffered portion.
**Why it happens:** Browser sends `Range: bytes=X-Y` request; `send_file()` returns 200 with full content instead of 206 Partial Content. Chrome/Firefox then refuse to seek.
**How to avoid:** Implement proper byte-range handling in the `/media/` route. Read file in chunks, return 206 with `Content-Range` header.
**Warning signs:** Video plays from beginning but timeline scrubbing does nothing or resets to start.

### Pitfall 2: Path traversal via /media route
**What goes wrong:** Attacker (or bug) passes `../../etc/passwd` as filepath — Flask serves it.
**Why it happens:** Flask's `<path:filepath>` converter does not prevent `..` sequences.
**How to avoid:** `resolved_path.resolve()` then assert `str(resolved).startswith(str(data_root.resolve()))`. Raise 403 if check fails.
**Warning signs:** Any file outside `data/` directory being served.

### Pitfall 3: Flask dev server is single-threaded — blocking plyer call
**What goes wrong:** If plyer is called inside a Flask request handler on Windows, and the notification system hangs, the request never completes.
**Why it happens:** Flask dev server (`app.run()`) handles one request at a time. A blocking system call in a route handler stalls the server.
**How to avoid:** Notifications are fired from the orchestrator (outside Flask), not from Flask routes. The orchestrator runs in its own context.
**Warning signs:** POST to `/approve/` hangs indefinitely.

### Pitfall 4: REJECTED -> SCRIPTED transition raises ValueError
**What goes wrong:** Reject handler calls `advance_state(video_id, SCRIPTED)` after advancing to REJECTED. State machine raises ValueError because REJECTED -> SCRIPTED is not in TRANSITIONS.
**Why it happens:** TRANSITIONS was set up in Phase 1 before D-05 existed.
**How to avoid:** Update TRANSITIONS as noted in the State Machine Gap section above.
**Warning signs:** 500 error on reject form submission with re-queue to "Re-produce".

### Pitfall 5: In-memory test DB connection vs. Flask app.config
**What goes wrong:** Test creates an in-memory DB, passes it to `create_app()`, then Flask routes open a new connection internally — seeing a different empty DB.
**Why it happens:** If routes call `sqlite3.connect(db_path)` instead of using the injected connection.
**How to avoid:** Routes must exclusively use `app.config["CONN"]` — the connection injected at factory time. Never re-connect inside a route handler.
**Warning signs:** Test inserts a video, then GET /review/<id> returns 404 despite the video existing.

### Pitfall 6: plyer import at module level crashes $0 dev mode
**What goes wrong:** `import plyer` at the top of a module fails if plyer is not installed in the test environment, blocking all tests.
**Why it happens:** plyer is a platform-specific package that may not be available everywhere.
**How to avoid:** Lazy import plyer inside `notify_approval_ready()`, matching the lazy import pattern used throughout this codebase (kokoro, whisper, moviepy all use lazy imports).
**Warning signs:** `ModuleNotFoundError: No module named 'plyer'` on `pytest` collection.

---

## Code Examples

### Rolling average query for agent injection
```python
# Source: project pattern (metrics/structure_log precedent in schema.py)
def get_rating_averages(conn: sqlite3.Connection, channel_id: str, n: int = 10) -> dict | None:
    row = conn.execute(
        """
        SELECT
            AVG(rating_hook)       AS avg_hook,
            AVG(rating_retention)  AS avg_retention,
            AVG(rating_uniqueness) AS avg_uniqueness,
            COUNT(*)               AS sample_size
        FROM (
            SELECT rating_hook, rating_retention, rating_uniqueness
            FROM video_ratings
            WHERE channel_id = ?
            ORDER BY ts DESC
            LIMIT ?
        )
        """,
        (channel_id, n),
    ).fetchone()
    if row is None or row["sample_size"] == 0:
        return None
    return dict(row)
```

### Approve POST handler skeleton
```python
# Source: https://flask.palletsprojects.com/en/stable/testing/
@app.route("/approve/<int:video_id>", methods=["POST"])
def approve(video_id):
    conn = current_app.config["CONN"]
    title = request.form.get("selected_title")
    r_hook = request.form.get("rating_hook")
    r_retention = request.form.get("rating_retention")
    r_uniqueness = request.form.get("rating_uniqueness")

    errors = []
    if not title:
        errors.append("Select a title variant before approving.")
    if not all([r_hook, r_retention, r_uniqueness]):
        errors.append("All three ratings are required before approving.")

    if errors:
        # Re-render review page with errors
        ...

    # Store ratings
    ch = conn.execute("SELECT channel_id FROM videos WHERE id=?", (video_id,)).fetchone()["channel_id"]
    conn.execute(
        "INSERT INTO video_ratings (video_id, channel_id, rating_hook, rating_retention, rating_uniqueness) VALUES (?,?,?,?,?)",
        (video_id, ch, int(r_hook), int(r_retention), int(r_uniqueness)),
    )
    # Store selected title
    conn.execute("UPDATE videos SET selected_title=? WHERE id=?", (title, video_id))
    conn.commit()
    advance_state(conn, video_id, PipelineState.APPROVED)
    flash("Video approved.")
    return redirect(url_for("queue"))
```

---

## Environment Availability

| Dependency | Required By | Available | Version | Fallback |
|------------|------------|-----------|---------|----------|
| Flask | APPR-01, APPR-02, APPR-03, APPR-04, APPR-05 | Not confirmed (not in venv yet) | >=3.0 per requirements.txt | None — blocking |
| plyer | APPR-06 | Not confirmed | >=2.1.0 per requirements.txt | Terminal bell (`print("\a")`) |
| sqlite3 | APPR-07, APPR-08 | stdlib — always available | Python 3.11 stdlib | None needed |
| Python 3.11 | All | Yes (project default) | 3.11.x | — |

**Missing dependencies with no fallback:**
- Flask: must be installed before execution. Add Wave 0 task: `pip install flask>=3.0`.

**Missing dependencies with fallback:**
- plyer: terminal bell fires unconditionally before trying plyer. If plyer install fails, notifications degrade gracefully.

**Note:** The venv detection above showed no `.venv` directory and `flask` was not importable from the shell used to run tests. The requirements.txt declares flask>=3.0. Wave 0 must include a pip install step.

---

## Validation Architecture

### Test Framework
| Property | Value |
|----------|-------|
| Framework | pytest >= 8.0 |
| Config file | `pytest.ini` (exists — `testpaths = tests`, `pythonpath = .`) |
| Quick run command | `pytest tests/test_approval.py -x -q` |
| Full suite command | `pytest tests/ -x -q` |

### Phase Requirements → Test Map
| Req ID | Behavior | Test Type | Automated Command | File Exists? |
|--------|----------|-----------|-------------------|-------------|
| APPR-01 | Flask app starts, queue route returns 200 | unit | `pytest tests/test_approval.py::test_queue_view -x` | Wave 0 |
| APPR-02 | Review route renders video player, titles, description, thumbnail, script | unit | `pytest tests/test_approval.py::test_review_view_content -x` | Wave 0 |
| APPR-03 | Approve POST advances state to APPROVED, stores title | unit | `pytest tests/test_approval.py::test_approve_flow -x` | Wave 0 |
| APPR-04 | Reject POST stores feedback, re-queues to selected stage | unit | `pytest tests/test_approval.py::test_reject_flow -x` | Wave 0 |
| APPR-05 | Discard POST advances state to DISCARDED | unit | `pytest tests/test_approval.py::test_discard_flow -x` | Wave 0 |
| APPR-06 | Notification fires without crashing; bell always fires | unit | `pytest tests/test_approval.py::test_notification_bell_fallback -x` | Wave 0 |
| APPR-07 | Approve without ratings returns validation error | unit | `pytest tests/test_approval.py::test_approve_requires_ratings -x` | Wave 0 |
| APPR-08 | Ratings stored in DB; rolling average query returns correct values | unit | `pytest tests/test_approval.py::test_ratings_stored_and_queried -x` | Wave 0 |

### Sampling Rate
- **Per task commit:** `pytest tests/test_approval.py -x -q`
- **Per wave merge:** `pytest tests/ -x -q`
- **Phase gate:** Full suite green before `/gsd:verify-work`

### Wave 0 Gaps
- [ ] `tests/test_approval.py` — covers all 8 APPR requirements
- [ ] `ytagent/approval/templates/base.html` — Jinja2 base layout
- [ ] `ytagent/approval/templates/queue.html` — queue view
- [ ] `ytagent/approval/templates/review.html` — review view
- [ ] Flask install confirmed: `pip install flask>=3.0`

---

## Open Questions

1. **selected_title column migration strategy**
   - What we know: Phase 1 DB was designed without a title column on videos. Dev docs say "delete and recreate data/ytagent.db for dev" (no migration tooling).
   - What's unclear: Is there any existing dev data worth preserving, or is a delete+recreate safe for Phase 6?
   - Recommendation: Add `selected_title TEXT` to `CREATE_VIDEOS` DDL and document that existing dev DBs must be recreated. Include `ALTER TABLE videos ADD COLUMN selected_title TEXT` as the migration path if DB has existing data.

2. **Flask server startup in orchestrator**
   - What we know: D-13 says persistent Flask server starts with orchestrator. The orchestrator is a synchronous blocking class.
   - What's unclear: Flask's `app.run()` is blocking. Starting it in the main thread would block the orchestrator pipeline.
   - Recommendation: Start Flask in a daemon thread (`threading.Thread(target=app.run, daemon=True)`). The orchestrator main thread continues processing. The thread dies when the process exits. This is the standard pattern for local-only Flask + background work.

3. **Rejection feedback injection into existing agents**
   - What we know: D-07 says agents query rejection feedback from DB when picking up a rejected video. ScriptAgent and SeoThumbnailAgent are in ytagent/agents/.
   - What's unclear: Phase scope — are these agent modifications part of Phase 6 or a separate phase?
   - Recommendation: Include agent context injection in Phase 6 scope (it is listed in APPR-08 and explicitly in D-07/D-10). Implement as a shared helper in `ytagent/db/` that agents call.

---

## Sources

### Primary (HIGH confidence)
- Flask official docs (https://flask.palletsprojects.com/en/stable/testing/) — test_client pattern, flash messages
- Flask official docs (https://flask.palletsprojects.com/en/stable/patterns/appfactories/) — application factory pattern
- Flask official docs (https://flask.palletsprojects.com/en/stable/patterns/flashing/) — flash message pattern
- Project source: `ytagent/db/state_machine.py` — confirmed TRANSITIONS, PipelineState enum
- Project source: `ytagent/db/schema.py` — confirmed existing table structure
- Project source: `ytagent/config/models.py` — confirmed ApprovalConfig.port=5000
- Project source: `06-UI-SPEC.md` — definitive UI contract (routes, interactions, copy, colors, typography)
- Project source: `requirements.txt` — Flask>=3.0, plyer>=2.1.0 already declared

### Secondary (MEDIUM confidence)
- pythontutorials.net/blog/streaming-video-files-using-flask/ — byte-range video serving pattern (multiple corroborating sources found in search)
- plyer PyPI page + educative.io guide — `notification.notify()` API signature confirmed

### Tertiary (LOW confidence)
- plyer Windows 11 reliability: last pypi release ~2 years ago per search results. Terminal bell fallback is critical insurance. LOW confidence that plyer works reliably on all Windows 11 configurations.

---

## Metadata

**Confidence breakdown:**
- Standard stack: HIGH — all packages already in requirements.txt; Flask/sqlite3/plyer are project-declared choices
- Architecture: HIGH — UI-SPEC fully defines routes and interactions; Flask test_client pattern verified against official docs
- DB schema: HIGH — follows existing schema conventions exactly; new tables add no risk to existing tables
- Pitfalls: HIGH — byte-range video serving and path traversal are well-documented Flask gotchas; state machine gap verified by reading actual TRANSITIONS dict
- Plyer reliability: LOW — package age and Windows 11 compatibility uncertain; fallback pattern mitigates

**Research date:** 2026-03-28
**Valid until:** 2026-04-28 (Flask and plyer APIs are stable; no fast-moving dependencies)
