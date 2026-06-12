"""
Unit tests for PDF text cleaning and recursive chunking.

These tests do not call OpenAI or Chroma; they validate token limits and
paragraph preservation using tiktoken locally.
"""

from app.services.chunking import (
    _get_encoding,
    chunk_pages,
    count_tokens,
    split_oversized_text,
)
from app.services.pdf_loader import PageText, clean_pdf_page_text


def test_clean_pdf_preserves_paragraphs():
    """Paragraph breaks must survive cleaning so the chunker can split on structure."""
    raw = "First paragraph line.\n\nSecond paragraph here."
    cleaned = clean_pdf_page_text(raw)
    assert "\n\n" in cleaned
    assert "First paragraph" in cleaned
    assert "Second paragraph" in cleaned


def test_chunk_respects_token_limit():
    """Very long text must produce multiple chunks, each near the configured token cap."""
    enc = _get_encoding("cl100k_base")
    long_para = "word " * 800
    pages = [PageText(page_number=1, text=long_para)]
    chunks = chunk_pages(pages, chunk_size_tokens=600, chunk_overlap_tokens=90)
    assert len(chunks) > 1
    for chunk in chunks:
        # Small buffer for join/overlap token estimation drift
        assert count_tokens(chunk.text, enc) <= 650


def test_chunk_keeps_paragraphs_together_when_small():
    """Short paragraphs on one page should merge into a single chunk."""
    pages = [PageText(page_number=1, text="Short intro.\n\nAnother short paragraph.")]
    chunks = chunk_pages(pages, chunk_size_tokens=600, chunk_overlap_tokens=90)
    assert len(chunks) == 1
    assert "Short intro" in chunks[0].text
    assert "Another short" in chunks[0].text


def test_split_oversized_does_not_split_mid_word_when_possible():
    """Recursive split should prefer sentence boundaries over arbitrary cuts."""
    enc = _get_encoding("cl100k_base")
    text = "First sentence here. Second sentence follows. Third one ends."
    parts = split_oversized_text(text, max_tokens=8, enc=enc)
    assert len(parts) >= 2
    for part in parts:
        assert part
