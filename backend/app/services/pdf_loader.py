"""
PDF text extraction and normalization.

Uses pypdf for text-based PDFs (selectable text). Output preserves paragraph
breaks (``\\n\\n``) because the chunker splits on structure—not raw character windows.

We fix common PDF artifacts (hyphenation across lines) before chunking to improve retrieval quality.
"""

import logging
import re
from dataclasses import dataclass
from pathlib import Path

from pypdf import PdfReader

logger = logging.getLogger(__name__)

# "word-\\nword" → "wordword" when PDF line-wrap breaks hyphenated terms.
_HYPHEN_LINE_BREAK = re.compile(r"(\w)-\n(\w)")


@dataclass
class PageText:
    """Extracted plain text for one PDF page plus 1-based page number for citations."""

    page_number: int
    text: str


def clean_pdf_page_text(raw: str) -> str:
    """
    Normalize a single page's raw extract while keeping paragraph boundaries.

    Args:
        raw: Text returned by pypdf for one page.

    Returns:
        Cleaned text with paragraphs joined by ``\\n\\n``.
    """
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    text = _HYPHEN_LINE_BREAK.sub(r"\1\2", text)

    paragraphs: list[str] = []
    for block in re.split(r"\n\s*\n", text):
        line = " ".join(block.split())
        if line.strip():
            paragraphs.append(line.strip())

    if paragraphs:
        return "\n\n".join(paragraphs)

    # Fallback: single block with no blank-line paragraphs detected.
    single = " ".join(text.split())
    return single.strip()


def extract_text_from_pdf(path: Path) -> tuple[list[PageText], int]:
    """
    Read all pages from a PDF on disk.

    Args:
        path: Absolute or relative path to a ``.pdf`` file.

    Returns:
        Tuple of (non-empty pages with text, total page count including empty pages).

    Raises:
        ValueError: If no selectable text could be extracted (e.g. scanned image PDF).
    """
    reader = PdfReader(str(path))
    pages: list[PageText] = []
    for i, page in enumerate(reader.pages, start=1):
        raw = page.extract_text() or ""
        cleaned = clean_pdf_page_text(raw)
        if cleaned:
            pages.append(PageText(page_number=i, text=cleaned))
    if not pages:
        raise ValueError(
            "No extractable text found in PDF. Ensure the file contains selectable text."
        )
    return pages, len(reader.pages)
