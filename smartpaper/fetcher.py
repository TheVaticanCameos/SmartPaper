"""Arxiv paper fetcher module."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import arxiv
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from .config import AppConfig

console = Console()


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
    keyword: str = ""  # The search keyword that matched this paper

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
