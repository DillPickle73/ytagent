import os
import sys
import shutil

from rich.table import Table
from rich.console import Console

from ytagent.config.loader import load_config
from ytagent.telemetry import init_tracing
from ytagent.tools.filesystem import ensure_channel_dirs


def run_startup_checks() -> bool:
    """Run system dependency checks and print results.

    Returns True if all hard requirements pass, exits with code 1 if not.
    """
    console = Console()
    table = Table(title="YTAgent Startup Checks")
    table.add_column("Check", style="bold")
    table.add_column("Status")
    table.add_column("Details")

    all_pass = True

    # Python version check (hard requirement)
    major, minor = sys.version_info[:2]
    py_ok = (major, minor) >= (3, 10) and (major, minor) < (3, 13)
    py_version = f"{major}.{minor}.{sys.version_info[2]}"
    if py_ok:
        table.add_row("Python version", "[green]PASS[/green]", py_version)
    else:
        table.add_row(
            "Python version",
            "[red]FAIL[/red]",
            f"{py_version} (need >=3.10, <3.13)",
        )
        all_pass = False

    # ffmpeg check (soft warning)
    ffmpeg_path = shutil.which("ffmpeg")
    if ffmpeg_path:
        table.add_row("ffmpeg", "[green]PASS[/green]", ffmpeg_path)
    else:
        table.add_row(
            "ffmpeg",
            "[yellow]WARN[/yellow]",
            "Not found — video production will fail",
        )

    # espeak-ng check (soft warning)
    espeak_path = shutil.which("espeak-ng")
    if espeak_path:
        table.add_row("espeak-ng", "[green]PASS[/green]", espeak_path)
    else:
        table.add_row(
            "espeak-ng",
            "[yellow]WARN[/yellow]",
            "Not found — Kokoro TTS will not work",
        )

    console.print(table)

    if not all_pass:
        console.print("[red]Startup failed: Python version requirement not met.[/red]")
        sys.exit(1)

    return True


def main():
    run_startup_checks()
    init_tracing(enabled=os.getenv("YTAGENT_PHOENIX", "").strip() == "1")
    config = load_config()

    from ytagent.db.schema import init_db
    from ytagent.orchestrator import Orchestrator

    conn = init_db()
    ensure_channel_dirs(config.default_channel_id)

    orchestrator = Orchestrator(conn, config)

    # Phase 1: demo run with a test topic
    if len(sys.argv) > 1 and sys.argv[1] == "demo":
        result = orchestrator.run(topic_slug="demo-topic")
        if result:
            print(f"Demo complete. Final state: {result.value}")
    elif len(sys.argv) > 1 and sys.argv[1] == "judge-sample":
        from ytagent.eval_sampling import sample_and_judge
        n = sample_and_judge(conn, config, config.default_channel_id)
        print(f"Judge sampling complete. Graded {n} video(s).")
    else:
        print(f"YTAgent initialized. Channel: {config.default_channel_id}")
        print("Run with 'demo' to process a test video, or 'judge-sample' to grade approved videos.")


if __name__ == "__main__":
    main()
