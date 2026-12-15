"""Read editor attachments in memory, with bounded decoding and no URL downloads."""
from __future__ import annotations

import base64
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

from fastapi import HTTPException
from PIL import Image

from ....ai.local_image_resolver import extract_local_image_ref, resolve_local_image_data_url

MAX_REFERENCE_BYTES = 8 * 1024 * 1024
MAX_TEXT = 16000


def extract_document(name, data):
    extension = Path(name).suffix.lower()
    if len(data) > MAX_REFERENCE_BYTES:
        raise HTTPException(413, "参考资料不能超过 8 MB")
    if extension not in (".md", ".txt", ".docx", ".pptx", ".pdf"):
        raise HTTPException(422, "请选择 TXT、Markdown、PDF、DOCX 或 PPTX 文件")
    try:
        if extension in (".txt", ".md"):
            try:
                text = data.decode("utf-8-sig")
            except UnicodeDecodeError:
                text = data.decode("gb18030")
        elif extension == ".pdf":
            from PyPDF2 import PdfReader

            reader = PdfReader(BytesIO(data), strict=False)
            chunks = []
            for page in reader.pages[:100]:
                chunks.append(page.extract_text() or "")
                if sum(map(len, chunks)) > MAX_TEXT:
                    break
            text = "\n".join(chunks)
        else:
            from defusedxml import ElementTree
            import re

            with ZipFile(BytesIO(data)) as archive:
                parts = archive.infolist()
                if len(parts) > 2000 or sum(item.file_size for item in parts) > 48 * 1024 * 1024:
                    raise ValueError("Office document too large")
                if extension == ".docx":
                    paths = ["word/document.xml"]
                else:
                    paths = sorted((p.filename for p in parts if re.fullmatch(r"ppt/slides/slide\d+\.xml", p.filename)),
                                   key=lambda value: int(re.search(r"\d+", value).group()))
                chunks = []
                for path in paths[:150]:
                    root = ElementTree.fromstring(archive.read(path))
                    chunks.extend(node.text for node in root.iter() if node.tag.endswith("}t") and node.text)
                    if sum(map(len, chunks)) > MAX_TEXT:
                        break
                text = "\n".join(chunks)
    except Exception as exc:
        raise HTTPException(422, "无法读取这份资料，请检查格式、编码或加密状态") from exc
    text = text.replace("\0", "").strip()
    if not text:
        raise HTTPException(422, "未提取到正文，扫描件请改用图片上传")
    return {"name": Path(name).name[:180], "text": text[:MAX_TEXT], "truncated": len(text) > MAX_TEXT}


def validate_image(value):
    try:
        prefix, encoded = value.split(",", 1)
        if prefix.lower() not in {"data:image/" + mime + ";base64" for mime in ("jpg", "jpeg", "png", "webp", "gif")}:
            raise ValueError("format")
        if len(encoded) > 16 * 1024 * 1024:
            raise HTTPException(413, "单张参考图过大，请先压缩")
        with Image.open(BytesIO(base64.b64decode(encoded, validate=True))) as img:
            if img.format not in {"JPEG", "PNG", "WEBP", "GIF"} or img.width * img.height > 32000000:
                raise ValueError("dimensions")
            img.verify()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(422, "图片已损坏或格式不支持，请重新上传") from exc
    return value


async def prepare_attachments(request, *, owner_id: int):
    if len(request.images or []) > 10:
        raise HTTPException(422, "一次最多附带 10 张参考图")
    resolved = []
    for image in request.images or []:
        value = str(image.get("dataUrl") or image.get("url") or "")
        if extract_local_image_ref(value):
            value = await resolve_local_image_data_url(value, owner_id=owner_id)
        if not value or not value.startswith("data:image/"):
            raise HTTPException(422, "无法读取参考图片，请从本地图床重新选择或上传原图")
        resolved.append({"name": str(image.get("name") or "参考图")[:180],
                         "url": validate_image(value), "size": len(value)})
    request.images = resolved
    for attr in ("slideScreenshot", "elementScreenshot"):
        value = getattr(request, attr)
        if value:
            setattr(request, attr, validate_image(value))
    if resolved or request.slideScreenshot or request.elementScreenshot:
        request.visionEnabled = True
    if request.sessionId and not request.slideScreenshot:
        raise HTTPException(422, "需要当前页截图，请重新打开该页后再试")
    if request.references:
        request.projectInfo = {**(request.projectInfo or {}),
                               "reference_documents": [ref.model_dump() for ref in request.references]}
