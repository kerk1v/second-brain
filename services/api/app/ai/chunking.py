from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class TextChunk:
    chunk_index: int
    text: str
    token_count: int
    content_hash: str


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text) / 4))


def _segments(text: str) -> list[str]:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalized:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", normalized) if p.strip()]
    segments: list[str] = []
    for paragraph in paragraphs:
        if estimate_tokens(paragraph) <= 80:
            segments.append(paragraph)
            continue
        sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", paragraph) if s.strip()]
        if len(sentences) == 1:
            segments.append(paragraph)
        else:
            segments.extend(sentences)
    return segments


def _split_oversized(segment: str, max_tokens: int) -> list[str]:
    if estimate_tokens(segment) <= max_tokens:
        return [segment]
    words = segment.split()
    pieces: list[str] = []
    current: list[str] = []
    for word in words:
        candidate = " ".join([*current, word])
        if current and estimate_tokens(candidate) > max_tokens:
            pieces.append(" ".join(current))
            current = [word]
        else:
            current.append(word)
    if current:
        pieces.append(" ".join(current))
    return pieces


def _tail_tokens(text: str, target_tokens: int) -> str:
    if target_tokens <= 0 or not text.strip():
        return ""
    words = text.split()
    if not words:
        return ""
    target_chars = target_tokens * 4
    tail: list[str] = []
    size = 0
    for word in reversed(words):
        if size + len(word) + 1 > target_chars:
            break
        tail.append(word)
        size += len(word) + 1
    return " ".join(reversed(tail))


def chunk_text(
    text: str, *, max_tokens: int = 400, overlap_percent: int = 10
) -> list[TextChunk]:
    if max_tokens < 20:
        raise ValueError("max_tokens must be at least 20")
    if overlap_percent < 0 or overlap_percent >= 50:
        raise ValueError("overlap_percent must be between 0 and 50")

    max_chars = max_tokens * 4
    raw_segments: list[str] = []
    for segment in _segments(text):
        raw_segments.extend(_split_oversized(segment, max_tokens))

    chunks: list[TextChunk] = []
    current_parts: list[str] = []
    current_len = 0

    def flush() -> str:
        nonlocal current_parts, current_len
        chunk_body = "\n".join(current_parts).strip()
        current_parts = []
        current_len = 0
        return chunk_body

    for segment in raw_segments:
        sep = 1 if current_parts else 0
        seg_len = len(segment)
        if current_parts and current_len + sep + seg_len > max_chars:
            body = flush()
            chunks.append(_make_chunk(len(chunks), body))
            overlap_tokens = max(1, int(max_tokens * overlap_percent / 100))
            tail = _tail_tokens(body, overlap_tokens)
            if tail:
                current_parts = [tail]
                current_len = len(tail)
        if current_parts:
            current_parts.append(segment)
            current_len += 1 + seg_len
        else:
            current_parts = [segment]
            current_len = seg_len

    if current_parts:
        body = flush()
        if chunks and body == chunks[-1].text:
            return chunks
        chunks.append(_make_chunk(len(chunks), body))
    return chunks


def _make_chunk(index: int, text: str) -> TextChunk:
    return TextChunk(
        chunk_index=index,
        text=text,
        token_count=estimate_tokens(text),
        content_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
    )
