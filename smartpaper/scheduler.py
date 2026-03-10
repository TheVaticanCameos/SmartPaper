"""Scheduler for daily automatic paper fetching."""

from __future__ import annotations

import signal
import sys
import time

import schedule
from rich.console import Console
from rich.panel import Panel

from .config import AppConfig

console = Console()


def _run_job(config: AppConfig) -> None:
    """Execute one fetch-summarize-render cycle. Imported here to avoid circular imports."""
    from .pipeline import run_pipeline

    try:
        run_pipeline(config)
    except Exception as e:
        console.print(f"[red]✗ Execution failed: {e}[/red]")


def start_scheduler(config: AppConfig) -> None:
    """
    Start the daily scheduler. Blocks until interrupted.

    Runs the pipeline at the configured time every day.
    """
    run_time = config.schedule.time

    schedule.every().day.at(run_time).do(_run_job, config=config)

    console.print(
        Panel(
            f"[bold green]Scheduler started[/bold green]\n\n"
            f"  Run time:   daily at [cyan]{run_time}[/cyan]\n"
            f"  Keywords:   {', '.join(config.search.keywords)}\n"
            f"  Output dir: {config.output.directory}\n\n"
            f"  Press [bold]Ctrl+C[/bold] to exit",
            title="SmartPaper Scheduler",
            border_style="blue",
        )
    )

    # Graceful shutdown
    def signal_handler(sig, frame):
        console.print("\n[yellow]Stopping scheduler...[/yellow]")
        schedule.clear()
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)

    while True:
        schedule.run_pending()
        time.sleep(30)
