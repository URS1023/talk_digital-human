"""Organize the static resources and PPT pages captured in kejian365.com.har."""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import json
import re
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from replay_har import ARCHIVE, CAPTURE, PPT_STATUS, PRIMARY_HOST, _local_path


def _content(entry: dict) -> bytes:
    content = entry["response"]["content"]
    body = content["text"].encode("utf-8")
    return base64.b64decode(body) if content.get("encoding") == "base64" else body


def _windows_name(segment: str) -> str:
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", unquote(segment)).rstrip(" .") or "_"
    if re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³]", name.split(".")[0], re.I):
        return f"_{name}"
    return name


def _asset_path(host: str, path: str) -> Path:
    names = [_windows_name(part) for part in path.split("/") if part]
    if path.endswith("/") or not names:
        names.append("index.html")
    return Path("assets", _windows_name(host), *names)


def _export_assets(
    entries: list[dict], destination: Path = CAPTURE,
) -> tuple[list[dict], dict[tuple[str, str], tuple[int, dict]]]:
    assets = []
    files = {}
    responses = {}
    for number, entry in enumerate(entries, 1):
        request = entry["request"]
        response = entry["response"]
        location = urlsplit(request["url"])
        path = location.path or "/"
        if request["method"] != "GET" or response["status"] != 200 or "text" not in response["content"]:
            continue
        if location.netloc == PRIMARY_HOST and path.startswith("/api/"):
            continue

        responses[location.netloc, unquote(path)] = (number, entry)
        data = _content(entry)
        digest = hashlib.sha256(data).hexdigest()
        target = _asset_path(location.netloc, path)
        key = target.as_posix().casefold()
        if key in files and files[key] != digest:
            target = target.with_name(f"{target.stem}--har-{number}{target.suffix}")
            key = target.as_posix().casefold()
        if key in files:
            continue

        output = destination / target
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(data)
        files[key] = digest
        assets.append({
            "har_entry": number,
            "host": location.netloc,
            "path": unquote(path),
            "file": target.as_posix(),
            "media_type": response["content"].get("mimeType", ""),
            "bytes": len(data),
            "sha256": digest,
        })
    return assets, responses


def _find_ppt_evidence(entries: list[dict]) -> tuple[list[dict], str, dict[int, dict]]:
    api = []
    outline = ""
    status_by_task = {}
    for number, entry in enumerate(entries, 1):
        response = entry["response"]
        url = urlsplit(entry["request"]["url"])
        path = url.path
        if url.netloc != PRIMARY_HOST or not path.startswith(("/api/aippt/", "/api/train/ppt/")):
            continue
        record = {
            "har_entry": number,
            "method": entry["request"]["method"],
            "path": re.sub(r"(?<=/)[a-f0-9]{20,}(?=/|$)", "{ppt_id}", path),
            "status": response["status"],
            "media_type": response["content"].get("mimeType", ""),
        }
        api.append(record)
        if "text" not in response["content"]:
            continue
        if path.endswith("/generate/outline/stream"):
            stream = _content(entry).decode("utf-8")
            packet = re.search(r"^event: outline_complete\r?\ndata: ([^\r\n]+)", stream, re.M)
            if packet:
                outline = json.loads(packet[1]).get("markdown_outline", "")
        if PPT_STATUS.fullmatch(path):
            data = json.loads(_content(entry)).get("data")
            if isinstance(data, dict):
                record["task_status"] = data.get("status")
                record["progress"] = data.get("progress")
                status_by_task[path] = (number, data)
    return api, outline, dict(status_by_task.values())


def _export_slides(
    statuses: dict[int, dict], responses: dict[tuple[str, str], tuple[int, dict]], destination: Path,
) -> list[dict]:
    slides = []
    for sample, status in statuses.items():
        for item in status.get("variables", {}).get("页面列表", []):
            if not item or "url" not in item:
                continue
            url = urlsplit(item["url"])
            match = responses.get((url.netloc, unquote(url.path)))
            if not match:
                continue
            entry_number, entry = match
            pages = json.loads(_content(entry))
            for page in pages.values():
                number = int(page["page_number"])
                filename = f"pages/{sample}/{number:02d}.html"
                output = destination / filename
                output.parent.mkdir(parents=True, exist_ok=True)
                output.write_text(page["html_content"], encoding="utf-8")
                image = urlsplit(page.get("image", ""))
                thumbnail = responses.get((image.netloc, unquote(image.path)))
                slides.append({
                    "status_entry": sample,
                    "har_entry": entry_number,
                    "number": number,
                    "total": page["total_pages"],
                    "title": page["title"],
                    "file": filename,
                    "thumbnail": _local_path(image.netloc, unquote(image.path)) if thumbnail else None,
                    "thumbnail_entry": thumbnail[0] if thumbnail else None,
                })
    return sorted(slides, key=lambda slide: (slide["status_entry"], slide["number"]))


