"""LLM-powered paper summarizer with figure-aware capabilities."""

from __future__ import annotations

import logging

from openai import OpenAI
from rich.console import Console
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn

from .config import AppConfig
from .fetcher import FigureInfo, PaperInfo

console = Console()
logger = logging.getLogger(__name__)

# Maximum full-text characters to include in the prompt (to control token usage).
_MAX_TEXT_CHARS = 12000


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

SYSTEM_PROMPT_FIGURES_ZH = """\
你是一位资深的学术论文阅读助手。你的任务是将论文信息（包括摘要、全文片段和图表信息）概括为简洁、结构化的阅读笔记。

要求：
1. **研究主题**：用一句话概括论文的研究领域和核心问题
2. **主要贡献**：列出 2-3 个关键贡献/创新点（用简洁的要点形式）
3. **方法概述**：用 2-3 句话概括核心方法/技术路线
4. **关键结果**：用 1-2 句话总结最重要的实验结果或理论结论
5. **关键图表**：如果有重要图表，简要提及最关键的 1-2 个图表及其展示的内容（引用图表编号，如 Figure 1）
6. **潜在价值**：一句话点评该论文的应用前景或学术意义

语言要求：使用中文撰写，专业术语保留英文。保持简洁、信息密度高。
"""

SYSTEM_PROMPT_FIGURES_EN = """\
You are a senior academic paper reading assistant. Your task is to summarize papers into concise, structured reading notes using the abstract, text excerpts, and figure information.

Requirements:
1. **Research Topic**: One sentence summarizing the research field and core problem
2. **Key Contributions**: 2-3 bullet points of key contributions/innovations
3. **Method Overview**: 2-3 sentences summarizing the core methodology
4. **Key Results**: 1-2 sentences on the most important results or conclusions
5. **Key Figures**: If important figures are present, briefly mention the 1-2 most critical ones and what they show (reference by figure number, e.g. Figure 1)
6. **Potential Impact**: One sentence on the application prospects or academic significance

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

USER_PROMPT_FIGURES_TEMPLATE = """\
请为以下论文撰写阅读笔记：

**标题**: {title}
**作者**: {authors}
**发表日期**: {published}
**分类**: {categories}
**摘要**:
{abstract}

**论文全文摘录（前 {text_len} 字符）**:
{full_text}

**论文中的图表信息**:
{figures_info}
"""

USER_PROMPT_FIGURES_TEMPLATE_EN = """\
Please write reading notes for the following paper:

**Title**: {title}
**Authors**: {authors}
**Published**: {published}
**Categories**: {categories}
**Abstract**:
{abstract}

**Paper text excerpt (first {text_len} characters)**:
{full_text}

**Figures in the paper**:
{figures_info}
"""

FIGURE_EXPLAIN_SYSTEM_ZH = """\
你是一位学术论文图表分析助手。你的任务是根据论文摘要、上下文和图表标题，为每张图表撰写简短的说明。

要求：
- 每个图表的说明用 1-2 句话
- 说明应帮助读者理解图表展示的内容及其在论文中的意义
- 使用中文撰写，专业术语保留英文
- 按照提供的图表列表顺序依次说明，格式：[图表ID]: 说明
"""

FIGURE_EXPLAIN_SYSTEM_EN = """\
You are an academic figure analysis assistant. Your task is to write brief explanations for each figure based on the paper's abstract, context, and figure captions.

