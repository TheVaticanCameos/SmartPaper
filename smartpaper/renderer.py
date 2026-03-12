"""Markdown renderer for paper reading notes with figure embedding."""

from __future__ import annotations

import logging
import shutil
from datetime import datetime
from pathlib import Path

from rich.console import Console

from .config import AppConfig
from .fetcher import FigureInfo, PaperInfo

console = Console()
logger = logging.getLogger(__name__)


def _render_figures_section(
    paper: PaperInfo,
    figures_dest_dir: Path,
    output_dir: Path,
) -> str:
    """Render the 'Key Figures' section for a paper, copying figures to output dir.

    Figures are copied from their extraction location into
    ``figures_dest_dir`` with naming ``{arxiv_id}_{fig_id}.png``.
    Markdown image links use paths relative to ``output_dir``.
    """
    if not paper.figures:
        return ""

    figures_dest_dir.mkdir(parents=True, exist_ok=True)

    lines: list[str] = []
    lines.append("### Key Figures")
    lines.append("")

    copied_count = 0
    for fig in paper.figures:
        src = Path(fig.file_path)
        if not src.exists():
            logger.warning("Figure file missing: %s", fig.file_path)
            continue

        safe_id = paper.arxiv_id.replace("/", "_")
        dest_name = f"{safe_id}_{fig.figure_id}.png"
        dest_path = figures_dest_dir / dest_name

        try:
            shutil.copy2(str(src), str(dest_path))
            copied_count += 1
        except OSError as e:
            logger.warning("Failed to copy figure %s: %s", fig.figure_id, e)
            continue

        # Build relative path from the markdown file to the figure
        rel_path = dest_path.relative_to(output_dir)

        caption_text = fig.caption or f"Figure from page {fig.page_number + 1}"
        lines.append(f"**{fig.figure_id.replace('_', ' ').title()}** (page {fig.page_number + 1})")
        lines.append("")
        lines.append(f"![{caption_text}]({rel_path})")
        lines.append("")

        if fig.caption:
            lines.append(f"*{fig.caption}*")
            lines.append("")

        if fig.explanation:
            lines.append(f"> {fig.explanation}")
            lines.append("")

    if copied_count == 0:
        return ""

    return "\n".join(lines)


def _render_single_paper(
    paper: PaperInfo,
    summary: str,
    figures_dest_dir: Path | None,
    output_dir: Path,
) -> str:
    """Render a single paper entry as a Markdown section."""
    lines: list[str] = []

    lines.append(f"## {paper.title}")
    lines.append("")

    # Meta info table
    lines.append("| Field | Details |")
    lines.append("|-------|---------|")
    lines.append(f"| **Authors** | {paper.authors_str} |")
    if paper.affiliations:
        lines.append(f"| **Affiliations** | {paper.affiliations_str} |")
    lines.append(f"| **Published** | {paper.published.strftime('%Y-%m-%d')} |")
    lines.append(f"| **Categories** | `{paper.primary_category}` ({', '.join(paper.categories)}) |")
    lines.append(f"| **Paper Link** | [{paper.url}]({paper.url}) |")
    if paper.pdf_url:
        lines.append(f"| **PDF Link** | [{paper.pdf_url}]({paper.pdf_url}) |")
    if paper.journal_ref:
        lines.append(f"| **Journal Ref** | {paper.journal_ref} |")
    lines.append("")

    # Summary section
    lines.append("### Summary")
    lines.append("")
    lines.append(summary)
    lines.append("")

    # Figures section
    if figures_dest_dir and paper.figures:
        fig_section = _render_figures_section(paper, figures_dest_dir, output_dir)
        if fig_section:
            lines.append(fig_section)

    # Collapsible abstract
    lines.append("<details>")
    lines.append("<summary>Original Abstract (click to expand)</summary>")
    lines.append("")
    lines.append(f"> {paper.abstract}")
    lines.append("")
    lines.append("</details>")
    lines.append("")
    lines.append("---")
    lines.append("")

    return "\n".join(lines)


def _render_header(date: datetime, keyword: str | None, paper_count: int) -> str:
    """Render the markdown file header."""
    date_str = date.strftime("%Y-%m-%d")
    lines: list[str] = []

    lines.append(f"# SmartPaper Daily Digest \u2014 {date_str}")
    lines.append("")
    if keyword:
        lines.append(f"> **Keyword**: {keyword}")
    lines.append(f"> **Papers**: {paper_count}")
    lines.append(f"> **Generated**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")
    lines.append("---")
    lines.append("")

    return "\n".join(lines)


