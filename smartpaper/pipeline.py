"""Core pipeline: fetch -> download -> extract text -> extract figures -> summarize -> render."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from .config import AppConfig
from .fetcher import PaperInfo, download_papers, fetch_papers
from .figure_extractor import extract_figures
from .pdf_parser import extract_text
from .renderer import render_papers
from .summarizer import explain_figures, summarize_papers

console = Console()
logger = logging.getLogger(__name__)


def run_pipeline(config: AppConfig) -> None:
    """Execute the full pipeline with optional figure extraction.

    Steps:
        1. Fetch paper metadata from arxiv
        2. Download PDFs (if figures enabled)
        3. Extract full text from PDFs
        4. Extract figures from PDFs
        5. Summarize papers (figure-aware when figures available)
        6. Render markdown output with embedded figures
    """
    start_time = datetime.now()
    figures_enabled = config.figure.enabled

    total_steps = 6 if figures_enabled else 3
    step = 0

    console.print()
    console.print(
        Panel(
            f"[bold]Starting SmartPaper pipeline[/bold]\n\n"
            f"  Keywords:    {', '.join(config.search.keywords)}\n"
            f"  Per keyword: {config.search.max_results_per_keyword}\n"
            f"  Output dir:  {config.output.directory}\n"
            f"  LLM model:   {config.llm.model}\n"
            f"  Figures:     {'[green]enabled[/green]' if figures_enabled else '[yellow]disabled[/yellow]'}",
            title="SmartPaper",
            border_style="cyan",
        )
    )
    console.print()

    # ── Step 1: Fetch ─────────────────────────────────────────────────────
    step += 1
    console.rule(f"[bold blue]Step {step}/{total_steps}: Fetch Papers")
    papers = fetch_papers(config)

    if not papers:
        console.print("[yellow]\u26a0 No papers found. Pipeline finished.[/yellow]")
        return

    console.print(f"\n  Fetched [bold green]{len(papers)}[/bold green] papers in total\n")

    if figures_enabled:
        output_dir = Path(config.output.directory)
        pdf_cache_dir = output_dir / "pdf_cache"

        # ── Step 2: Download PDFs ─────────────────────────────────────────
        step += 1
        console.rule(f"[bold blue]Step {step}/{total_steps}: Download PDFs")
        papers = download_papers(papers, pdf_cache_dir)
        papers_with_pdf = [p for p in papers if p.pdf_path]
        console.print(
            f"\n  Papers with PDF: [bold green]{len(papers_with_pdf)}[/bold green] / {len(papers)}\n"
        )

        # ── Step 3: Extract Text ──────────────────────────────────────────
        step += 1
        console.rule(f"[bold blue]Step {step}/{total_steps}: Extract Text from PDFs")
        text_count = 0
        for paper in papers_with_pdf:
            paper.full_text = extract_text(paper.pdf_path)
            if paper.full_text:
                text_count += 1
        console.print(
            f"\n  Extracted text from [bold green]{text_count}[/bold green] / {len(papers_with_pdf)} PDFs\n"
        )

        # ── Step 4: Extract Figures ───────────────────────────────────────
        step += 1
        console.rule(f"[bold blue]Step {step}/{total_steps}: Extract Figures")
        figures_base_dir = output_dir / config.figure.figures_dir
        fig_total = 0
        for paper in papers_with_pdf:
            safe_id = paper.arxiv_id.replace("/", "_")
            paper_fig_dir = figures_base_dir / safe_id
            try:
                paper.figures = extract_figures(paper.pdf_path, paper_fig_dir, config.figure)
                fig_total += len(paper.figures)
            except Exception as e:
                logger.warning("Figure extraction failed for '%s': %s", paper.title, e)
                console.print(f"  [red]\u2717[/red] {paper.title[:50]}: {e}")

        papers_with_figs = sum(1 for p in papers if p.figures)
        console.print(
            f"\n  Extracted [bold green]{fig_total}[/bold green] figures "
            f"from [bold green]{papers_with_figs}[/bold green] papers\n"
        )

    # ── Step 5 (or 2): Summarize ──────────────────────────────────────────
    step += 1
    console.rule(f"[bold blue]Step {step}/{total_steps}: Summarize Papers")
    summaries = summarize_papers(papers, config)

    success_count = sum(1 for s in summaries.values() if not s.startswith("\u26a0\ufe0f"))
    console.print(f"\n  Summarized [bold green]{success_count}[/bold green] / {len(papers)} papers\n")

    # Generate figure explanations (only if figures were extracted)
    if figures_enabled and any(p.figures for p in papers):
        explain_figures(papers, config)

    # ── Step 6 (or 3): Render ─────────────────────────────────────────────
    step += 1
    console.rule(f"[bold blue]Step {step}/{total_steps}: Generate Markdown")
    files = render_papers(papers, summaries, config)

    # ── Summary ───────────────────────────────────────────────────────────
    elapsed = (datetime.now() - start_time).total_seconds()
    _print_summary(papers, summaries, files, elapsed, figures_enabled)


def _print_summary(
    papers: list[PaperInfo],
    summaries: dict[str, str],
    files: list[Path],
    elapsed: float,
    figures_enabled: bool,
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
    success = sum(1 for s in summaries.values() if not s.startswith("\u26a0\ufe0f"))
    table.add_row("Summarized", f"[green]{success}[/green]")
    failed = len(summaries) - success
    if failed > 0:
        table.add_row("Failed", f"[red]{failed}[/red]")

    if figures_enabled:
        pdfs = sum(1 for p in papers if p.pdf_path)
        table.add_row("PDFs downloaded", str(pdfs))
        fig_total = sum(len(p.figures) for p in papers)
        table.add_row("Figures extracted", str(fig_total))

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
