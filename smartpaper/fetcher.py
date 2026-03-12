"""Arxiv paper fetcher module."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Optional

import arxiv
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from .config import AppConfig

console = Console()


@dataclass
class FigureInfo:
    """Metadata and file path for a single extracted figure."""

    figure_id: str
    page_number: int
    file_path: str
    caption: str = ""
    width: int = 0
    height: int = 0
    explanation: str = ""

    @property
    def filename(self) -> str:
        return Path(self.file_path).name if self.file_path else ""

    @property
    def relative_path(self) -> str:
        return self.filename


@dataclass
class PaperInfo:
    """Structured metadata for a single arxiv paper."""

    title: str
    authors: list[str]
    affiliations: list[str]
    abstract: str
    url: str
    pdf_url: str
    published: datetime
    updated: datetime
    categories: list[str]
    primary_category: str
    comment: Optional[str] = None
    journal_ref: Optional[str] = None
    keyword: str = ""
    pdf_path: str = ""
    full_text: str = ""
    figures: list[FigureInfo] = field(default_factory=list)
    summary: str = ""

    @property
    def arxiv_id(self) -> str:
        if "/abs/" in self.url:
            return self.url.split("/abs/")[-1]
        return self.url.rsplit("/", 1)[-1]

    @property
    def authors_str(self) -> str:
        return ", ".join(self.authors)

    @property
    def affiliations_str(self) -> str:
        if not self.affiliations:
            return "N/A"
        return ", ".join(dict.fromkeys(self.affiliations))  # deduplicate, preserve order


def _extract_affiliations(result: arxiv.Result) -> list[str]:
    """
    Extract author affiliations from an arxiv result.

    The arxiv API sometimes provides affiliations in the author name field
    as 'Name (Affiliation)' or in the comment field. We try multiple strategies.
    """
    affiliations: list[str] = []

    # Strategy 1: Check raw author name strings for parenthetical affiliations
    for author in result.authors:
        name = str(author)
        match = re.search(r"\(([^)]+)\)", name)
        if match:
            affiliations.append(match.group(1))

    # Strategy 2: Extract from comment field if it looks like it contains affiliations
    if not affiliations and result.comment:
        # Some papers include institution info in comments
        affil_patterns = [
            r"(?:University|Institute|Lab|Department|School|College|Center|Centre)\s+(?:of|for)?\s*\w+",
        ]
        for pattern in affil_patterns:
            found = re.findall(pattern, result.comment, re.IGNORECASE)
            affiliations.extend(found)

    return affiliations


def _clean_author_name(author: arxiv.Result.Author) -> str:
    """Remove parenthetical affiliation from author name if present."""
    name = str(author)
    return re.sub(r"\s*\([^)]*\)\s*", "", name).strip()


def _result_to_paper(result: arxiv.Result, keyword: str) -> PaperInfo:
    """Convert an arxiv.Result to our PaperInfo dataclass."""
    return PaperInfo(
        title=result.title.replace("\n", " ").strip(),
        authors=[_clean_author_name(a) for a in result.authors],
        affiliations=_extract_affiliations(result),
        abstract=result.summary.replace("\n", " ").strip(),
        url=result.entry_id,
        pdf_url=result.pdf_url or "",
        published=result.published,
        updated=result.updated,
        categories=[c.term if hasattr(c, "term") else str(c) for c in result.categories],
        primary_category=str(result.primary_category),
        comment=result.comment,
        journal_ref=result.journal_ref,
        keyword=keyword,
    )


def fetch_papers(config: AppConfig) -> list[PaperInfo]:
    """
    Fetch latest papers from arxiv based on configured keywords.

    Returns a deduplicated list of PaperInfo, sorted by published date (newest first).
    """
    keywords = config.search.keywords
    max_results = config.search.max_results_per_keyword
    categories = config.search.categories

    # Map config sort_by to arxiv enum
    sort_map = {
        "submittedDate": arxiv.SortCriterion.SubmittedDate,
        "lastUpdatedDate": arxiv.SortCriterion.LastUpdatedDate,
        "relevance": arxiv.SortCriterion.Relevance,
    }
    sort_by = sort_map.get(config.search.sort_by, arxiv.SortCriterion.SubmittedDate)

    client = arxiv.Client(
        page_size=100,
        delay_seconds=3.0,  # Respect arxiv rate limits
        num_retries=3,
    )

    all_papers: list[PaperInfo] = []
    seen_ids: set[str] = set()

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Fetching papers from arxiv...", total=len(keywords))

        for kw in keywords:
            # Build query with optional category restriction
            query = _build_query(kw, categories)

            progress.update(task, description=f"Searching: [cyan]{kw}[/cyan]")

            search = arxiv.Search(
                query=query,
                max_results=max_results,
                sort_by=sort_by,
                sort_order=arxiv.SortOrder.Descending,
            )

            try:
                results = list(client.results(search))
            except Exception as e:
                console.print(f"  [red]✗ Error searching '{kw}': {e}[/red]")
                progress.advance(task)
                continue

            count = 0
            for result in results:
                paper_id = result.entry_id
                if paper_id in seen_ids:
                    continue
                seen_ids.add(paper_id)
                all_papers.append(_result_to_paper(result, kw))
                count += 1

            console.print(f"  [green]✓[/green] [cyan]{kw}[/cyan]: found {count} new papers")
            progress.advance(task)

    # Sort by published date, newest first
    all_papers.sort(key=lambda p: p.published, reverse=True)

    return all_papers


def _build_query(keyword: str, categories: list[str]) -> str:
    """Build an arxiv query string from keyword and optional category filters."""
    # Use 'all:' prefix to search across title, abstract, and content
    query_parts = [f"all:{keyword}"]

    if categories:
        cat_expr = " OR ".join(f"cat:{cat}" for cat in categories)
        query_parts.append(f"({cat_expr})")

    return " AND ".join(query_parts)


logger = logging.getLogger(__name__)


def download_papers(
    papers: list[PaperInfo],
    download_dir: Path,
) -> list[PaperInfo]:
    """Download PDFs for a list of papers. Updates each paper's pdf_path in-place."""
    download_dir.mkdir(parents=True, exist_ok=True)

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Downloading PDFs...", total=len(papers))

        for paper in papers:
            short_title = paper.title[:50] + ("..." if len(paper.title) > 50 else "")
            progress.update(task, description=f"Downloading: [cyan]{short_title}[/cyan]")

            safe_id = paper.arxiv_id.replace("/", "_")
            filename = f"{safe_id}.pdf"
            filepath = download_dir / filename

            if filepath.exists():
                paper.pdf_path = str(filepath)
                console.print(f"  [dim]⏭ {short_title} (cached)[/dim]")
                progress.advance(task)
                continue

            try:
                search = arxiv.Search(id_list=[paper.arxiv_id])
                client = arxiv.Client(delay_seconds=3.0, num_retries=3)
                result = next(client.results(search))
                result.download_pdf(dirpath=str(download_dir), filename=filename)
                paper.pdf_path = str(filepath)
                console.print(f"  [green]✓[/green] {short_title}")
            except Exception as e:
                logger.warning("Failed to download %s: %s", paper.arxiv_id, e)
                console.print(f"  [red]✗[/red] {short_title}: {e}")

            progress.advance(task)

    downloaded = sum(1 for p in papers if p.pdf_path)
    console.print(f"\n  Downloaded [bold green]{downloaded}[/bold green] / {len(papers)} PDFs\n")
    return papers