def _build_index(slides: list[dict], assets: list[dict], has_outline: bool, destination: Path) -> None:
    previews = []
    for sample in dict.fromkeys(slide["status_entry"] for slide in slides):
        pages = {p["number"]: p for p in slides if p["status_entry"] == sample}
        total = max(int(p["total"]) for p in pages.values())
        previews.append(f"<h2>生成页面（HAR #{sample}）</h2><ol>")
        for number in range(1, total + 1):
            if number in pages:
                page = pages[number]
                title = html.escape(page["title"])
                thumbnail = ""
                if page["thumbnail"]:
                    url = quote(page["thumbnail"], safe="/")
                    thumbnail = f' · <a href="{url}">录制缩略图</a>'
                previews.append(f'<li><a href="{page["file"]}">{title}</a>{thumbnail}（HAR #{page["har_entry"]}）</li>')
            else:
                previews.append("<li>录制缺页</li>")
        previews.append("</ol>")

    templates = []
    for asset in assets:
        path = asset["path"]
        if path.startswith("/tdh/ppt_template/") and path.endswith(".html"):
            url = quote(_local_path(asset["host"], path), safe="/")
            templates.append(f'<li><a href="{url}">{html.escape(Path(path).stem)}</a></li>')

    outline = '<li><a href="outline.txt">录制的大纲</a></li>' if has_outline else ""
    if not outline and (destination / "outline.json").is_file():
        outline = '<li><a href="outline.json">录制的大纲</a></li>'
    deck = ('<li><a href="meeting-workflow.pptx">下载实跑导出的 PPTX</a></li>'
            if (destination / "meeting-workflow.pptx").is_file() else "")
    if (destination / "meeting-workflow.pdf").is_file():
        deck += '<li><a href="meeting-workflow.pdf">查看实跑导出的 PDF</a></li>'
    workflow = ('<li><a href="progress.json">查看实跑步骤和验证结果</a></li>'
                if (destination / "progress.json").is_file() else "")
    (destination / "index.html").write_text(
        "<!doctype html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
        "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
        "<title>PPT制作 · 本地素材</title><style>"
        "body{font:16px/1.7 system-ui,sans-serif;max-width:52rem;margin:2rem auto;padding:0 1.5rem}"
        "li{padding:.15rem 0}</style></head><body>"
        "<h1>PPT制作 · 本地素材</h1>"
        "<ul><li><a href=\"/tdh-portal/\">录制的门户</a></li>"
        "<li><a href=\"evidence.json\">代码、素材和接口记录索引</a></li>"
        f"{outline}{deck}{workflow}</ul>{''.join(previews)}<h2>模板页</h2><ul>{''.join(templates)}</ul>"
        "</body></html>",
        encoding="utf-8",
    )


def main() -> None:
    """Write the captured files, slide previews and original HAR record numbers."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--har", type=Path, default=ARCHIVE)
    parser.add_argument("--output", type=Path, default=CAPTURE)
    options = parser.parse_args()
    destination = options.output.resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with options.har.open(encoding="utf-8-sig") as archive:
        entries = json.load(archive)["log"]["entries"]
    assets, responses = _export_assets(entries, destination)
    api, outline, statuses = _find_ppt_evidence(entries)
    slides = _export_slides(statuses, responses, destination)
    if outline:
        (destination / "outline.txt").write_text(outline, encoding="utf-8")
    missing = [{"har_entry": n, "host": urlsplit(e["request"]["url"]).netloc,
                "path": unquote(urlsplit(e["request"]["url"]).path),
                "media_type": e["response"]["content"].get("mimeType", "")}
               for n, e in enumerate(entries, 1) if "text" not in e["response"]["content"]]
    evidence = {"assets": assets, "api": api, "slides": slides, "missing_bodies": missing}
    (destination / "evidence.json").write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    _build_index(slides, assets, bool(outline), destination)
    print(f"Exported {len(assets)} assets, {len(slides)} slides and {len(api)} API records to {destination}")


if __name__ == "__main__":
    main()
