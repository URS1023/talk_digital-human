"""HTTP client for remote/local MinerU Gradio WebUI (e.g. http://192.168.1.229:7860/).

Calls MinerU's Gradio 6.x API:
1. POST /gradio_api/upload -> uploads PDF
2. POST /gradio_api/call/convert_handler -> submits conversion task
3. GET  /gradio_api/call/convert_handler/{event_id} -> streams SSE until `complete`

Converts MinerU's per-page structured layout JSON into the exact
`source_content_list.json` + `source_middle.json` + cropped high-DPI figure PNGs
expected by `course_builder.web_mineru` and `course_builder.figures`.
"""

from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import fitz
import requests

logger = logging.getLogger(__name__)

DEFAULT_MINERU_WEB_URL = "http://192.168.1.229:7860"


def get_mineru_web_url() -> str:
    """Resolve configured MinerU Gradio URL, defaulting to http://192.168.1.229:7860."""
    raw = os.getenv("EDUSLIDE_MINERU_URL")
    if raw is None:
        raw = os.getenv("MINERU_WEB_URL")
    if raw is None:
        return DEFAULT_MINERU_WEB_URL
    cleaned = raw.strip().rstrip("/")
    if cleaned.lower() in {"", "none", "off", "false", "disabled"}:
        return ""
    return cleaned


def get_mineru_tier_position() -> int:
    raw = os.getenv("EDUSLIDE_MINERU_TIER", "2").strip()
    try:
        return max(0, min(2, int(raw)))
    except ValueError:
        return 2


def check_mineru_health(base_url: Optional[str] = None, timeout: float = 4.0) -> Dict[str, Any]:
    url = (base_url if base_url is not None else get_mineru_web_url()).rstrip("/")
    if not url:
        return {"configured": False, "reachable": False, "url": "", "error": "未配置 MinerU 地址"}
    try:
        resp = requests.get(f"{url}/gradio_api/info", timeout=timeout)
        if resp.status_code != 200:
            return {
                "configured": True,
                "reachable": False,
                "url": url,
                "error": f"HTTP {resp.status_code}",
            }
        info = resp.json()
        has_handler = "/convert_handler" in (info.get("named_endpoints") or {})
        return {
            "configured": True,
            "reachable": has_handler,
            "url": url,
            "endpoint": "/convert_handler" if has_handler else "",
            "error": "" if has_handler else "未找到 /convert_handler 接口",
        }
    except Exception as exc:
        return {
            "configured": True,
            "reachable": False,
            "url": url,
            "error": str(exc)[:200],
        }


def _append_log(log_path: Optional[Path], line: str) -> None:
    if not log_path:
        return
    try:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%H:%M:%S")
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(f"[{stamp}] {line}\n")
    except OSError:
        pass


def _extract_layout_json_from_gradio_result(slots: Any) -> Dict[str, Any]:
    """Find and parse MinerU's structured `{"pages": [...]}` JSON in Gradio output slots."""
    if not isinstance(slots, list):
        raise ValueError("MinerU Gradio 返回结构异常（非数组）。")

    # Prefer slot 15 where MinerU 4.x emits the structured JSON, then scan all string slots.
    candidates: List[str] = []
    if len(slots) > 15 and isinstance(slots[15], str):
        candidates.append(slots[15])
    for val in reversed(slots):
        if isinstance(val, str) and '"pages"' in val and val not in candidates:
            candidates.append(val)

    for raw in candidates:
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict) and isinstance(parsed.get("pages"), list):
            return parsed

    raise ValueError("MinerU Gradio 未返回带页码的结构化 JSON，请检查服务端版本或日志。")


def _extract_caption_texts(entries: Any) -> List[str]:
    out: List[str] = []
    if not isinstance(entries, list):
        return out
    for item in entries:
        if isinstance(item, dict):
            txt = str(item.get("content") or item.get("text") or "").strip()
            if txt:
                out.append(txt)
        elif isinstance(item, str) and item.strip():
            out.append(item.strip())
    return out


def _crop_pdf_region(
    pdf_doc: fitz.Document,
    page_idx: int,
    bbox: Any,
    dest_path: Path,
) -> bool:
    """Crop a normalized [x1, y1, x2, y2] bbox from `source.pdf` as high-DPI PNG."""
    if not isinstance(bbox, list) or len(bbox) != 4:
        return False
    if not (0 <= page_idx < len(pdf_doc)):
        return False
    try:
        x1, y1, x2, y2 = (float(v) for v in bbox)
    except (TypeError, ValueError):
        return False
    if x2 <= x1 or y2 <= y1:
        return False
    page = pdf_doc[page_idx]
    rect = page.rect
    # Support both normalized [0..1] and raw PDF coordinates safely
    if x2 <= 1.05 and y2 <= 1.05:
        clip = fitz.Rect(
            max(0.0, x1) * rect.width,
            max(0.0, y1) * rect.height,
            min(1.0, x2) * rect.width,
            min(1.0, y2) * rect.height,
        )
    else:
        clip = fitz.Rect(x1, y1, x2, y2) & rect
    if clip.width < 20 or clip.height < 20:
        return False
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), clip=clip, alpha=False)
    if pix.width < 40 or pix.height < 40:
        return False
    pix.save(str(dest_path))
    return True


