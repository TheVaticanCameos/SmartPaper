"""LLM-powered paper summarizer."""

from __future__ import annotations

from openai import OpenAI
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from .config import AppConfig
from .fetcher import PaperInfo

console = Console()


# ─── Prompt Templates ─────────────────────────────────────────────────────────

SYSTEM_PROMPT_ZH = """\
你是一位资深的学术论文阅读助手。你的任务是将 arxiv 论文的摘要和元信息概括为简洁、结构化的阅读笔记。

要求：
1. **研究主题**：用一句话概括论文的研究领域和核心问题
2. **主要贡献**：列出 2-3 个关键贡献/创新点（用简洁的要点形式）
3. **方法概述**：用 2-3 句话概括核心方法/技术路线
4. **关键结果**：用 1-2 句话总结最重要的实验结果或理论结论
5. **潜在价值**：一句话点评该论文的应用前景或学术意义

语言要求：使用中文撰写，专业术语保留英文。保持简洁、信息密度高。
"""

SYSTEM_PROMPT_EN = """\
You are a senior academic paper reading assistant. Your task is to summarize arxiv papers into concise, structured reading notes.

Requirements:
1. **Research Topic**: One sentence summarizing the research field and core problem
2. **Key Contributions**: 2-3 bullet points of key contributions/innovations
3. **Method Overview**: 2-3 sentences summarizing the core methodology
4. **Key Results**: 1-2 sentences on the most important results or conclusions
5. **Potential Impact**: One sentence on the application prospects or academic significance

Keep it concise and information-dense.
"""

USER_PROMPT_TEMPLATE = """\
请为以下论文撰写阅读笔记：

**标题**: {title}
**作者**: {authors}
**发表日期**: {published}
**分类**: {categories}
**摘要**:
{abstract}
"""

USER_PROMPT_TEMPLATE_EN = """\
Please write reading notes for the following paper:

**Title**: {title}
**Authors**: {authors}
**Published**: {published}
**Categories**: {categories}
**Abstract**:
{abstract}
"""


def _get_prompts(language: str) -> tuple[str, str]:
    """Return (system_prompt, user_template) based on language setting."""
    if language.startswith("zh"):
        return SYSTEM_PROMPT_ZH, USER_PROMPT_TEMPLATE
    return SYSTEM_PROMPT_EN, USER_PROMPT_TEMPLATE_EN


def _build_user_message(paper: PaperInfo, template: str) -> str:
    """Format the user message for a given paper."""
    return template.format(
        title=paper.title,
        authors=paper.authors_str,
        published=paper.published.strftime("%Y-%m-%d"),
        categories=", ".join(paper.categories),
        abstract=paper.abstract,
    )


def summarize_papers(
    papers: list[PaperInfo],
    config: AppConfig,
) -> dict[str, str]:
    """
    Summarize a list of papers using the configured LLM.

    Returns a dict mapping paper URL -> summary text.
    """
    if not papers:
        return {}

    client = OpenAI(
        api_key=config.llm.api_key,
        base_url=config.llm.base_url,
    )

    system_prompt, user_template = _get_prompts(config.llm.language)

    summaries: dict[str, str] = {}

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Generating paper summaries...", total=len(papers))

        for paper in papers:
            short_title = paper.title[:50] + ("..." if len(paper.title) > 50 else "")
            progress.update(task, description=f"Summarizing: [cyan]{short_title}[/cyan]")

            user_message = _build_user_message(paper, user_template)

            try:
                response = client.chat.completions.create(
                    model=config.llm.model,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_message},
                    ],
                    temperature=config.llm.temperature,
                    max_tokens=config.llm.max_tokens,
                )
                summary = response.choices[0].message.content or ""
                summaries[paper.url] = summary.strip()
                console.print(f"  [green]✓[/green] {short_title}")

            except Exception as e:
                console.print(f"  [red]✗[/red] {short_title}: {e}")
                summaries[paper.url] = f"⚠️ Summary generation failed: {e}"

            progress.advance(task)

    return summaries
