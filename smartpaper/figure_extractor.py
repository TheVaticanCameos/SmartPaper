"""Figure extraction from PDF papers using PyMuPDF.

Extracts raster images, deduplicates grid sub-images, and ranks by
a heuristic score that favours teaser / pipeline figures (large page-span,
early page, proper "Figure N" caption).
"""

from __future__ import annotations

import io
import logging
import re
from pathlib import Path

import fitz
from PIL import Image

from .config import FigureConfig
from .fetcher import FigureInfo

logger = logging.getLogger(__name__)

_MIN_BYTE_SIZE = 2048
_MIN_COMPRESSION_RATIO = 0.01
_CAPTION_SEARCH_MARGIN = 80

_COLORSPACE_COMPONENTS: dict[str, int] = {
    "DeviceRGB": 3,
    "DeviceCMYK": 4,
    "DeviceGray": 1,
    "ICCBased": 3,
    "CalRGB": 3,
    "CalGray": 1,
    "Lab": 3,
    "Indexed": 1,
}

# Grid detection: if >= this many images on one page share roughly the same
# pixel dimensions (within _SIZE_TOLERANCE %), treat them as sub-images of a
# composite figure and discard them all.
_GRID_CLUSTER_MIN = 3
_SIZE_TOLERANCE = 0.10  # 10 %


def extract_figures(
    pdf_path: str,
    output_dir: Path,
    config: FigureConfig,
) -> list[FigureInfo]:
    """Extract, filter, de-grid, and rank figures from a PDF."""
    path = Path(pdf_path)
    if not path.exists():
        logger.warning("PDF not found: %s", pdf_path)
        return []

    output_dir.mkdir(parents=True, exist_ok=True)

    try:
        doc = fitz.open(str(path))
    except Exception as e:
        logger.error("Failed to open PDF %s: %s", pdf_path, e)
        return []

    total_pages = doc.page_count
    raw_figures: list[FigureInfo] = []
    seen_xrefs: set[int] = set()
    # Collect (page_idx, width, height) per candidate to detect grids later.
    page_size_pairs: list[tuple[int, int, int]] = []

    for page_idx in range(total_pages):
        page = doc.load_page(page_idx)
        image_list = page.get_images(full=True)

        for img_info in image_list:
            xref = img_info[0]
            smask = img_info[1]

            if xref in seen_xrefs:
                continue
            seen_xrefs.add(xref)

            width = img_info[2]
            height = img_info[3]
            if width < config.min_width or height < config.min_height:
                continue

            image_bytes = _extract_image_bytes(doc, xref, smask)
            if not image_bytes:
                continue

            if len(image_bytes) < _MIN_BYTE_SIZE:
                continue

            colorspace_name = img_info[5] if len(img_info) > 5 else ""
            colorspace_n = max(_COLORSPACE_COMPONENTS.get(str(colorspace_name), 3), 1)
            if len(image_bytes) / (width * height * colorspace_n) < _MIN_COMPRESSION_RATIO:
                continue

            fig_id = f"fig_{len(raw_figures) + 1}"
            save_path = output_dir / f"{fig_id}.png"

            if not _save_as_png(image_bytes, save_path):
                continue

            caption = _extract_caption_near_image(page, img_info)

            raw_figures.append(
                FigureInfo(
                    figure_id=fig_id,
                    page_number=page_idx,
                    file_path=str(save_path),
                    caption=caption,
                    width=width,
                    height=height,
                )
            )
            page_size_pairs.append((page_idx, width, height))

    doc.close()

    # --- Post-processing pipeline ---
    # 1. Remove grid sub-images (many same-sized images on one page)
    grid_indices = _detect_grid_indices(page_size_pairs)
    candidates = [f for i, f in enumerate(raw_figures) if i not in grid_indices]
    removed = [f for i, f in enumerate(raw_figures) if i in grid_indices]

    # 2. Score & rank remaining candidates
    figures = _score_and_select(candidates, total_pages, config.max_figures)

    # 3. Clean up everything not kept
    kept_set = set(id(f) for f in figures)
    for f in raw_figures:
        if id(f) not in kept_set:
            p = Path(f.file_path)
            if p.exists():
                p.unlink()

    logger.info(
        "Extracted %d raw, removed %d grid sub-images, kept %d key figures from %s",
        len(raw_figures),
        len(removed),
        len(figures),
        path.name,
    )
    return figures


