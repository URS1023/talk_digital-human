"""Owner-scoped textbook figure catalogue shared by the editor and course builder."""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException


@lru_cache(maxsize=20)
def _catalogue(content: Path, modified_ns: int, size: int) -> dict[str, tuple[int, str, str]]:
    # The timestamp and size make reparsing invalidate metadata without caching image bytes.
    records = {}
    for entry in json.loads(content.read_text(encoding="utf-8")):
        if entry.get("type") not in {"image", "table"} or not entry.get("img_path"):
            continue
        page = entry.get("page_idx")
        if not isinstance(page, int) or page < 0:
            continue
        raw = entry.get("image_caption") or entry.get("table_caption") or []
        caption = " ".join(map(str, raw)) if isinstance(raw, list) else str(raw)
        name = str(entry["img_path"])
        key = hashlib.sha256(f"{page}:{name}".encode()).hexdigest()[:24]
        records[key] = (page + 1, caption.strip(), name)
    return records


def _source(user_id: int, book_id: str) -> tuple[Path, dict]:
    from .router import _project_path

    book = _project_path(user_id, book_id)
    root = book / "_mineru"
    content = next(root.rglob("source_content_list.json"), None)
    if not content or not content.resolve().is_relative_to(book.resolve()):
        return root, {}
    try:
        stat = content.stat()
        return content.resolve().parent, _catalogue(content, stat.st_mtime_ns, stat.st_size)
    except (ValueError, OSError, TypeError, AttributeError) as exc:
        raise HTTPException(409, "教材插图索引暂时不可用，请在解析完成后重试。") from exc


def _image(root: Path, name: str) -> Path | None:
    path = (root / name).resolve()
    if (path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"}
            and path.is_relative_to(root) and path.is_file()):
        return path
    return None


def read_figure(user_id: int, book_id: str, figure_id: str) -> Path:
    root, catalog = _source(user_id, book_id)
    entry = catalog.get(figure_id)
    path = _image(root, entry[2]) if entry else None
    if not path:
        raise HTTPException(404, "找不到教材插图")
    return path


def list_figures(user_id: int, book_id: str, page: int, page_size: int, q: str) -> dict:
    root, catalog = _source(user_id, book_id)
    term = q.casefold().strip()
    rows = []
    for key, (number, caption, name) in catalog.items():
        if term and term not in f"{number} {caption}".casefold():
            continue
        if not _image(root, name):
            continue
        rows.append({
            "id": key, "page": number, "caption": caption,
            "url": f"/api/eduslide/projects/{book_id}/figures/{key}",
        })
    start = (page - 1) * page_size
    return {"items": rows[start:start + page_size], "total": len(rows), "page": page, "page_size": page_size}
