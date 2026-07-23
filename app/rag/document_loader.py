from __future__ import annotations

from pathlib import Path

from docx import Document


def load_docx_text(path: Path) -> str:
    doc = Document(str(path))
    parts: list[str] = []
    for p in doc.paragraphs:
        t = (p.text or "").strip()
        if t:
            parts.append(t)
    return "\n".join(parts)


def load_knowledge_docx_files(knowledge_dir: Path) -> list[tuple[str, str]]:
    """返回 [(文件名, 全文), ...]"""
    if not knowledge_dir.is_dir():
        return []
    items: list[tuple[str, str]] = []
    for fp in sorted(knowledge_dir.glob("*.docx")):
        try:
            text = load_docx_text(fp)
            if text.strip():
                items.append((fp.name, text))
        except Exception:
            continue
    return items