# ---------------------------------------------------------------------------
# Grid detection
# ---------------------------------------------------------------------------

def _size_bucket(w: int, h: int) -> tuple[int, int]:
    """Quantise dimensions to nearest bucket so 253×255 ≈ 255×255."""
    step = max(10, int(max(w, h) * _SIZE_TOLERANCE))
    return (round(w / step) * step, round(h / step) * step)


def _detect_grid_indices(page_size_pairs: list[tuple[int, int, int]]) -> set[int]:
    """Return indices of images that belong to a repeated-size grid on a page."""
    # Group by (page, size_bucket)
    groups: dict[tuple[int, tuple[int, int]], list[int]] = {}
    for idx, (page, w, h) in enumerate(page_size_pairs):
        key = (page, _size_bucket(w, h))
        groups.setdefault(key, []).append(idx)

    bad: set[int] = set()
    for members in groups.values():
        if len(members) >= _GRID_CLUSTER_MIN:
            bad.update(members)
    return bad


# ---------------------------------------------------------------------------
# Smart scoring
# ---------------------------------------------------------------------------

_TEASER_KEYWORDS = re.compile(
    r"overview|pipeline|framework|architecture|system|teaser|approach|method|model",
    re.IGNORECASE,
)

_FIGURE_NUM_RE = re.compile(r"Fig(?:ure)?\.?\s*(\d+)", re.IGNORECASE)


def _score_figure(fig: FigureInfo, total_pages: int) -> float:
    """Heuristic score: higher = more likely a key paper figure.

    Signals (roughly weighted):
      page_position  – early pages strongly preferred (teaser, method)
      width          – wide images preferred (full-width diagrams)
      has_caption     – images with "Figure N:" caption are real figures
      figure_number  – lower numbers (1, 2) preferred
      caption_keywords – teaser/pipeline terms boost score
      aspect_ratio   – landscape-ish preferred over extreme portraits
    """
    score = 0.0
    page = fig.page_number

    # --- Page position (max +40) ---
    # Page 0-1: full bonus; decays linearly over the first third of the paper.
    early_fraction = max(0.0, 1.0 - page / max(total_pages * 0.33, 1))
    score += 40.0 * early_fraction

    # --- Caption presence (max +25) ---
    cap = fig.caption
    if cap:
        score += 15.0
        m = _FIGURE_NUM_RE.search(cap)
        if m:
            fig_num = int(m.group(1))
            # Figure 1 → +10,  Figure 2 → +8,  Figure 3 → +5 …
            score += max(0.0, 11.0 - fig_num * 2.5)

        if _TEASER_KEYWORDS.search(cap):
            score += 10.0

    # --- Page span / size proxy (max +20) ---
    # A teaser is typically > 1500px wide. A sub-plot is < 800px.
    width_score = min(fig.width / 2000.0, 1.0)
    score += 20.0 * width_score

    # --- Minimum area gate (penalty up to -30) ---
    # Very small images (icons, equations, thumbnails) are penalised heavily
    # regardless of caption presence. Threshold: 400×400 = 160000 px².
    area = fig.width * fig.height
    _AREA_FLOOR = 160_000  # ~400×400
    if area < _AREA_FLOOR:
        penalty = 30.0 * (1.0 - area / _AREA_FLOOR)
        score -= penalty

    # --- Aspect ratio preference (max +5) ---
    # Moderate landscape (1.2 – 3.0) is typical for pipeline diagrams.
    if fig.height > 0:
        ar = fig.width / fig.height
        if 1.0 <= ar <= 3.5:
            score += 5.0
        elif 0.6 <= ar < 1.0:
            score += 2.0

    return score


