"""PDF text extraction using PyMuPDF."""

from __future__ import annotations

import logging
from pathlib import Path

import fitz

logger = logging.getLogger(__name__)


def extract_text(pdf_path: str) -> str:
    """Extract full text from a PDF file, concatenating all pages."""
    path = Path(pdf_path)
    if not path.exists():
        logger.warning("PDF not found: %s", pdf_path)
        return ""

    try:
        doc = fitz.open(str(path))
        pages: list[str] = []
        for page in doc:
            text = page.get_text("text")
            if text.strip():
                pages.append(text)
        doc.close()
        return "\n\n".join(pages)
    except Exception as e:
        logger.error("Failed to extract text from %s: %s", pdf_path, e)
        return ""
