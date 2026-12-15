"""Checks for the shared textbook library and conversion into editable decks."""
import json

import pytest
from fastapi import HTTPException


def test_catalogue_is_owner_scoped_paginated_and_uses_page_captions(tmp_path, monkeypatch):
    from landppt.eduslide.library import list_figures, read_figure

    monkeypatch.setenv("LANDPPT_EDUSLIDE_ROOT", str(tmp_path))
    book = "a" * 32
    root = tmp_path / "1" / book
    figures = root / "_mineru"
    figures.mkdir(parents=True)
    (root / "project.json").write_text("{}")
    (root / "private.png").write_bytes(b"not a figure")
    items = [
        {"type": "image", "page_idx": 0, "img_path": "../private.png"},
        {"type": "table", "page_idx": 5, "img_path": "missing.png"},
    ]
    for n in range(28):
        (figures / f"{n}.png").write_bytes(bytes([n]))
        items.append({"type": "image", "page_idx": n, "img_path": f"{n}.png", "image_caption": [f"图注 {n}"]})
    (figures / "source_content_list.json").write_text(json.dumps(items), encoding="utf-8")
    result = list_figures(1, book, 2, 24, "")
    assert result["total"] == 28 and len(result["items"]) == 4
    item = result["items"][0]
    assert item["page"] == 25 and item["caption"] == "图注 24"
    assert list_figures(1, book, 1, 24, "图注 24")["items"] == [item]
    assert read_figure(1, book, item["id"]).read_bytes() == bytes([24])
    for owner, key in ((2, item["id"]), (1, "../private.png")):
        with pytest.raises(HTTPException) as exc:
            read_figure(owner, book, key)
        assert exc.value.status_code == 404


def test_proofreading_only_reads_cited_pages_and_respects_ownership(tmp_path, monkeypatch):
    from landppt.courseware.editing import textbook_excerpt

    monkeypatch.setenv("LANDPPT_EDUSLIDE_ROOT", str(tmp_path))
    book = "b" * 32
    root = tmp_path / "7" / book
    root.mkdir(parents=True)
    (root / "project.json").write_text(json.dumps({"pages": ["不引用", "引用这一行"]}), encoding="utf-8")
    info = {"book_id": book, "source_kind": "textbook", "source_pages": [0, 2, 3]}
    assert textbook_excerpt(7, info) == "第 2 页\n引用这一行"
    assert textbook_excerpt(8, info) == ""
