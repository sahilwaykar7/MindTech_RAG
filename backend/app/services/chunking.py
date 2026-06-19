"""
Structure-aware recursive text chunking for RAG ingestion.

Strategy (demo/production default):
- Split on paragraphs, then lines, sentences, clauses, words—never mid-sentence when possible
- Target ~600 tokens per chunk (configurable) using tiktoken (``CHUNK_ENCODING``)
- ~15% token overlap between consecutive chunks so facts spanning boundaries are retrievable

Why token-based sizing: OpenAI embeddings have per-input token limits; aligning chunk
size with the same tokenizer (``cl100k_base``) keeps chunks predictable for the API.
"""

import logging
import re
from dataclasses import dataclass

import tiktoken

from app.services.pdf_loader import PageText

logger = logging.getLogger(__name__)

# Order matters: try coarse structure before fine splits.
_RECURSIVE_SEPARATORS: list[str] = ["\n\n", "\n", ". ", "; ", ", ", " "]

# Split after sentence-ending punctuation followed by whitespace.
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")


@dataclass
class TextChunk:
    """One segment stored in Chroma with optional source page for citations."""

    text: str
    page_number: int | None
    chunk_index: int
    source_title: str = "" 


def _get_encoding(encoding_name: str) -> tiktoken.Encoding:
    """Load tiktoken vocabulary (e.g. cl100k_base for OpenAI embedding models)."""
    return tiktoken.get_encoding(encoding_name)


def count_tokens(text: str, enc: tiktoken.Encoding) -> int:
    """Count tokens in ``text`` using the configured encoding."""
    return len(enc.encode(text))


def _split_by_separator(text: str, separator: str) -> list[str]:
    """
    Split text on one separator type, returning non-empty stripped parts.

    Returns a single-element list if the separator does not divide the text
    (caller tries the next separator in the recursive chain).
    """
    if separator == "\n\n":
        parts = re.split(r"\n\s*\n", text)
    elif separator == "\n":
        parts = text.split("\n")
    elif separator == ". ":
        parts = [p.strip() for p in _SENTENCE_END.split(text) if p.strip()]
        if len(parts) > 1:
            return parts
        return [text] if text.strip() else []
    else:
        parts = text.split(separator)

    return [p.strip() for p in parts if p.strip()]


def _hard_split_by_tokens(text: str, max_tokens: int, enc: tiktoken.Encoding) -> list[str]:
    """
    Last-resort split when no structural separator works (e.g. one long token run).

    Splits on token indices so every piece is <= max_tokens.
    """
    tokens = enc.encode(text)
    pieces: list[str] = []
    start = 0
    while start < len(tokens):
        end = min(start + max_tokens, len(tokens))
        pieces.append(enc.decode(tokens[start:end]))
        start = end
    return pieces


def split_oversized_text(
    text: str,
    max_tokens: int,
    enc: tiktoken.Encoding,
    separators: list[str] | None = None,
) -> list[str]:
    """
    Recursively split text until each piece fits within ``max_tokens``.

    Args:
        text: Paragraph or segment that exceeded the chunk budget.
        max_tokens: Token limit per piece.
        enc: tiktoken encoding instance.
        separators: Override default recursive separator list.

    Returns:
        List of smaller strings, each <= max_tokens.
    """
    text = text.strip()
    if not text:
        return []
    if count_tokens(text, enc) <= max_tokens:
        return [text]

    seps = separators if separators is not None else _RECURSIVE_SEPARATORS
    for separator in seps:
        parts = _split_by_separator(text, separator)
        if len(parts) > 1:
            result: list[str] = []
            for part in parts:
                result.extend(split_oversized_text(part, max_tokens, enc, seps))
            return result

    return _hard_split_by_tokens(text, max_tokens, enc)


