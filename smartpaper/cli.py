"""SmartPaper CLI — beautiful command-line interface."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import __app_name__, __version__
from .config import (
    DEFAULT_CONFIG_PATH,
    AppConfig,
    generate_default_config,
    load_config,
    validate_config,
)

console = Console()

app = typer.Typer(
    name=__app_name__,
    help="SmartPaper — Automated arxiv paper discovery & summarization",
    add_completion=False,
    rich_markup_mode="rich",
)


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"[bold cyan]{__app_name__}[/bold cyan] v{__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Optional[bool] = typer.Option(
        None,
        "--version",
        "-v",
        help="Show version",
        callback=_version_callback,
        is_eager=True,
    ),
) -> None:
    """SmartPaper — Automated arxiv paper discovery & summarization"""
    pass


@app.command()
def init(
    path: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help="Config file path",
    ),
) -> None:
    """Initialize configuration file"""
    target = path or DEFAULT_CONFIG_PATH

    if target.exists():
        overwrite = typer.confirm(f"Config file already exists: {target}\nOverwrite?", default=False)
        if not overwrite:
            console.print("[yellow]Cancelled[/yellow]")
            raise typer.Exit()

    config_path = generate_default_config(target)

    console.print(
        Panel(
            f"[bold green]✓ Config file generated[/bold green]\n\n"
            f"  Path: [cyan]{config_path}[/cyan]\n\n"
            f"  [yellow]Please edit the config file and fill in the required fields:[/yellow]\n"
            f"    • [bold]llm.api_key[/bold]  — Your LLM API Key\n"
            f"    • [bold]llm.base_url[/bold] — API endpoint URL\n"
            f"    • [bold]search.keywords[/bold] — Search keywords\n\n"
            f"  Then run [bold cyan]smartpaper run[/bold cyan] to get started",
            title="SmartPaper Init",
            border_style="green",
        )
    )


@app.command()
def run(
    config_path: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help="Config file path",
    ),
    keywords: Optional[list[str]] = typer.Option(
        None,
        "--keyword",
        "-k",
        help="Search keywords (multiple allowed, overrides config)",
    ),
    max_results: Optional[int] = typer.Option(
        None,
        "--max-results",
        "-n",
        help="Number of papers per keyword (overrides config)",
    ),
    output_dir: Optional[Path] = typer.Option(
        None,
        "--output",
        "-o",
        help="Output directory (overrides config)",
    ),
    no_figures: bool = typer.Option(
        False,
        "--no-figures",
        help="Disable figure extraction (text-only mode)",
    ),
) -> None:
    """Run the full fetch → summarize → render pipeline"""
    config = load_config(config_path)

    # CLI overrides
    if keywords:
        config.search.keywords = list(keywords)
    if max_results is not None:
        config.search.max_results_per_keyword = max_results
    if output_dir is not None:
        config.output.directory = str(output_dir)
    if no_figures:
        config.figure.enabled = False

    # Validate
    errors = validate_config(config)
    if errors:
        console.print("[bold red]✗ Configuration errors:[/bold red]\n")
        for err in errors:
            console.print(f"  [red]•[/red] {err}")
        console.print(f"\n  Please edit config file: [cyan]{config_path or DEFAULT_CONFIG_PATH}[/cyan]")
        raise typer.Exit(code=1)

    # Run pipeline
    from .pipeline import run_pipeline

    run_pipeline(config)


@app.command()
def config(
    config_path: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help="Config file path",
    ),
) -> None:
    """Show current configuration"""
    path = config_path or DEFAULT_CONFIG_PATH
    cfg = load_config(path)

    console.print(
        Panel(
            f"[bold]Config file: [cyan]{path}[/cyan][/bold]",
            border_style="blue",
        )
    )

    # LLM Config
    llm_table = Table(title="LLM Settings", show_header=True, header_style="bold cyan")
    llm_table.add_column("Parameter", style="bold")
    llm_table.add_column("Value")
    llm_table.add_row("API Key", "***" + cfg.llm.api_key[-4:] if len(cfg.llm.api_key) > 4 else "[red]Not set[/red]")
    llm_table.add_row("Base URL", cfg.llm.base_url or "[red]Not set[/red]")
    llm_table.add_row("Model", cfg.llm.model)
    llm_table.add_row("Temperature", str(cfg.llm.temperature))
    llm_table.add_row("Language", cfg.llm.language)
    console.print(llm_table)
    console.print()

    # Search Config
    search_table = Table(title="Search Settings", show_header=True, header_style="bold cyan")
    search_table.add_column("Parameter", style="bold")
    search_table.add_column("Value")
    search_table.add_row("Keywords", ", ".join(cfg.search.keywords))
    search_table.add_row("Results per keyword", str(cfg.search.max_results_per_keyword))
    search_table.add_row("Category filter", ", ".join(cfg.search.categories) if cfg.search.categories else "None")
    search_table.add_row("Sort by", cfg.search.sort_by)
    console.print(search_table)
    console.print()

    # Output Config
    out_table = Table(title="Output Settings", show_header=True, header_style="bold cyan")
    out_table.add_column("Parameter", style="bold")
    out_table.add_column("Value")
    out_table.add_row("Directory", cfg.output.directory)
    out_table.add_row("Filename format", cfg.output.filename_format)
    out_table.add_row("Group by keyword", "Yes" if cfg.output.group_by_keyword else "No")
    console.print(out_table)
    console.print()

    # Figure Config
    fig_table = Table(title="Figure Settings", show_header=True, header_style="bold cyan")
    fig_table.add_column("Parameter", style="bold")
    fig_table.add_column("Value")
    fig_table.add_row("Enabled", "[green]Yes[/green]" if cfg.figure.enabled else "[yellow]No[/yellow]")
    fig_table.add_row("Min width", str(cfg.figure.min_width))
    fig_table.add_row("Min height", str(cfg.figure.min_height))
    fig_table.add_row("Max figures", str(cfg.figure.max_figures))
    fig_table.add_row("Figures dir", cfg.figure.figures_dir)
    console.print(fig_table)
    console.print()

    # Schedule Config
    sched_table = Table(title="Schedule Settings", show_header=True, header_style="bold cyan")
    sched_table.add_column("Parameter", style="bold")
    sched_table.add_column("Value")
    sched_table.add_row("Enabled", "[green]Yes[/green]" if cfg.schedule.enabled else "[yellow]No[/yellow]")
    sched_table.add_row("Run time", cfg.schedule.time)
    console.print(sched_table)


@app.command()
def serve(
    config_path: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help="Config file path",
    ),
) -> None:
    """Start daily scheduled task"""
    cfg = load_config(config_path)

    errors = validate_config(cfg)
    if errors:
        console.print("[bold red]✗ Configuration errors:[/bold red]\n")
        for err in errors:
            console.print(f"  [red]•[/red] {err}")
        raise typer.Exit(code=1)

    from .scheduler import start_scheduler

    start_scheduler(cfg)


@app.command()
def fetch(
    config_path: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help="Config file path",
    ),
    keywords: Optional[list[str]] = typer.Option(
        None,
        "--keyword",
        "-k",
        help="Search keywords (multiple allowed)",
    ),
    max_results: Optional[int] = typer.Option(
        None,
        "--max-results",
        "-n",
        help="Number of papers per keyword",
    ),
) -> None:
    """Fetch papers only (no LLM summarization, for testing)"""
    cfg = load_config(config_path)

    if keywords:
        cfg.search.keywords = list(keywords)
    if max_results is not None:
        cfg.search.max_results_per_keyword = max_results

    if not cfg.search.keywords:
        console.print("[red]✗ No search keywords specified[/red]")
        raise typer.Exit(code=1)

    from .fetcher import fetch_papers

    papers = fetch_papers(cfg)

    if not papers:
        console.print("[yellow]⚠ No papers found[/yellow]")
        return

    # Display results in a table
    table = Table(title=f"Search Results ({len(papers)} papers)", show_header=True, header_style="bold cyan")
    table.add_column("#", style="dim", width=4)
    table.add_column("Title", max_width=60)
    table.add_column("Authors", max_width=30)
    table.add_column("Date", width=12)
    table.add_column("Category", width=10)
    table.add_column("Keyword", width=15)

    for i, paper in enumerate(papers, 1):
        authors_short = paper.authors[0] + (" et al." if len(paper.authors) > 1 else "")
        table.add_row(
            str(i),
            paper.title[:57] + ("..." if len(paper.title) > 57 else ""),
            authors_short,
            paper.published.strftime("%Y-%m-%d"),
            paper.primary_category,
            paper.keyword,
        )

    console.print(table)
