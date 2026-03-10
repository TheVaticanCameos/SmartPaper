# SmartPaper

Automated arxiv paper discovery and LLM-powered summarization. Fetches the latest papers by keyword, generates concise reading notes, and outputs beautifully formatted Markdown files — on demand or on a daily schedule.

## Features

- **Keyword-based search** — Fetch latest papers from arxiv by configurable keywords and categories
- **LLM summarization** — Summarize papers into structured reading notes using any OpenAI-compatible API
- **Markdown output** — Generate clean `.md` files with metadata tables, collapsible abstracts, and table of contents
- **Daily scheduling** — Run automatically at a configured time each day
- **Multilingual** — Summaries in Chinese (`zh-CN`) or English (`en`) via prompt templates
- **Beautiful CLI** — Rich terminal output with progress bars, tables, and color

## Quick Start

### 1. Create the conda environment

```bash
conda create -n smartpaper python=3.11 -y
conda activate smartpaper
pip install arxiv openai rich typer pyyaml jinja2 schedule
```

### 2. Initialize configuration

```bash
python -m smartpaper init
```

This creates `~/.config/smartpaper/config.yaml` with sensible defaults and helpful comments.

### 3. Edit the config file

Open `~/.config/smartpaper/config.yaml` and fill in:

```yaml
llm:
  api_key: 'your-api-key-here'
  base_url: 'https://api.openai.com/v1'   # or any OpenAI-compatible endpoint
  model: gpt-4o-mini
  language: zh-CN                          # zh-CN for Chinese, en for English

search:
  keywords:
    - machine learning
    - large language models
  max_results_per_keyword: 5
```

### 4. Run

```bash
python -m smartpaper run
```

Papers are fetched, summarized, and saved to `~/SmartPaper/` (configurable).

## CLI Reference

All commands support `--config / -c` to specify a custom config file path.

### `smartpaper init`

Generate a default configuration file.

```bash
python -m smartpaper init
python -m smartpaper init --config ./my-config.yaml
```

### `smartpaper run`

Run the full **fetch → summarize → render** pipeline.

```bash
python -m smartpaper run
python -m smartpaper run -k "transformer" -k "diffusion model" -n 10
python -m smartpaper run --output ./notes
```

| Option | Description |
|--------|-------------|
| `-k / --keyword` | Search keywords (repeatable, overrides config) |
| `-n / --max-results` | Papers per keyword (overrides config) |
| `-o / --output` | Output directory (overrides config) |

### `smartpaper fetch`

Fetch papers **without** LLM summarization — useful for testing your search keywords.

```bash
python -m smartpaper fetch -k "attention mechanism" -n 3
```

### `smartpaper config`

Display the current configuration in a formatted table.

```bash
python -m smartpaper config
```

### `smartpaper serve`

Start a long-running process that executes the pipeline daily at the configured time.

```bash
python -m smartpaper serve
```

Requires `schedule.enabled: true` and `schedule.time` to be set in the config.

## Configuration

The config file lives at `~/.config/smartpaper/config.yaml` by default.

```yaml
# LLM settings
llm:
  api_key: ''              # Your LLM API Key (required)
  base_url: ''             # API endpoint URL (required)
  model: gpt-4o-mini       # Model name
  temperature: 0.3         # Generation temperature
  max_tokens: 2000         # Max tokens per summary
  language: zh-CN          # Summary language: zh-CN or en

# Search settings
search:
  keywords:                # List of search keywords
    - machine learning
  max_results_per_keyword: 5
  categories: []           # Optional arxiv category filter (e.g. cs.AI, cs.CL)
  sort_by: submittedDate   # submittedDate, lastUpdatedDate, or relevance

# Output settings
output:
  directory: ~/SmartPaper   # Where Markdown files are saved
  filename_format: '{date}' # Filename template ({date}, {keyword}, {year}, {month}, {day})
  group_by_keyword: false   # true = separate file per keyword

# Schedule settings
schedule:
  enabled: false
  time: '09:00'            # Daily run time (24-hour HH:MM)
```

## Output Example

Each run produces a Markdown file like `2026-03-10.md`:

```markdown
# SmartPaper Daily Digest — 2026-03-10

> **Papers**: 5
> **Generated**: 2026-03-10 09:00:12

---

## Table of Contents

1. [Paper Title One](#paper-title-one)
2. [Paper Title Two](#paper-title-two)
...

---

## Paper Title One

| Field | Details |
|-------|---------|
| **Authors** | Alice Smith, Bob Jones |
| **Affiliations** | MIT, Stanford |
| **Published** | 2026-03-09 |
| **Categories** | `cs.AI` (cs.AI, cs.LG) |
| **Paper Link** | https://arxiv.org/abs/... |
| **PDF Link** | https://arxiv.org/pdf/... |

### Summary

This paper proposes a novel approach to... The key contributions include...

<details>
<summary>Original Abstract (click to expand)</summary>

> We present a new method for...

</details>

---
```

## Project Structure

```
SmartPaper/
├── run.py                  # Convenience entry point
├── README.md
└── smartpaper/
    ├── __init__.py          # Package metadata & version
    ├── __main__.py          # python -m smartpaper support
    ├── cli.py               # Typer CLI commands
    ├── config.py            # YAML config management (dataclasses)
    ├── fetcher.py           # Arxiv paper fetching & deduplication
    ├── summarizer.py        # LLM summarization (OpenAI-compatible)
    ├── renderer.py          # Markdown file generation
    ├── pipeline.py          # Orchestrates fetch → summarize → render
    └── scheduler.py         # Daily scheduling with graceful shutdown
```

## Dependencies

| Package | Purpose |
|---------|---------|
| `arxiv` | Arxiv API client |
| `openai` | LLM API (OpenAI-compatible) |
| `rich` | Beautiful terminal output |
| `typer` | CLI framework |
| `pyyaml` | YAML config parsing |
| `jinja2` | Template rendering |
| `schedule` | Daily task scheduling |

## License

MIT