def _score_and_select(
    candidates: list[FigureInfo],
    total_pages: int,
    max_figures: int,
) -> list[FigureInfo]:
    """Score all candidates and return the top *max_figures*."""
    if not candidates:
        return []
    scored = sorted(
        candidates,
        key=lambda f: _score_figure(f, total_pages),
        reverse=True,
    )
    selected = scored[:max_figures]
    # Re-sort by page order for coherent reading experience.
    selected.sort(key=lambda f: (f.page_number, f.figure_id))
    return selected


# ---------------------------------------------------------------------------
# Image byte extraction
# ---------------------------------------------------------------------------

def _extract_image_bytes(doc: fitz.Document, xref: int, smask: int) -> bytes:
    """Extract raw image bytes, handling soft masks and CMYK conversion."""
    try:
        if smask > 0:
            pix0 = fitz.Pixmap(doc, xref)
            if pix0.alpha:
                pix0 = fitz.Pixmap(pix0, 0)
            mask = fitz.Pixmap(doc, smask)
            try:
                pix = fitz.Pixmap(pix0, mask)
            except Exception:
                pix = fitz.Pixmap(doc, xref)
            return pix.tobytes("png")

        base_image = doc.extract_image(xref)
        if not base_image or not base_image.get("image"):
            return b""

        if base_image.get("colorspace", 3) == 4:
            pix = fitz.Pixmap(doc, xref)
            pix = fitz.Pixmap(fitz.csRGB, pix)
            return pix.tobytes("png")

        return base_image["image"]
    except Exception as e:
        logger.debug("Image extraction failed for xref=%d: %s", xref, e)
        return b""


# ---------------------------------------------------------------------------
# PNG saving
# ---------------------------------------------------------------------------

def _save_as_png(image_bytes: bytes, save_path: Path) -> bool:
    """Convert arbitrary image bytes to RGB PNG via Pillow."""
    try:
        img = Image.open(io.BytesIO(image_bytes))
        if img.mode in ("CMYK", "P", "LA", "PA"):
            img = img.convert("RGBA")
        if img.mode == "RGBA":
            background = Image.new("RGB", img.size, (255, 255, 255))
            background.paste(img, mask=img.split()[3])
            img = background
        elif img.mode != "RGB":
            img = img.convert("RGB")
        img.save(str(save_path), "PNG")
        return True
    except Exception as e:
        logger.warning("Failed to save image as PNG: %s", e)
        return False


# ---------------------------------------------------------------------------
# Caption extraction
# ---------------------------------------------------------------------------

def _extract_caption_near_image(page: fitz.Page, img_info: tuple) -> str:
    """Search for a figure caption in the text region below the image bbox."""
    try:
        bbox = page.get_image_bbox(img_info)
    except Exception:
        return _fallback_caption_search(page)

    if not bbox or bbox.is_empty:
        return _fallback_caption_search(page)

    caption_rect = fitz.Rect(
        bbox.x0 - 10,
        bbox.y1,
        bbox.x1 + 10,
        bbox.y1 + _CAPTION_SEARCH_MARGIN,
    )
    caption_text = page.get_text("text", clip=caption_rect).strip()
    return _clean_caption(caption_text)


def _fallback_caption_search(page: fitz.Page) -> str:
    """Scan entire page text for any 'Figure N:' pattern."""
    page_text = page.get_text("text")
    pattern = re.compile(
        r"(Fig(?:ure)?\.?\s*\d+[.:]\s*.+?)(?:\n\n|\Z)",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(page_text)
    if match:
        return _clean_caption(match.group(1))
    return ""


def _clean_caption(text: str) -> str:
    """Extract and normalise a figure caption from raw text."""
    if not text:
        return ""
    pattern = re.compile(
        r"(Fig(?:ure)?\.?\s*\d+(\.\d+)?[.:]\s*.*)",
        re.IGNORECASE | re.DOTALL,
    )
    match = pattern.search(text)
    if match:
        caption = re.sub(r"\s+", " ", match.group(0).strip())
        return caption[:500]
    return ""