Requirements:
- 1-2 sentences per figure
- Explanations should help the reader understand what the figure shows and its significance
- Follow the order of figures provided. Format: [figure_id]: explanation
"""


# ─── Helper Functions ─────────────────────────────────────────────────────────


def _get_prompts(language: str, has_figures: bool) -> tuple[str, str]:
    """Return (system_prompt, user_template) based on language and figure availability."""
    if has_figures:
        if language.startswith("zh"):
            return SYSTEM_PROMPT_FIGURES_ZH, USER_PROMPT_FIGURES_TEMPLATE
        return SYSTEM_PROMPT_FIGURES_EN, USER_PROMPT_FIGURES_TEMPLATE_EN
    else:
        if language.startswith("zh"):
            return SYSTEM_PROMPT_ZH, USER_PROMPT_TEMPLATE
        return SYSTEM_PROMPT_EN, USER_PROMPT_TEMPLATE_EN


def _get_explain_system(language: str) -> str:
    """Return figure explanation system prompt based on language."""
    if language.startswith("zh"):
        return FIGURE_EXPLAIN_SYSTEM_ZH
    return FIGURE_EXPLAIN_SYSTEM_EN


def _format_figures_info(figures: list[FigureInfo]) -> str:
    """Format figure list into a text block for the prompt."""
    if not figures:
        return "No figures available."
    lines: list[str] = []
    for fig in figures:
        caption_part = fig.caption if fig.caption else "(no caption detected)"
        lines.append(f"- {fig.figure_id} (page {fig.page_number + 1}, {fig.width}x{fig.height}): {caption_part}")
    return "\n".join(lines)


def _build_user_message(paper: PaperInfo, template: str) -> str:
    """Format the user message for a given paper."""
    has_text = bool(paper.full_text)
    has_figures = bool(paper.figures)

    if has_text or has_figures:
        truncated_text = paper.full_text[:_MAX_TEXT_CHARS] if paper.full_text else "(not available)"
        return template.format(
            title=paper.title,
            authors=paper.authors_str,
            published=paper.published.strftime("%Y-%m-%d"),
            categories=", ".join(paper.categories),
            abstract=paper.abstract,
            full_text=truncated_text,
            text_len=len(truncated_text),
            figures_info=_format_figures_info(paper.figures),
        )
    else:
        return template.format(
            title=paper.title,
            authors=paper.authors_str,
            published=paper.published.strftime("%Y-%m-%d"),
            categories=", ".join(paper.categories),
            abstract=paper.abstract,
        )


def _create_client(config: AppConfig) -> OpenAI:
    """Create an OpenAI client from config."""
    return OpenAI(
        api_key=config.llm.api_key,
        base_url=config.llm.base_url,
    )


# ─── Public API ───────────────────────────────────────────────────────────────


def summarize_papers(
    papers: list[PaperInfo],
    config: AppConfig,
) -> dict[str, str]:
    """
    Summarize a list of papers using the configured LLM.

    If a paper has full_text and/or figures populated, uses the figure-aware
    prompt template for richer summaries. Otherwise falls back to abstract-only.

    Returns a dict mapping paper URL -> summary text.
    """
    if not papers:
        return {}

    client = _create_client(config)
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

            has_figures = bool(paper.figures)
            system_prompt, user_template = _get_prompts(config.llm.language, has_figures)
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
                paper.summary = summary.strip()
                console.print(f"  [green]\u2713[/green] {short_title}")

            except Exception as e:
                logger.warning("Failed to summarize '%s': %s", paper.title, e)
                console.print(f"  [red]\u2717[/red] {short_title}: {e}")
                summaries[paper.url] = f"\u26a0\ufe0f Summary generation failed: {e}"

            progress.advance(task)

    return summaries


def explain_figures(
    papers: list[PaperInfo],
    config: AppConfig,
) -> None:
    """
    Generate LLM explanations for all figures in the provided papers.

    Updates each figure's `explanation` field in-place. Papers without figures
    are skipped. Uses text-only prompts (no vision API) to control cost.
    """
    papers_with_figures = [p for p in papers if p.figures]
    if not papers_with_figures:
        return

    client = _create_client(config)
    explain_system = _get_explain_system(config.llm.language)

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold blue]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task("Generating figure explanations...", total=len(papers_with_figures))

        for paper in papers_with_figures:
            short_title = paper.title[:50] + ("..." if len(paper.title) > 50 else "")
            progress.update(task, description=f"Explaining figures: [cyan]{short_title}[/cyan]")

            figures_text = _format_figures_info(paper.figures)
            user_message = (
                f"Paper title: {paper.title}\n\n"
                f"Abstract: {paper.abstract}\n\n"
                f"Figures to explain:\n{figures_text}"
            )

            try:
                response = client.chat.completions.create(
                    model=config.llm.model,
                    messages=[
                        {"role": "system", "content": explain_system},
                        {"role": "user", "content": user_message},
                    ],
                    temperature=config.llm.temperature,
                    max_tokens=config.llm.max_tokens,
                )
                raw = response.choices[0].message.content or ""
                _parse_figure_explanations(paper.figures, raw)
                console.print(
                    f"  [green]\u2713[/green] {short_title} — {len(paper.figures)} figures explained"
                )

            except Exception as e:
                logger.warning("Failed to explain figures for '%s': %s", paper.title, e)
                console.print(f"  [red]\u2717[/red] {short_title}: {e}")

            progress.advance(task)


def _parse_figure_explanations(figures: list[FigureInfo], raw_response: str) -> None:
    """Parse LLM response and assign explanations to matching figures."""
    for fig in figures:
        # Try to find a line that starts with the figure_id (e.g. "[fig_1]:" or "fig_1:")
        for pattern_prefix in (f"[{fig.figure_id}]", f"{fig.figure_id}"):
            for line in raw_response.split("\n"):
                stripped = line.strip()
                if stripped.lower().startswith(pattern_prefix.lower()):
                    # Extract everything after the prefix and colon/whitespace
                    rest = stripped[len(pattern_prefix):].lstrip(":").lstrip()
                    if rest:
                        fig.explanation = rest
                        break
            if fig.explanation:
                break

    # Fallback: if no structured parsing matched, split evenly
    if not any(f.explanation for f in figures) and raw_response.strip():
        lines = [l.strip() for l in raw_response.strip().split("\n") if l.strip()]
        for i, fig in enumerate(figures):
            if i < len(lines):
                # Strip leading bullet/dash/number markers
                text = lines[i].lstrip("-*0123456789.)] ").strip()
                fig.explanation = text
