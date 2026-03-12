# SmartPaper

Automated arxiv paper discovery, figure extraction, and LLM-powered summarization. Fetches the latest papers by keyword, downloads PDFs, extracts key figures, generates concise reading notes with figure references, and outputs beautifully formatted Markdown files — on demand or on a daily schedule.

## Features

- **Keyword-based search** — Fetch latest papers from arxiv by configurable keywords and categories
- **PDF download & caching** — Download paper PDFs with automatic caching (skips already-downloaded files)
- **Figure extraction** — Extract, filter, and rank figures from PDFs using PyMuPDF with smart caption detection
- **Figure-aware LLM summarization** — Summaries reference key figures; each figure gets an LLM-generated explanation
- **Markdown output** — Generate clean `.md` files with metadata tables, embedded figures, collapsible abstracts, and table of contents
- **Text-only fallback** — Gracefully degrades to abstract-only summarization when PDFs or figures are unavailable
- **Daily scheduling** — Run automatically at a configured time each day
- **Multilingual** — Summaries in Chinese (`zh-CN`) or English (`en`) via prompt templates
- **Beautiful CLI** — Rich terminal output with progress bars, tables, and color

## Quick Start

### 1. Create the conda environment

```bash
conda create -n smartpaper python=3.11 -y
conda activate smartpaper
pip install arxiv openai rich typer pyyaml jinja2 schedule pymupdf pillow tqdm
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

Papers are fetched, PDFs downloaded, figures extracted, and everything is summarized and saved to `~/SmartPaper/` (configurable).

To run without figure extraction (faster, text-only):

```bash
python -m smartpaper run --no-figures
```

## Pipeline

When figures are enabled (default), the pipeline runs 6 steps:

```
1. Fetch       — Search arxiv for papers matching keywords
2. Download    — Download paper PDFs (with caching)
3. Extract Text — Parse full text from PDFs via PyMuPDF
4. Extract Figures — Extract, filter, and rank figures from PDFs
5. Summarize   — LLM generates figure-aware summaries + figure explanations
6. Render      — Generate Markdown with embedded figures and explanations
```

When figures are disabled (`--no-figures` or `figure.enabled: false`), it runs the original 3-step pipeline:

```
1. Fetch → 2. Summarize → 3. Render
```

## CLI Reference

All commands support `--config / -c` to specify a custom config file path.

### `smartpaper init`

Generate a default configuration file.

```bash
python -m smartpaper init
python -m smartpaper init --config ./my-config.yaml
```

### `smartpaper run`

Run the full pipeline.

```bash
python -m smartpaper run
python -m smartpaper run -k "transformer" -k "diffusion model" -n 10
python -m smartpaper run --output ./notes
python -m smartpaper run --no-figures
```

| Option | Description |
|--------|-------------|
| `-k / --keyword` | Search keywords (repeatable, overrides config) |
| `-n / --max-results` | Papers per keyword (overrides config) |
| `-o / --output` | Output directory (overrides config) |
| `--no-figures` | Disable figure extraction (text-only mode) |

### `smartpaper fetch`

Fetch papers **without** LLM summarization — useful for testing your search keywords.

```bash
python -m smartpaper fetch -k "attention mechanism" -n 3
```

### `smartpaper config`

Display the current configuration in a formatted table (includes figure settings).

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

# Figure extraction settings
figure:
  enabled: true            # Enable figure extraction from PDFs
  min_width: 150           # Minimum image width in pixels to keep
  min_height: 150          # Minimum image height in pixels to keep
  max_figures: 2           # Maximum key figures per paper (teaser/pipeline)
  figures_dir: figures     # Subdirectory name for saving extracted figures

# Schedule settings
schedule:
  enabled: false
  time: '09:00'            # Daily run time (24-hour HH:MM)
```

## Output Example

Each run produces a Markdown file like `2026-03-10.md` with embedded figures:

```markdown
# SmartPaper Daily Digest — 2026-03-10

> **Papers**: 5
> **Generated**: 2026-03-10 09:00:12

---

## Paper Title One

| Field | Details |
|-------|---------|
| **Authors** | Alice Smith, Bob Jones |
| **Published** | 2026-03-09 |
| **Categories** | `cs.AI` (cs.AI, cs.LG) |
| **Paper Link** | https://arxiv.org/abs/... |
| **PDF Link** | https://arxiv.org/pdf/... |

### Summary

This paper proposes a novel approach to... The key contributions include...
Figure 1 illustrates the overall architecture...

### Key Figures

**Fig 1** (page 3)

![Figure 1: Model architecture overview](2026-03-10_figures/2603.01234v1_fig_1.png)

*Figure 1: Model architecture overview*

> This figure shows the end-to-end architecture of the proposed model,
> highlighting the novel attention mechanism between encoder and decoder.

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
    ├── cli.py               # Typer CLI commands (--no-figures flag)
    ├── config.py            # YAML config management (dataclasses)
    ├── fetcher.py           # Arxiv paper fetching, deduplication & PDF download
    ├── pdf_parser.py        # PDF full-text extraction (PyMuPDF)
    ├── figure_extractor.py  # Figure extraction, filtering & ranking (PyMuPDF + Pillow)
    ├── summarizer.py        # LLM summarization & figure explanation (OpenAI-compatible)
    ├── renderer.py          # Markdown generation with embedded figures
    ├── pipeline.py          # 6-step pipeline orchestration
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
| `pymupdf` | PDF parsing, text & figure extraction |
| `pillow` | Image format conversion & normalization |
| `tqdm` | Progress bars (PDF download) |

## License

MIT
