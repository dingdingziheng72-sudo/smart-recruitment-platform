from __future__ import annotations

import re


def chunk_text(
    text: str,
    *,
    source: str,
    max_chars: int = 480,
    overlap: int = 60,
) -> list[dict]:
    """按章节/段落切分，保留 source 与 section 标题。"""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    chunks: list[dict] = []
    current_section = "正文"
    buffer: list[str] = []

    def flush_buf():
        nonlocal buffer
        if not buffer:
            return
        body = "\n".join(buffer).strip()
        if not body:
            buffer = []
            return
        start = 0
        while start < len(body):
            piece = body[start : start + max_chars]
            if piece.strip():
                chunks.append(
                    {
                        "source": source,
                        "section": current_section,
                        "text": piece.strip(),
                    }
                )
            if start + max_chars >= len(body):
                break
            start += max_chars - overlap
        buffer = []

    chapter_re = re.compile(r"^第[一二三四五六七八九十百]+章")

    for line in lines:
        if chapter_re.match(line) or (line.startswith("第") and "章" in line[:6]):
            flush_buf()
            current_section = line
            buffer = [line]
        else:
            buffer.append(line)
            joined = "\n".join(buffer)
            if len(joined) >= max_chars:
                flush_buf()
    flush_buf()
    return chunks