def _render_toc(papers: list[PaperInfo]) -> str:
    """Render a table of contents."""
    lines: list[str] = []
    lines.append("## Table of Contents")
    lines.append("")

    for i, paper in enumerate(papers, 1):
        # Create anchor-friendly slug
        slug = paper.title.lower().replace(" ", "-")
        slug = "".join(c for c in slug if c.isalnum() or c == "-")[:80]
        lines.append(f"{i}. [{paper.title}](#{slug})")

    lines.append("")
    lines.append("---")
    lines.append("")

    return "\n".join(lines)


def render_papers(
    papers: list[PaperInfo],
    summaries: dict[str, str],
    config: AppConfig,
) -> list[Path]:
    """
    Render paper summaries to Markdown files.

    If papers contain figures, copies them to ``{output_dir}/{date}_figures/``
    and embeds them in the markdown with captions and explanations.

    Returns a list of paths to the generated files.
    """
    if not papers:
        console.print("[yellow]\u26a0 No papers to render[/yellow]")
        return []

    output_dir = Path(config.output.directory)
    output_dir.mkdir(parents=True, exist_ok=True)

    today = datetime.now()
    date_str = today.strftime("%Y-%m-%d")

    # Determine figures destination directory
    has_any_figures = any(p.figures for p in papers)
    figures_dest_dir: Path | None = None
    if has_any_figures and config.figure.enabled:
        figures_dest_dir = output_dir / f"{date_str}_{config.figure.figures_dir}"
        figures_dest_dir.mkdir(parents=True, exist_ok=True)

    generated_files: list[Path] = []

    if config.output.group_by_keyword:
        # Group papers by keyword
        grouped: dict[str, list[PaperInfo]] = {}
        for paper in papers:
            grouped.setdefault(paper.keyword, []).append(paper)

        for keyword, group in grouped.items():
            filename = _build_filename(config.output.filename_format, today, keyword)
            filepath = output_dir / filename
            content = _render_document(group, summaries, today, keyword, figures_dest_dir, output_dir)
            _write_file(filepath, content)
            generated_files.append(filepath)
    else:
        # Single file for all papers
        filename = _build_filename(config.output.filename_format, today)
        filepath = output_dir / filename
        content = _render_document(papers, summaries, today, None, figures_dest_dir, output_dir)
        _write_file(filepath, content)
        generated_files.append(filepath)

    if figures_dest_dir and figures_dest_dir.exists():
        fig_count = len(list(figures_dest_dir.glob("*.png")))
        if fig_count > 0:
            console.print(
                f"  [green]\u2713[/green] Copied [bold]{fig_count}[/bold] figures to [bold]{figures_dest_dir}[/bold]"
            )

    return generated_files


def _render_document(
    papers: list[PaperInfo],
    summaries: dict[str, str],
    date: datetime,
    keyword: str | None,
    figures_dest_dir: Path | None,
    output_dir: Path,
) -> str:
    """Render a complete markdown document."""
    parts: list[str] = []

    parts.append(_render_header(date, keyword, len(papers)))

    if len(papers) > 3:
        parts.append(_render_toc(papers))

    for paper in papers:
        summary = summaries.get(paper.url, "\u26a0\ufe0f Summary not available")
        parts.append(_render_single_paper(paper, summary, figures_dest_dir, output_dir))

    # Footer
    parts.append("---")
    parts.append("")
    parts.append("*Generated by [SmartPaper](https://github.com/smartpaper)*")
    parts.append("")

    return "\n".join(parts)


def _build_filename(fmt: str, date: datetime, keyword: str | None = None) -> str:
    """Build a filename from the configured format string."""
    name = fmt.format(
        date=date.strftime("%Y-%m-%d"),
        keyword=keyword or "all",
        year=date.strftime("%Y"),
        month=date.strftime("%m"),
        day=date.strftime("%d"),
    )
    if not name.endswith(".md"):
        name += ".md"
    return name


def _write_file(path: Path, content: str) -> None:
    """Write content to a file and print status."""
    path.write_text(content, encoding="utf-8")
    console.print(f"  [green]\u2713[/green] Generated: [bold]{path}[/bold]")
