"""Ad-hoc launcher: open the existing DB and serve the approval UI on :5000.

Used during Phase 8 manual verification — the demo pipeline writes to the same
DB in another process, and refreshing the queue shows new PENDING_APPROVAL rows.
"""
from ytagent.config.loader import load_config
from ytagent.db.schema import init_db
from ytagent.approval.app import create_app

if __name__ == "__main__":
    cfg = load_config()
    conn = init_db()
    app = create_app(conn, cfg)
    print(f"Approval UI: http://127.0.0.1:{cfg.approval.port}")
    app.run(host="127.0.0.1", port=cfg.approval.port, debug=False, use_reloader=False)