def _merge_units(
    units: list[tuple[int, str]],
    max_tokens: int,
    enc: tiktoken.Encoding,
) -> list[tuple[int, str]]:
    """
    Greedy merge of (page_number, paragraph) units into chunks <= max_tokens.

    Page number attached to a chunk is the page of the first unit in that chunk
    (used for citation when a chunk spans content from one page only in practice).
    """
    merged: list[tuple[int, str]] = []
    current_page: int | None = None
    current_parts: list[str] = []
    current_tokens = 0

    def flush() -> None:
        nonlocal current_page, current_parts, current_tokens
        if current_parts:
            merged.append((current_page, "\n\n".join(current_parts)))
        current_page = None
        current_parts = []
        current_tokens = 0

    for page_num, unit_text in units:
        unit_tokens = count_tokens(unit_text, enc)
        join_tokens = 2 if current_parts else 0  # approximate "\n\n" separator tokens

        if unit_tokens > max_tokens:
            flush()
            for piece in split_oversized_text(unit_text, max_tokens, enc):
                merged.append((page_num, piece))
            continue

        if current_tokens + join_tokens + unit_tokens <= max_tokens:
            if not current_parts:
                current_page = page_num
            current_parts.append(unit_text)
            current_tokens += join_tokens + unit_tokens
        else:
            flush()
            current_page = page_num
            current_parts = [unit_text]
            current_tokens = unit_tokens

    flush()
    return merged


def _apply_token_overlap(
    chunks: list[tuple[int, str]],
    overlap_tokens: int,
    max_tokens: int,
    enc: tiktoken.Encoding,
) -> list[tuple[int, str]]:
    """
    Prepend tail of previous chunk to the next for contextual continuity.

    Overlap is capped at half of max_tokens so a chunk is not dominated by repetition.
  If combined text exceeds max_tokens, overlap is skipped for that boundary.
    """
    if overlap_tokens <= 0 or len(chunks) <= 1:
        return chunks

    max_overlap = max(1, max_tokens // 2)
    overlap_tokens = min(overlap_tokens, max_overlap)

    overlapped: list[tuple[int, str]] = [chunks[0]]
    for page_num, text in chunks[1:]:
        prev_page, prev_text = overlapped[-1]
        prev_tokens = enc.encode(prev_text)
        if len(prev_tokens) <= overlap_tokens:
            prefix = prev_text
        else:
            prefix = enc.decode(prev_tokens[-overlap_tokens:]).strip()

        if prefix:
            combined = f"{prefix}\n\n{text}"
            if count_tokens(combined, enc) > max_tokens:
                combined = text
            else:
                page_num = prev_page
        else:
            combined = text

        overlapped.append((page_num, combined))

    return overlapped


def chunk_pages(
    pages: list[PageText],
    chunk_size_tokens: int = 600,
    chunk_overlap_tokens: int = 90,
    encoding_name: str = "cl100k_base",
    source_title: str = "",  # ADD THIS
) -> list[TextChunk]:
    """
    Main entry: convert extracted PDF pages into indexed ``TextChunk`` list.

    Pipeline:
    1. Split each page into paragraph units (by ``\\n\\n``)
    2. Subdivide oversized paragraphs recursively
    3. Merge units up to ``chunk_size_tokens``
    4. Apply token overlap between adjacent chunks

    Args:
        pages: Output from ``extract_text_from_pdf``.
        chunk_size_tokens: Target max tokens per chunk (from settings).
        chunk_overlap_tokens: Tokens repeated from end of chunk N at start of N+1.
        encoding_name: tiktoken encoding name (``CHUNK_ENCODING``).

    Returns:
        Ordered chunks with global ``chunk_index`` for stable metadata.
    """
    enc = _get_encoding(encoding_name)
    overlap_tokens = min(chunk_overlap_tokens, chunk_size_tokens // 2)

    units: list[tuple[int, str]] = []
    for page in pages:
        paragraphs = [p.strip() for p in page.text.split("\n\n") if p.strip()]
        if not paragraphs:
            continue
        for para in paragraphs:
            if count_tokens(para, enc) <= chunk_size_tokens:
                units.append((page.page_number, para))
            else:
                for piece in split_oversized_text(para, chunk_size_tokens, enc):
                    units.append((page.page_number, piece))

    if not units:
        return []

    merged = _merge_units(units, chunk_size_tokens, enc)
    merged = _apply_token_overlap(merged, overlap_tokens, chunk_size_tokens, enc)

    chunks: list[TextChunk] = []
    for index, (page_number, text) in enumerate(merged):
        chunks.append(
            TextChunk(
                text=text.strip(),
                page_number=page_number,
                chunk_index=index,
                source_title=source_title,
            )
        )

    logger.info(
        "Chunked %d page(s) into %d chunks (target=%d tokens, overlap=%d tokens)",
        len(pages),
        len(chunks),
        chunk_size_tokens,
        overlap_tokens,
    )
    return chunks
