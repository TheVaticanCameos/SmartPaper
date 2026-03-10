"""Core pipeline: fetch → summarize → render."""

from __future__ import annotations

from datetime import datetime

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .config import AppConfig
from .fetcher import PaperInfo, fetch_papers
from .summarizer import summarize_papers
from .renderer import render_papers

console = Console()


def run_pipeline(config: AppConfig) -> None:
    """Execute the full pipeline: fetch papers → summarize → render markdown."""
    start_time = datetime.now()

    console.print()
    console.print(
        Panel(
            f"[bold]Starting SmartPaper pipeline[/bold]\n\n"
            f"  Keywords:    {', '.join(config.search.keywords)}\n"
            f"  Per keyword: {config.search.max_results_per_keyword}\n"
            f"  Output dir:  {config.output.directory}\n"
            f"  LLM model:   {config.llm.model}",
            title="SmartPaper",
            border_style="cyan",
        )
    )
    console.print()

    # ── Step 1: Fetch ─────────────────────────────────────────────────────
    console.rule("[bold blue]Step 1/3: Fetch Papers")
    papers = fetch_papers(config)

    if not papers:
        console.print("[yellow]⚠ No papers found. Pipeline finished.[/yellow]")
        return

    console.print(f"\n  Fetched [bold green]{len(papers)}[/bold green] papers in total\n")

    # ── Step 2: Summarize ─────────────────────────────────────────────────
    console.rule("[bold blue]Step 2/3: Summarize Papers")
    summaries = summarize_papers(papers, config)

    success_count = sum(1 for s in summaries.values() if not s.startswith("⚠️"))
    console.print(f"\n  Summarized [bold green]{success_count}[/bold green] / {len(papers)} papers\n")

    # ── Step 3: Render ────────────────────────────────────────────────────
    console.rule("[bold blue]Step 3/3: Generate Markdown")
    files = render_papers(papers, summaries, config)

    # ── Summary ───────────────────────────────────────────────────────────
    elapsed = (datetime.now() - start_time).total_seconds()
    _print_summary(papers, summaries, files, elapsed)


def _print_summary(
    papers: list[PaperInfo],
    summaries: dict[str, str],
    files: list,
    elapsed: float,
) -> None:
    """Print a beautiful summary table."""
    console.print()
    console.rule("[bold green]Done")
    console.print()

    # Stats table
    table = Table(title="Run Summary", show_header=True, header_style="bold cyan")
    table.add_column("Metric", style="bold")
    table.add_column("Value", justify="right")

    table.add_row("Papers fetched", str(len(papers)))
    success = sum(1 for s in summaries.values() if not s.startswith("⚠️"))
    table.add_row("Summarized", f"[green]{success}[/green]")
    failed = len(summaries) - success
    if failed > 0:
        table.add_row("Failed", f"[red]{failed}[/red]")
    table.add_row("Files generated", str(len(files)))
    table.add_row("Elapsed", f"{elapsed:.1f}s")

    console.print(table)
    console.print()

    # List generated files
    if files:
        console.print("[bold]Generated files:[/bold]")
        for f in files:
            console.print(f"   {f}")
    console.print()