def convert_gradio_layout_to_mineru_files(
    layout_data: Dict[str, Any],
    source_pdf: Path,
    mineru_dir: Path,
    expected_pages: int,
) -> Tuple[Path, Path, str]:
    """Convert MinerU Gradio JSON into `_mineru/source_content_list.json` & `_mineru/source_middle.json`."""
    mineru_dir.mkdir(parents=True, exist_ok=True)
    images_dir = mineru_dir / "images"
    images_dir.mkdir(parents=True, exist_ok=True)

    content_items: List[Dict[str, Any]] = []
    seen_pages = set()

    with fitz.open(source_pdf) as pdf_doc:
        for page_entry in layout_data.get("pages") or []:
            if not isinstance(page_entry, dict):
                continue
            page_idx = page_entry.get("page_idx")
            if not isinstance(page_idx, int) or page_idx < 0:
                continue
            seen_pages.add(page_idx)

            for block_idx, block in enumerate(page_entry.get("blocks") or []):
                if not isinstance(block, dict):
                    continue
                raw_type = str(block.get("type") or "text").strip().lower()
                content = str(block.get("content") or "").strip()
                bbox = block.get("bbox")
                captions = _extract_caption_texts(block.get("captions"))
                footnotes = _extract_caption_texts(block.get("footnotes"))

                if raw_type in {"paragraph_title", "title", "heading", "section_title"}:
                    if content:
                        content_items.append(
                            {
                                "type": "title",
                                "text": content,
                                "text_level": int(block.get("level") or 1),
                                "page_idx": page_idx,
                            }
                        )
                elif raw_type in {"image", "figure", "chart"}:
                    rel_img = ""
                    img_file = images_dir / f"page_{page_idx}_img_{block_idx}.png"
                    if _crop_pdf_region(pdf_doc, page_idx, bbox, img_file):
                        rel_img = f"images/{img_file.name}"
                    item: Dict[str, Any] = {
                        "type": "image",
                        "image_caption": captions,
                        "image_footnote": footnotes,
                        "page_idx": page_idx,
                    }
                    if rel_img:
                        item["img_path"] = rel_img
                    if content:
                        item["text"] = content
                    content_items.append(item)
                elif raw_type == "table":
                    rel_img = ""
                    img_file = images_dir / f"page_{page_idx}_table_{block_idx}.png"
                    if _crop_pdf_region(pdf_doc, page_idx, bbox, img_file):
                        rel_img = f"images/{img_file.name}"
                    item = {
                        "type": "table",
                        "table_caption": captions,
                        "table_body": content,
                        "table_footnote": footnotes,
                        "page_idx": page_idx,
                    }
                    if rel_img:
                        item["img_path"] = rel_img
                    content_items.append(item)
                elif raw_type in {"list", "index"}:
                    lines = [ln.strip() for ln in content.splitlines() if ln.strip()]
                    content_items.append(
                        {
                            "type": "list",
                            "text": content,
                            "list_items": lines,
                            "page_idx": page_idx,
                        }
                    )
                elif raw_type in {"header", "footer", "page_number", "page_footnote"}:
                    if content:
                        content_items.append(
                            {
                                "type": raw_type,
                                "text": content,
                                "page_idx": page_idx,
                            }
                        )
                else:
                    if content:
                        content_items.append(
                            {
                                "type": "equation" if "equation" in raw_type or "formula" in raw_type else "text",
                                "text": content,
                                "page_idx": page_idx,
                            }
                        )

    total_pages = max(expected_pages, (max(seen_pages) + 1) if seen_pages else expected_pages)
    producer = (layout_data.get("metadata") or {}).get("producer") or {}
    version_name = str(producer.get("version") or "mineru-http")

    content_path = mineru_dir / "source_content_list.json"
    middle_path = mineru_dir / "source_middle.json"
    content_path.write_text(json.dumps(content_items, ensure_ascii=False, indent=2), encoding="utf-8")
    middle_payload = {
        "_version_name": f"mineru-gradio-{version_name}",
        "pdf_info": [{"page_idx": idx} for idx in range(total_pages)],
    }
    middle_path.write_text(json.dumps(middle_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return content_path, middle_path, middle_payload["_version_name"]


def parse_pdf_via_mineru_http(
    source: Path,
    output: Path,
    expected_pages: int,
    *,
    base_url: Optional[str] = None,
    tier_position: Optional[int] = None,
    force_ocr: bool = False,
    log_path: Optional[Path] = None,
) -> Tuple[Path, Path, str]:
    """Upload PDF to remote MinerU Gradio service and produce standard MinerU JSON outputs."""
    url = (base_url if base_url is not None else get_mineru_web_url()).rstrip("/")
    if not url:
        raise ValueError("未配置 MinerU HTTP 服务地址（EDUSLIDE_MINERU_URL）。")

    tier = get_mineru_tier_position() if tier_position is None else tier_position
    if log_path:
        log_path.write_text("", encoding="utf-8")

    _append_log(log_path, f"连接远程 MinerU 服务：{url}（共 {expected_pages} 页，解析等级={tier}）")

    # Step 1: Upload PDF file
    try:
        with source.open("rb") as fh:
            up_resp = requests.post(
                f"{url}/gradio_api/upload",
                files={"files": (source.name, fh, "application/pdf")},
                timeout=(20, 180),
            )
        if up_resp.status_code != 200:
            raise ValueError(f"上传 PDF 到 MinerU 失败（HTTP {up_resp.status_code}）：{up_resp.text[:240]}")
        uploaded_paths = up_resp.json()
        if not isinstance(uploaded_paths, list) or not uploaded_paths:
            raise ValueError("MinerU 上传接口未返回文件路径。")
        server_path = str(uploaded_paths[0])
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"无法连接 MinerU 服务 {url}：{exc}") from exc

    _append_log(log_path, f"PDF 已上传至 MinerU，正在提交解析任务（/convert_handler）…")

    # Step 2: Invoke /convert_handler
    file_data = {
        "path": server_path,
        "orig_name": source.name,
        "mime_type": "application/pdf",
        "meta": {"_type": "gradio.FileData"},
    }
    try:
        call_resp = requests.post(
            f"{url}/gradio_api/call/convert_handler",
            json={"data": [file_data, tier, "", bool(force_ocr)]},
            timeout=(20, 60),
        )
        if call_resp.status_code != 200:
            raise ValueError(f"提交 MinerU 解析任务失败（HTTP {call_resp.status_code}）：{call_resp.text[:240]}")
        event_id = call_resp.json().get("event_id")
        if not event_id:
            raise ValueError("MinerU 未返回 event_id。")
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"提交 MinerU 任务失败：{exc}") from exc

    _append_log(log_path, f"解析任务已启动（event_id={event_id[:12]}），正在等待版面识别、OCR 与公式解析…")

    # Step 3: Stream SSE result
    complete_slots = None
    last_heartbeat_log = time.monotonic()
    try:
        with requests.get(
            f"{url}/gradio_api/call/convert_handler/{event_id}",
            stream=True,
            timeout=(30, 1800),
        ) as sse:
            if sse.status_code != 200:
                raise ValueError(f"获取 MinerU 解析结果失败（HTTP {sse.status_code}）")
            event_name = ""
            for raw_line in sse.iter_lines(decode_unicode=True):
                if raw_line is None:
                    continue
                line = raw_line.strip()
                if not line:
                    continue
                if line.startswith("event:"):
                    event_name = line[6:].strip()
                elif line.startswith("data:"):
                    payload_str = line[5:].strip()
                    if event_name == "complete":
                        complete_slots = json.loads(payload_str)
                        break
                    if event_name == "error":
                        raise ValueError(f"MinerU 服务端解析报错：{payload_str[:300]}")
                    if time.monotonic() - last_heartbeat_log >= 10:
                        _append_log(log_path, f"MinerU 正在解析中（事件：{event_name or 'progress'}）…")
                        last_heartbeat_log = time.monotonic()
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(f"接收 MinerU 解析流中断：{exc}") from exc

    if complete_slots is None:
        raise ValueError("MinerU 解析流提前结束，未收到完整结果。")

    _append_log(log_path, "MinerU 解析完成，正在提取逐页文本与教材原图…")
    layout_data = _extract_layout_json_from_gradio_result(complete_slots)
    mineru_dir = output / "_mineru"
    content_path, middle_path, version_name = convert_gradio_layout_to_mineru_files(
        layout_data,
        source,
        mineru_dir,
        expected_pages,
    )
    img_count = len(list((mineru_dir / "images").glob("*.png")))
    _append_log(log_path, f"完成导入：{expected_pages} 页结构化内容，提取 {img_count} 张教材原图（{version_name}）。")
    return content_path, middle_path, version_name
