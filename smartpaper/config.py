"""Configuration management for SmartPaper."""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml
from rich.console import Console

console = Console()

# Default config location
DEFAULT_CONFIG_DIR = Path.home() / ".config" / "smartpaper"
DEFAULT_CONFIG_PATH = DEFAULT_CONFIG_DIR / "config.yaml"

# Default output directory
DEFAULT_OUTPUT_DIR = Path.home() / "SmartPaper"


@dataclass
class LLMConfig:
    """LLM API configuration."""

    api_key: str = ""
    base_url: str = ""
    model: str = "gpt-4o-mini"
    temperature: float = 0.3
    max_tokens: int = 2000
    language: str = "zh-CN"  # Summary output language: zh-CN, en, etc.


@dataclass
class SearchConfig:
    """Arxiv search configuration."""

    keywords: list[str] = field(default_factory=lambda: ["machine learning"])
    max_results_per_keyword: int = 5
    categories: list[str] = field(default_factory=list)  # e.g. ["cs.AI", "cs.CL"]
    sort_by: str = "submittedDate"  # submittedDate, lastUpdatedDate, relevance


@dataclass
class OutputConfig:
    """Output configuration."""

    directory: str = str(DEFAULT_OUTPUT_DIR)
    filename_format: str = "{date}"
    group_by_keyword: bool = False


@dataclass
class FigureConfig:
    """Figure extraction configuration."""

    enabled: bool = True
    min_width: int = 150
    min_height: int = 150
    max_figures: int = 2
    figures_dir: str = "figures"


@dataclass
class ScheduleConfig:
    """Schedule configuration."""

    enabled: bool = False
    time: str = "09:00"  # Daily execution time (HH:MM)


@dataclass
class AppConfig:
    """Top-level application configuration."""

    llm: LLMConfig = field(default_factory=LLMConfig)
    search: SearchConfig = field(default_factory=SearchConfig)
    output: OutputConfig = field(default_factory=OutputConfig)
    figure: FigureConfig = field(default_factory=FigureConfig)
    schedule: ScheduleConfig = field(default_factory=ScheduleConfig)


def _dataclass_to_dict(obj: object) -> dict:
    """Recursively convert a dataclass instance to a dict."""
    if hasattr(obj, "__dataclass_fields__"):
        return {k: _dataclass_to_dict(v) for k, v in obj.__dict__.items()}
    if isinstance(obj, list):
        return [_dataclass_to_dict(i) for i in obj]
    return obj


def _dict_to_dataclass(cls, data: dict):
    """Recursively build a dataclass from a dict, tolerating missing / extra keys."""
    if not hasattr(cls, "__dataclass_fields__"):
        return data

    field_types = {f.name: f.type for f in cls.__dataclass_fields__.values()}
    kwargs = {}
    for fname, ftype in field_types.items():
        if fname not in data:
            continue  # use default
        val = data[fname]
        # Resolve string annotations to actual types
        resolved = _resolve_type(ftype, cls)
        if resolved and hasattr(resolved, "__dataclass_fields__"):
            val = _dict_to_dataclass(resolved, val)
        kwargs[fname] = val
    return cls(**kwargs)


def _resolve_type(annotation, parent_cls=None):
    """Best-effort type resolution for dataclass field annotations."""
    if isinstance(annotation, type):
        return annotation
    if isinstance(annotation, str):
        # Try to look up in the module globals
        module = sys.modules.get(parent_cls.__module__, None) if parent_cls else None
        if module:
            return getattr(module, annotation, None)
    return None


# ─── Public API ───────────────────────────────────────────────────────────────


def generate_default_config(path: Optional[Path] = None) -> Path:
    """Generate a default config YAML file. Returns the path written to."""
    path = path or DEFAULT_CONFIG_PATH
    path.parent.mkdir(parents=True, exist_ok=True)

    default = AppConfig()
    data = _dataclass_to_dict(default)

    # Add helpful comments via a header
    header = """\
# ═══════════════════════════════════════════════════════════════════
# SmartPaper Configuration
# ═══════════════════════════════════════════════════════════════════
#
# llm.api_key:    Your LLM API Key (required)
# llm.base_url:   API endpoint URL (required, e.g. https://api.openai.com/v1)
# llm.model:      Model name to use
# llm.language:   Summary output language (zh-CN = Chinese, en = English)
#
# search.keywords:                Search keyword list
# search.max_results_per_keyword: Number of papers to fetch per keyword
# search.categories:              Restrict to arxiv categories (optional, e.g. cs.AI, cs.CL)
#
# output.directory:       Output directory for Markdown files
# output.group_by_keyword: Whether to generate separate files per keyword
#
# figure.enabled:     Enable figure extraction from PDFs
# figure.min_width:   Minimum image width in pixels to keep
# figure.min_height:  Minimum image height in pixels to keep
# figure.max_figures: Maximum key figures to include per paper (1-2 recommended)
# figure.figures_dir: Subdirectory name for saving extracted figures
#
# schedule.enabled:  Enable daily scheduled task
# schedule.time:     Daily execution time (HH:MM format, 24-hour)
# ═══════════════════════════════════════════════════════════════════

"""
    with open(path, "w", encoding="utf-8") as f:
        f.write(header)
        yaml.dump(data, f, default_flow_style=False, allow_unicode=True, sort_keys=False)

    return path


def load_config(path: Optional[Path] = None) -> AppConfig:
    """Load configuration from a YAML file. Falls back to defaults for missing keys."""
    path = path or DEFAULT_CONFIG_PATH

    if not path.exists():
        console.print(
            f"[yellow]⚠ Config file not found: {path}[/yellow]\n"
            f"  Run [bold cyan]smartpaper init[/bold cyan] to generate a default config."
        )
        return AppConfig()

    with open(path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f) or {}

    return _dict_to_dataclass(AppConfig, raw)


def validate_config(config: AppConfig) -> list[str]:
    """Validate config, returning a list of error messages (empty = valid)."""
    errors: list[str] = []

    if not config.llm.api_key:
        errors.append("llm.api_key is not set — please fill in your API Key in the config file")
    if not config.llm.base_url:
        errors.append("llm.base_url is not set — please fill in the API endpoint URL in the config file")
    if not config.search.keywords:
        errors.append("search.keywords is empty — please set at least one search keyword")
    if config.search.max_results_per_keyword < 1:
        errors.append("search.max_results_per_keyword must be >= 1")

    output_dir = Path(config.output.directory)
    if not output_dir.exists():
        try:
            output_dir.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            errors.append(f"Cannot create output directory {output_dir}: {e}")

    return errors
