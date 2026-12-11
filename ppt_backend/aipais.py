"""Generate, normalize and persist workspace-owned slide artwork."""
import base64
import hashlib
import ipaddress
import io
import os
import socket
from threading import BoundedSemaphore
from urllib.parse import urlsplit

import httpx
from PIL import Image, ImageOps

from ppt_backend.models import ImagePlacement
from ppt_backend.storage import Problem, encode, timestamp

ENDPOINT = "https://aipais.de/v1/images/generations"
MODEL = os.getenv("AIPAIS_IMAGE_MODEL", "gpt-image-2")
SLOTS = BoundedSemaphore(3)
LIMIT = 24 * 1024 * 1024


def enabled():
    return bool(os.getenv("AIPAIS_API_KEY"))


def image_bytes(client, item):
    if encoded:=item.get("b64_json"):
        if len(encoded)>LIMIT*4//3+8:
            raise ValueError("image size")
        return base64.b64decode(encoded,validate=True)
    url=item.get("url","")
    parts=urlsplit(url)
    if parts.scheme!="https" or not parts.hostname or parts.username or parts.password or parts.port not in (None,443):
        raise ValueError("image url")
    if not all(ipaddress.ip_address(item[4][0]).is_global for item in socket.getaddrinfo(parts.hostname,443)):
        raise ValueError("image origin")
    with client.stream("GET",url) as response:
        response.raise_for_status()
        buf=bytearray()
        for chunk in response.iter_bytes():
            buf.extend(chunk)
            if len(buf)>LIMIT:
                raise ValueError("image size")
        return bytes(buf)


def generate(prompt, role):
    key=os.getenv("AIPAIS_API_KEY")
    if not key:
        raise Problem(503,"image_configuration","Aipais 生图密钥尚未配置。")
    framing=("Wide editorial photograph for a presentation cover. Place the key subject at upper right; the left half and bottom quarter will carry text. "
             if role=="background" else "Editorial photograph with a clear visual subject, natural materials and lighting. ")
    body={"model":MODEL,"prompt":framing+prompt+" No text, captions, logos, watermarks, charts or labels.",
          "aspect_ratio":"16:9" if role=="background" else "3:2","size_tier":"1K",
          "response_format":"b64_json","output_format":"jpeg","n":1}
    try:
        with SLOTS,httpx.Client(timeout=httpx.Timeout(300,connect=15),follow_redirects=False) as client:
            response=client.post(ENDPOINT,headers={"Authorization":"Bearer "+key,"X-Aipi-Image-Result-Mode":"b64"},json=body)
            response.raise_for_status()
            raw=image_bytes(client,response.json()["data"][0])
        with Image.open(io.BytesIO(raw),formats=["PNG","JPEG","WEBP"]) as src:
            if not 0<src.width*src.height<=25_000_000:
                raise ValueError("image dimensions")
            img=ImageOps.exif_transpose(src).convert("RGB")
            img.thumbnail((1920,1440))
            out=io.BytesIO()
            img.save(out,format="JPEG",quality=91)
            return out.getvalue(),img.size
    except httpx.HTTPStatusError as exc:
        raise Problem(502,"image_provider_error",f"Aipais 生图请求返回 HTTP {exc.response.status_code}。") from exc
    except (httpx.HTTPError,ValueError,IndexError,KeyError,TypeError,OSError,Image.DecompressionBombError) as exc:
        raise Problem(502,"image_invalid_response","Aipais 生图未返回可读取的图像。") from exc


def artwork(store, job, slide, role, prompt):
    workspace=job["workspace"]
    digest=hashlib.sha256("\0".join((workspace,job["project_id"],slide.id,role,MODEL,prompt)).encode()).hexdigest()[:32]
    alt=("AI 生成背景图" if role=="background" else "AI 生成配图")+" · "+slide.title
    placement=ImagePlacement(asset_id=digest,alt_text=alt)
    with store.connection() as db:
        if db.execute("SELECT 1 FROM assets WHERE workspace=? AND id=?",(workspace,digest)).fetchone():
            return placement
    raw,(w,h)=generate(prompt,role)
    file=store.root/"assets"/digest
    with store.connection(write=True) as db:
        store.guard(store.job(db,workspace,job["id"]),job)
        if not db.execute("SELECT 1 FROM assets WHERE workspace=? AND id=?",(workspace,digest)).fetchone():
            file.write_bytes(raw)
            db.execute("INSERT INTO assets VALUES(?,?,?,?,?,?,?,?)",(digest,workspace,alt+".jpg","image","image/jpeg",
                       len(raw),encode({"width":w,"height":h,"source":"aipais","model":MODEL,"role":role}),timestamp()))
    return placement
