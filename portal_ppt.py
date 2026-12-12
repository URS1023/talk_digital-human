"""Translate the saved portal's PPT protocol into authenticated local authoring requests."""

from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from email.parser import BytesParser
from email.policy import default
from functools import lru_cache
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from threading import RLock
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
from ppt_backend.content import BUILTIN_TEMPLATES, is_simple_template
from ppt_backend.deck_skills import AUTHOR_SKILLS, SKILL_STYLES
from ppt_backend.image_styles import STYLES, resolve_style, style_catalog, style_direction, style_font
from ppt_backend.native_masters import NATIVE_PAGES
from ppt_backend import gorden
from ppt_backend.models import ProjectInput, Slide, Template
from ppt_backend.render import editable_html, render
from ppt_backend.storage import Problem

ID = r"[0-9a-f]{32}"
THEME_ID = r"[a-z0-9][a-z0-9-]{0,39}"
LOCAL = "/local-ppt/"
TRAIN = "/api/train/ppt/"
AI = "/api/aippt/v1/"
LAYOUT = {"cover": "封面", "agenda": "目录", "section": "章节", "content": "内容", "summary": "结束"}
REVERSE = {v: k for k, v in LAYOUT.items()}
DEFAULT_THEME = "auto"
LAYOUT_CODES = {"01": "cover", "02": "agenda", "03": "section", "04": "content", "05": "summary"}
PAGE_PRESETS = {"精简": 10, "标准": 20, "长篇": 30}


def requested_pages(setting):
    value = str(setting or "").strip()
    if value in PAGE_PRESETS:
        return PAGE_PRESETS[value]
    number = re.search(r"[0-9]+", value)
    if number:
        count = int(number[0])
        if not 1 <= count <= 50:
            raise ValueError("页数须在 1 到 50 页之间")
        return count
    return None


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def sse(name, value):
    return f"event: {name}\ndata: {dumps(value)}\n\n".encode()


def ok(value=None, **extra):
    return {"rspCode": "0000", "rspDesc": "成功", "success": True, "data": value, **extra}


@lru_cache(maxsize=96)
def draft_cover_png(title, outline_length, ratio):
    caption = f"大纲草稿 · {outline_length} 页" if outline_length else "项目草稿"
    slide = Slide(title=" ".join(title.split()), layout="cover", subtitle=caption)
    return render([slide], BUILTIN_TEMPLATES[DEFAULT_THEME], ratio, {}, slide.title, "preview")


class SlideText(HTMLParser):
    """Recover edited PowerPoint text from the editable slide elements we emit."""

    def __init__(self):
        super().__init__()
        self.fields = {}
        self.field = None
        self.tag = ""

    def handle_starttag(self, tag, attrs):
        field = dict(attrs).get("data-slide-text")
        if field:
            self.field, self.tag = field, tag
            self.fields[field] = ""

    def handle_data(self, data):
        if self.field:
            self.fields[self.field] += data

    def handle_endtag(self, tag):
        if tag == self.tag:
            self.field = None


class PortalPPT:
    def __init__(self, origin, root, routes):
        self.origin = origin
        self.root = Path(os.getenv("PPT_DATA_DIR", root / ".ppt-backend-data"))
        self.root.mkdir(exist_ok=True, parents=True)
        self.database = self.root / "portal.sqlite3"
        self.lock = RLock()
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS records (id TEXT PRIMARY KEY, kind TEXT, data TEXT)")
        self.themes = {}
        port = int(os.getenv("PPT_LOCAL_API_PORT", "8010"))
        self.api_origin = f"http://127.0.0.1:{port}"
        self.http = httpx.Client(base_url=f"{self.api_origin}/api/v1/", timeout=75, trust_env=False)

    def api(self, route, data=None, method=None, *, files=None, binary=False):
        response = self.http.request(method or ("POST" if data is not None or files else "GET"), route,
                                     json=data, files=files, headers=self.api_auth())
        response.raise_for_status()
        return response if binary else response.json()

    def api_auth(self):
        token = (self.root / "local-token.txt").read_text(encoding="ascii").strip()
        return {"Authorization": f"Bearer {token}"}

    def put(self, key, kind, data):
        with closing(sqlite3.connect(self.database)) as db, db:
            db.execute("INSERT OR REPLACE INTO records VALUES (?,?,?)", (key, kind, dumps(data)))

    def get(self, key, kind):
        with closing(sqlite3.connect(self.database)) as db:
            row = db.execute("SELECT data FROM records WHERE id=? AND kind=?", (key, kind)).fetchone()
        if not row:
            if kind == "project" and isinstance(key, str) and re.fullmatch(ID, key):
                project = self.api(f"projects/{key}")
                if project.get("generation_mode") == "image":
                    jobs = self.api(f"jobs?project_id={key}&limit=20")["items"]
                    meta = {"creationType": "1", "themeId": DEFAULT_THEME,
                            "content": {"themeForMarkdownConfig": {"theme": project["topic"] or project["title"],
                                "themeInfo": project["requirements"], "netSwitch": project["web_research"],
                                "settingPages": f"{project['page_count']}页", "visualStyle": project["visual_style"]}}}
                    for kind_name, field in (("outline", "outline_job"), ("generate", "job")):
                        if job := next((item for item in jobs if item["kind"] == kind_name), None):
                            meta[field] = job["id"]
                    if project["outline"]:
                        meta["content"]["outline"] = {"title": project["title"], "pages": [
                            self.outline_page(page, i) for i, page in enumerate(project["outline"], 1)
                        ]}
                    self.put(key, "project", meta)
                    return meta
            raise ValueError("找不到本地记录")
        return json.loads(row[0])

    def asset_id(self, url):
        match = re.fullmatch(LOCAL + f"asset/({ID})(?:/[^/]*)?", urlsplit(url or "").path)
        if not match:
            raise ValueError("请重新上传本地资料")
        return match[1]

    def save(self, data):
        key = data.get("pptId")
        cc = json.loads(data.get("creationContent") or "{}")
        conf = cc.get("themeForMarkdownConfig", {})
        title = (data.get("creationName") or conf.get("theme") or cc.get("uploadedFileName") or "演示文稿")
        changes = {}
        if conf:
            if not isinstance(conf.get("illustration", ""), str):
                raise ValueError("请选择有效的配图数量。")
            if count := requested_pages(conf.get("settingPages")):
                changes["page_count"] = count
            elif conf.get("settingPages") in {"智能决策", "Auto"}:
                changes["page_count"] = 6
            changes.update(language="en" if conf.get("settingLanguage") in ("英文", "English", "英语") else "zh-CN",
                           depth={"简洁": "concise", "详细": "detailed"}.get(conf.get("contentDepth"), "standard"),
                           illustration={"无图": "none", "少图": "few", "多图": "many"}.get(
                               conf.get("illustration"), "few"),
                           audience=conf.get("settingAudience", ""),
                           requirements=re.sub("<[^>]+>", "", conf.get("themeInfo", ""))[:1800])
            mode = data.get("creationType") or cc.get("creationType")
            if "netSwitch" in conf or mode:
                changes["web_research"] = conf.get("netSwitch", str(mode) == "1") is True
        if cc:
            mode = str(data.get("creationType") or cc.get("creationType") or "")
            if mode == "3" and isinstance(cc.get("resolveContent"), str):
                changes["source_text"] = cc["resolveContent"][:20000]
            urls = [row.get("accessUrl") or row.get("fileUrl") for row in cc.get("listData", [])]
            if not urls and cc.get("parseJobId"):
                changes["source_ids"] = self.get(cc["parseJobId"], "docs")
            elif urls:
                changes["source_ids"] = [self.asset_id(url) for url in urls if url]
        if not key:
            changes["author_skill"] = "auto"
            changes["full_page_image"] = conf.get("visualStyle", "auto") == "auto"
            if "fullPageImage" in conf:
                if not isinstance(conf["fullPageImage"], bool):
                    raise ValueError("请选择生成方式。")
                changes["full_page_image"] = conf["fullPageImage"]
            image_mode = data.get("generationMode") == "image"
            if image_mode:
                style = conf.get("visualStyle", "auto")
                if not isinstance(style, str) or style not in STYLES:
                    raise ValueError("请选择有效的视觉风格。")
                changes.update(generation_mode="image", visual_style=style)
            project = self.api("projects", dict(changes, title=title[:140], topic=title[:500]))
            key, meta = project["id"], {}
        else:
            meta = self.get(key, "project")
            project = self.api(f"projects/{key}")
            if data.get("creationName"):
                changes["title"] = title[:140]
            self.patch(project, changes)
        if cc:
            meta["content"] = cc
        for field in ("themeId", "fileUrl", "creationType"):
            if data.get(field):
                meta[field] = data[field]
        self.put(key, "project", meta)
        return ok(key)

    def patch(self, p, changes):
        changed = {k: v for k, v in changes.items() if p.get(k) != v}
        if changed:
            return self.api(f"projects/{p['id']}", dict(changed, revision=p["revision"]), "PATCH")
        return p

    def outline(self, data, *, resume=False):
        key = data["ppt_id"]
        meta = self.get(key, "project")
        p = self.api(f"projects/{key}")
        conf = meta.get("content", {}).get("themeForMarkdownConfig", {})
        changes = {}
        if count := requested_pages(conf.get("settingPages")):
            changes["page_count"] = count
        if str(meta.get("creationType")) == "1":
            changes["web_research"] = conf.get("netSwitch", True) is True
        if data.get("topic"):
            changes["topic"] = data["topic"][:500]
        if data.get("author_skill") in AUTHOR_SKILLS:
            changes["author_skill"] = data["author_skill"]
        if str(meta.get("creationType")) == "3" and isinstance(data.get("doc"), str):
            changes["source_text"] = data["doc"][:20000]
        if str(meta.get("creationType")) in {"3", "4"} and not p.get("source_ids") and meta.get("fileUrl"):
            changes["source_ids"] = [self.asset_id(meta["fileUrl"])]
        with self.lock:
            meta = self.get(key, "project")
            job = self.api(f"jobs/{meta['outline_job']}") if meta.get("outline_job") else None
            if not job or (not resume and job["status"] not in {"queued", "running"}):
                p = self.patch(self.api(f"projects/{key}"), changes)
                job = self.api(f"projects/{key}/outline-jobs", {"revision": p["revision"], "replace": True, "detailed": True})
                meta["outline_job"] = job["id"]
                self.put(key, "project", meta)
        return "text/event-stream; charset=utf-8", self.outline_events(p, job)

    @staticmethod
    def outline_page(model, position):
        bullets = list(model["bullets"])
        references = [item["title"] for item in model.get("web_references", [])]
        detail = [model.get("notes", "")]
        if references:
            detail.append("资料来源：" + "、".join(references))
        return {"local_page_id": model["id"], "title": model["title"], "page_type": LAYOUT[model["layout"]],
                "page_number": position, "chapter_number": "", "content": "\n".join(bullets),
                "core_message": "\n".join(filter(None, detail)), "layout_desc": model.get("visual_plan", ""),
                "narrative_role": model["layout"], "audience_move": model.get("decision", ""),
                "page_rhythm": model.get("transition", ""), "images": [], "image_count": 0}

    def job_events(self, job_id):
        cursor = 0
        while True:
            with self.http.stream("GET", f"jobs/{job_id}/events", params={"after": cursor},
                                  headers=self.api_auth()) as response:
                response.raise_for_status()
                name = ""
                for line in response.iter_lines():
                    if line.startswith("id: "):
                        cursor = int(line.removeprefix("id: "))
                    elif line.startswith("event: "):
                        name = line.removeprefix("event: ")
                    elif line.startswith("data: "):
                        yield name, json.loads(line.removeprefix("data: "))
                        if name in {"completed", "partial", "failed", "cancelled"}:
                            return
                    elif line.startswith(":"):
                        yield "", None
            # The terminal event is committed with the job state. Read past the last
            # cursor again even if that commit happened while this connection closed.

    def live_events(self, job_id):
        try:
            for event, value in self.job_events(job_id):
                if event:
                    if event in {"completed", "partial", "failed", "cancelled"}:
                        value.get("result", {}).pop("units", None)
                    yield sse(event, value)
                else:
                    yield b": heartbeat\n\n"
        except (httpx.HTTPError, OSError, ValueError, KeyError, Problem):
            yield sse("interrupted", {"message": "连接中断，正在重新连接"})

    def outline_events(self, project, job):
        yield sse("id", {"taskId": project["id"]})
        yield sse("progress", {"step": "outline", "progress": 0})
        prefix = dumps({"main_title": project["title"], "narrative": {"objective": project["requirements"][:200]}})[:-1]
        yield sse("outline_chunk", {"content": prefix + ',"pages":['})
        pages = []
        try:
            for name, event in self.job_events(job["id"]):
                if name == "outline_page":
                    entry = self.outline_page(event["page"], event["position"])
                    yield sse("outline_chunk", {"content": ("," if pages else "") + dumps(entry)})
                    pages.append(entry)
                elif not name:
                    yield b": heartbeat\n\n"
            job = self.api(f"jobs/{job['id']}")
            if job["status"] != "completed":
                error = job.get("error") or {}
                yield sse("error", {"message": error.get("message", "大纲任务未完成"),
                                    "error_code": error.get("code", "outline_failed")})
                return
            if not pages:
                project = self.api(f"projects/{project['id']}")
                pages = [self.outline_page(model, i) for i, model in enumerate(project["outline"], 1)]
                yield sse("outline_chunk", {"content": ",".join(map(dumps, pages))})
            yield sse("outline_chunk", {"content": "]}"})
            yield sse("theme_match", {"theme_id": DEFAULT_THEME, "style": [], "color": []})
            yield sse("complete", {"material": ""})
        except (httpx.HTTPError, OSError, ValueError, KeyError, Problem):
            yield sse("error", {"message": "大纲连接中断，可重新打开当前草稿。", "error_code": "outline_stream_lost"})

    def theme_options(self, theme_id):
        theme = self.themes.get(str(theme_id), {})
        colors = json.loads(theme.get("color") or "[]")
        palette = {"绿色": "#167055", "蓝色": "#285CA1", "紫色": "#6B45A0", "红色": "#A63840",
                   "橙色": "#B4551A", "黄色": "#8C661D", "粉色": "#9B4877", "黑色": "#30343C"}
        accent = next((palette[c] for c in colors if c in palette), "#285CA1")
        name = theme.get("themeName", "本地商务")
        composition = "cards" if any(keyword in name for keyword in ("简约", "教育", "经典")) else (
            "sidebar" if any(keyword in name for keyword in ("科技", "现代", "商务", "政务")) else "editorial"
        )
        background = "#FBFDF8" if "绿" in "".join(colors) else "#FCF9F4" if "国风" in name else "#F6F8FC"
        return {"name": name, "background": background, "foreground": "#172237",
                "accent": accent, "composition": composition}

    def template(self, meta):
        theme_id = str(meta.get("themeId") or DEFAULT_THEME)
        for theme in self.api("templates?include_simple=true"):
            if theme["id"] == theme_id:
                return theme
        raise ValueError("该模板已下架，请重新选择模板。")

    def theme_preview_url(self, theme_id, layout="cover", extension="png"):
        return f"{self.origin}{LOCAL}themes/{theme_id}/{layout}.{extension}"

    def theme_preview(self, theme_id, layout):
        if not theme_id.isdigit():
            response = self.api(f"templates/{theme_id}/preview?layout={layout}", binary=True)
            return response
        return self.recorded_preview(theme_id, layout)

    @lru_cache(maxsize=160)
    def recorded_preview(self, theme_id, layout):
        theme = Template(id=theme_id, **self.theme_options(theme_id))
        example = Slide(title=theme.name, subtitle="项目交付验收", layout=layout,
                        bullets=["对齐范围：确认交付物和验收条件", "收集证据：归档测试记录",
                                 "确认签署：明确交接责任"])
        return "image/png", render([example], theme, "16:9", {}, example.title, "preview")

    def template_response(self, path, result):
        if path == TRAIN + "theme/query":
            rows = [item for item in result.get("rows", [])
                    if not is_simple_template(f'{item.get("themeName", "")} {item.get("style", "")}')]
            rows.insert(0, self.auto_template_row())
            result.update(rows=rows, count=len(rows))
            for item in rows:
                item["previewUrl"] = self.theme_preview_url(item["themeId"])
        if path == TRAIN + "layout/query":
            for item in (result.get("data") or {}).get("layoutList", []):
                layout = LAYOUT_CODES.get(item.get("layoutType"), "content")
                item["previewUrl"] = self.theme_preview_url(item["themeId"], layout)
                details = json.loads(item.get("layoutContent") or "{}")
                details["url"] = self.theme_preview_url(item["themeId"], layout, "html")
                item["layoutContent"] = dumps(details)
        return result

    def auto_template_row(self):
        return {"themeId": DEFAULT_THEME, "themeName": "不使用模板", "category": "aippt",
                "themeSource": "1", "isValid": "1", "style": "[]", "color": "[]", "scene": "[]",
                "config": dumps({"videoConfig": {"size": "16:9", "resolution": "1080p"}}),
                "previewUrl": self.theme_preview_url(DEFAULT_THEME)}

    def custom_templates(self, data):
        recorded_names = {item["themeName"] for item in self.themes.values()}
        rows = []
        for theme in self.api("templates"):
            if theme["id"]==DEFAULT_THEME:
                if data.get("themeId") in (None,"",DEFAULT_THEME):
                    rows.append(self.auto_template_row())
                continue
            if theme["name"] in recorded_names or data.get("themeId") not in (None, "", theme["id"]):
                continue
            rows.append({"themeId": theme["id"], "themeName": theme["name"], "category": "aippt",
                         "themeSource": "1", "isValid": "1", "style": "[]", "color": "[]", "scene": "[]",
                         "config": dumps({"videoConfig": {"size": "16:9", "resolution": "1080p"}}),
                         "previewUrl": self.theme_preview_url(theme["id"], "content" if theme["id"] in SKILL_STYLES else "cover")})
        return ok(rows=rows, count=len(rows))

    def custom_layouts(self, theme_id):
        rows = []
        for code, layout in LAYOUT_CODES.items():
            identifier = f"{theme_id}-{code}"
            url = self.theme_preview_url(theme_id, layout)
            rows.append({"themeId": theme_id, "layoutId": identifier, "layoutType": code,
                         "layoutName": LAYOUT[layout], "previewUrl": url,
                         "layoutContent": dumps({"url": self.theme_preview_url(theme_id, layout, "html"),
                                                 "configInfo": {"layoutId": identifier}})})
        return ok({"config": {}, "layoutList": rows})

    def generate(self, data):
        key = data["ppt_id"]
        meta = self.get(key, "project")
        p = self.api(f"projects/{key}")
        image_mode = p.get("generation_mode") == "image"
        meta["themeId"] = DEFAULT_THEME if image_mode else data.get("theme_id") or DEFAULT_THEME
        selected = meta["themeId"] == DEFAULT_THEME
        full = selected and data.get("full_page_image", p.get("full_page_image", False)
                                     and data.get("visual_style", "auto") == "auto")
        if not isinstance(full, bool):
            raise ValueError("请选择生成方式。")
        style = data.get("visual_style", p.get("visual_style", "auto"))
        density = data.get("illustration", p.get("illustration", "few"))
        if not isinstance(style, str) or style not in STYLES or density not in ("none", "few", "many"):
            raise ValueError("请选择有效的视觉风格和配图数量。")
        if full:
            template = BUILTIN_TEMPLATES[DEFAULT_THEME].model_dump()
        elif selected:
            template = BUILTIN_TEMPLATES[DEFAULT_THEME].model_dump()
            setup = ProjectInput.model_validate({k: p[k] for k in ProjectInput.model_fields if k in p})
            resolved = resolve_style(setup.model_copy(update={"visual_style": style}))
            template.update(style_direction(resolved).model_dump(exclude={"rationale"}), font=style_font(resolved))
        else:
            template = self.template(meta)
        incoming = data["outline"]["pages"]
        setting = meta.get("content", {}).get("themeForMarkdownConfig", {}).get("settingPages")
        expected = requested_pages(setting)
        if expected and expected != len(incoming):
            raise ValueError(f"已选 {expected} 页，当前大纲有 {len(incoming)} 页，请返回重新生成大纲。")
        pages = []
        for item in incoming:
            consumed = {page["id"] for page in pages}
            original = next((s for s in p["outline"] if s["id"] == item.get("local_page_id") and s["id"] not in consumed), None)
            if original is None:
                original = next((s for s in p["outline"] if s["title"] == item["title"] and s["id"] not in consumed), {})
            page = {**original, "id": original.get("id") or uuid4().hex, "title": item["title"],
                    "bullets": [b for b in item.get("content", "").splitlines() if b.strip()],
                    "layout": REVERSE.get(item.get("page_type"), "content"),
                    "notes": item.get("core_message") or original.get("notes", ""),
                    "visual_plan": item.get("layout_desc") or original.get("visual_plan", ""),
                    "decision": item.get("audience_move") or original.get("decision", ""),
                    "transition": item.get("page_rhythm") or original.get("transition", "")}
            pages.append(page)
        p = self.patch(p, {"outline": pages, "template_id": meta["themeId"], "visual_style": style,
                           "full_page_image": full,
                           "illustration": density, "author_skill": "auto" if selected else gorden.SKILL,
                           "page_count": len(pages)})
        # Reuse an accepted job on refresh, never after changing a source, visual preference or brief.
        inputs = {k: p.get(k) for k in (*ProjectInput.model_fields, "research_sources", "outline")}
        design = hashlib.sha256(json.dumps(inputs, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
        reuse_outline = (meta.get("generated_outline") == data["outline"] and meta.get("template") == template
                         and meta.get("generated_design") == design)
        remaining = []
        if meta.get("job") and reuse_outline:
            job = self.api("jobs/" + meta["job"])
            if job["status"] == "partial":
                remaining = [failure["id"] for failure in job["result"].get("failed", [])]
            if job["status"] in ("failed", "cancelled", "partial"):
                job = None
        else:
            job = None
        if not job:
            quote = self.api(f"projects/{key}/generation-quotes", {
                "revision": p["revision"], "replace": bool(p["slides"]), "page_ids": remaining,
            })
            job = self.api(f"projects/{key}/generation-jobs", {"quote_id": quote["id"]})
            meta.update(job=job["id"], template=template, generated_outline=data["outline"], generated_design=design)
            self.put(key, "project", meta)
        return ok({"task_id": job["id"], "ppt_id": key, "topic": p["topic"], "page_count": len(pages),
                   "execution_status": "started", "billing_info": {"enabled": True, "amount": len(pages),
                   "success": True, "page_count": len(pages), "score": len(pages)}})

    def urls(self, p, s):
        base = f"{self.origin}{LOCAL}projects/{p['id']}/{s['id']}"
        return base + "/page.json", base + "/preview.png"

    def view(self, p, meta, snake=False):
        slides = p["slides"]
        cc = {**meta.get("content", {})}
        cc["pptData"] = [{"pptHtmlUrl": self.urls(p,s)[0], "pptHtmlId": s["id"],
                          "previewData": {"configInfo": {"type": s["layout"]}, "bgElement":
                              {"type": "image", "id": s["id"], "url": self.urls(p,s)[1]}}} for s in slides]
        fields = {"pptId": p["id"], "creationName": p["title"], "creationContent": dumps(cc),
                  "creationType": str(meta.get("creationType", 1)), "pptType": "2", "fileUrl": meta.get("fileUrl",""),
                  "themeId": meta.get("themeId", DEFAULT_THEME), "illustrationMode": "pro", "titleContent": dumps({"title": p["title"]}),
                  "layout": "{}", "taskId": meta.get("job",""), "taskStatus": "2" if slides else "0",
                  "generationMode": p.get("generation_mode", "classic"),
                  "partCount": len(slides) or (len(p["outline"]) if meta.get("job") else 0),
                  "processCount": len(slides), "status": 1 if slides else 0 if meta.get("job") else 2,
                  "previewUrl": self.urls(p, slides[0])[1] if slides else f"{self.origin}{LOCAL}projects/{p['id']}/cover.png",
                  "isValid": 1, "isLocked": "0", "isLimited":"0",
                  "createTime": p["created_at"], "updateTime": p["updated_at"]}
        if snake:
            fields = {re.sub(r"([A-Z])", lambda m: "_" + m[0].lower(), k): v for k,v in fields.items()}
        return fields

    def status(self, p, meta):
        job = self.api("jobs/" + meta["job"])
        if job["status"] == "completed":
            p = self.api("projects/" + p["id"])
        ids = [{"file_id": s["id"], "url": self.urls(p,s)[0]} for s in p["slides"]]
        nodes = [{"nodeId": s["id"], "name": f"生成页面_{i+1}", "index": i, "status": "completed",
                  "outputFile": s["id"]} for i,s in enumerate(p["slides"])]
        return ok({"status": job["status"], "taskId": job["id"], "error": job.get("error"),
                  "progress": {"total": job["total"], "completed": job["finished"],
                                "percentage": 100*job["finished"]/max(1,job["total"]),
                                "failed": len(job["result"].get("failed", []))},
                   "steps": [{"stepId": "generate_pages", "name": "生成页面", "status": job["status"], "nodes": nodes},
                             {"stepId": "generate_script", "name":"演讲稿", "status": job["status"], "nodes": []}],
                   "variables": {"页面列表": ids, "口播稿列表": {"file_id": job["id"],
                                  "url": self.origin + LOCAL + f"projects/{p['id']}/notes.json"}}})

    def history(self, data):
        limit = min(100, max(1, int(data.get("limit", 15))))
        offset = (max(1, int(data.get("page", 1))) - 1) * limit
        with closing(sqlite3.connect(self.database)) as db:
            entries = db.execute("SELECT id, data FROM records WHERE kind='project' ORDER BY rowid DESC").fetchall()
        rows = []
        for key, raw in entries:
            try:
                project = self.api(f"projects/{key}")
            except httpx.HTTPStatusError as error:
                if error.response.status_code == 404:
                    continue
                raise
            rows.append(self.view(project, json.loads(raw)))
        term = str(data.get("creationName") or "").casefold()
        rows = [row for row in rows if term in row["creationName"].casefold()]
        return ok(rows=rows[offset:offset+limit], count=len(rows))

    def page(self, p, s, i, meta):
        html = ""
        if p["template_id"] in NATIVE_PAGES or p["template_id"] in gorden.catalog():
            html = self.api(f"projects/{p['id']}/slides/{s['id']}/native-editor")["html"]
        image_url = self.origin + LOCAL + "asset/" + s["image"]["asset_id"] if s.get("image") else ""
        if not html:
            theme = meta.get("template")
            if theme is None:
                theme = (BUILTIN_TEMPLATES[DEFAULT_THEME].model_dump()
                         if s.get("image_canvas") or s.get("full_page") else self.template(meta))
            html = editable_html(Slide.model_validate(s), Template.model_validate(theme), p["ratio"], i + 1, image_url,playback=True)
        return {f"页面列表${i}": {"title": s["title"], "page_type": LAYOUT[s["layout"]], "page_number": i+1,
                "total_pages": len(p["slides"]), "html_content": html, "image": self.urls(p,s)[1],
                "file_name": f"page_{i+1}.html", "generated_images": []}}

    def batch(self, p, data):
        old = {s["id"]: s for s in p["slides"]}
        slides, updated, created = [], [], {}
        for n, item in enumerate(data["pptInfo"], 1):
            key = item.get("file_id") or item.get("pptHtmlId")
            s = dict(old.get(key, {}))
            if not s:
                s.update(id=uuid4().hex, title=item.get("title") or f"第 {n} 页", layout="content", bullets=[])
                created[item.get("ppt_id", s["id"])] = s["id"]
            if "script_content" in item:
                s["notes"] = item["script_content"]
            if item.get("html_content"):
                raw = item["html_content"]
                html = raw if raw.lstrip().startswith("<") else base64.b64decode(raw, validate=True).decode()
                parser = SlideText()
                parser.feed(html)
                if s.get("native_copy"):
                    native=s["native_copy"]
                    slots=native["texts"]
                    for field,value in parser.fields.items():
                        if field.startswith("native-") and field[7:] in slots:
                            slots[field[7:]]=value
                    displayed_title=slots.get(native.get("title_slot"))
                    if displayed_title is None and native["template_id"] in gorden.catalog():
                        source=next((p for p in gorden.detail(native["template_id"])["pages"] if p["slide_number"]==native["page"]),None)
                        source_title=gorden.title_slot(source,legacy=True) if source else None
                        displayed_title=slots.get(source_title["slot_id"]) if source_title else None
                    if s["title"]==native["original_title"] and parser.fields.get("title")==displayed_title:
                        parser.fields.pop("title",None)
                for k in ("title", "subtitle"):
                    if k in parser.fields and (k != "title" or parser.fields[k].strip()):
                        s[k] = parser.fields[k]
                if canvas := s.get("image_canvas"):
                    for index, item_text in enumerate(canvas["texts"]):
                        field = f"canvas-{index}"
                        if item_text["field"] == "text" and field in parser.fields:
                            item_text["text"] = parser.fields[field][:240]
                    if s.get("table"):
                        for row, cells in enumerate([s["table"]["headers"], *s["table"]["rows"]]):
                            for col in range(len(cells)):
                                value = parser.fields.get(f"cell-{row}-{col}")
                                if value is not None and (row or value.strip()):
                                    cells[col] = value[:120 if row else 80]
                previous_bullets = s["bullets"]
                bullets = []
                for position in range(8):
                    field = f"bullet{position}"
                    if field in parser.fields:
                        value = parser.fields[field].strip()
                    elif any(field + suffix in parser.fields for suffix in ("-label", "-body")):
                        label = parser.fields.get(field + "-label", "").strip()
                        body = parser.fields.get(field + "-body", "").strip()
                        value = "：".join(part for part in (label, body) if part)
                    elif position < len(previous_bullets):
                        value = previous_bullets[position]
                    else:
                        continue
                    if value:
                        bullets.append(value)
                s["bullets"] = bullets
            slides.append(s)
            updated.append({"page_number": n, "file_id": s["id"], "image": self.urls(p,s)[1]})
        self.patch(p, {"slides": slides})
        return ok({"ppt_id": p["id"], "total_pages": len(slides), "updated_pages": updated,
                   "new_page_file_id_map": created, "preview_sync": "ok"})

    def dispatch(self, method, path, data, body, content_type):
        if method == "GET" and path == LOCAL + "image-styles":
            return {"styles": style_catalog()}
        if method == "GET" and (match := re.fullmatch(LOCAL + r"styles/([a-z]+)/(cover|content)\.jpg", path)):
            if match[1] != "auto":
                raise ValueError("该风格不存在。")
            preview = Path(__file__).parent / "ppt_backend" / "style_previews" / f"{match[1]}-{match[2]}.jpg"
            return "image/jpeg", preview.read_bytes()
        if method == "GET" and (match := re.fullmatch(LOCAL + rf"projects/({ID})/design", path)):
            project = self.api(f"projects/{match[1]}")
            state = {k: project[k] for k in ("template_id", "visual_style", "illustration", "generation_mode",
                                             "full_page_image")}
            state["template_name"] = gorden.catalog().get(state["template_id"], {}).get("name", "自主设计")
            return state
        if method=="GET" and (match:=re.fullmatch(LOCAL+rf"themes/({THEME_ID})/native/(\d{{1,3}})/(chart|table|image|none)\.png",path)):
            return self.api(f"templates/{match[1]}/native/{match[2]}/{match[3]}.png",binary=True)
        if method=="GET" and path==LOCAL+"gorden-library":
            return {"items":[{"id":key,"name":value["name"],"description":value["description"],
                              "pages":value["count"],"simple":value["simple"],
                              "preview":self.theme_preview_url(key),"sample":self.origin+LOCAL+"themes/"+key+"/sample.pptx"}
                             for key,value in gorden.catalog().items()]}
        if method=="POST" and (match:=re.fullmatch(LOCAL+rf"projects/({ID})/original",path)):
            project_id=match[1]
            saved=self.get(project_id,"project").get("content",{}).get("outline",{})
            if not saved.get("pages"):
                raise ValueError("请先生成并确认大纲。")
            selected=data.get("template_id") or self.api(f"projects/{project_id}")["template_id"]
            if not isinstance(selected, str) or selected != DEFAULT_THEME and selected not in gorden.catalog():
                raise ValueError("样板不存在。")
            preferences = {key: data[key] for key in ("visual_style", "illustration", "full_page_image") if key in data}
            return self.generate({"ppt_id":project_id,"outline":saved,"theme_id":selected, **preferences})
        if method == "GET" and (match := re.fullmatch(LOCAL + rf"live/jobs/({ID})/slides/({ID})\.png", path)):
            return self.api(f"jobs/{match[1]}/slides/{match[2]}/preview", binary=True)
        if method == "GET" and (match := re.fullmatch(LOCAL + rf"live/jobs/({ID})", path)):
            self.api(f"jobs/{match[1]}")
            return "text/event-stream; charset=utf-8", self.live_events(match[1])
        if method == "GET" and (match := re.fullmatch(LOCAL + rf"projects/({ID})/live/(outline|generate)", path)):
            meta = self.get(match[1], "project")
            job_id = meta.get("outline_job" if match[2] == "outline" else "job")
            job = self.api(f"jobs/{job_id}") if job_id else None
            if not job or job["status"] not in {"queued","running","partial","failed"}:
                return {"job":None}
            return {"job":{k:job[k] for k in ("id","status","total")}}
        if match := re.fullmatch(LOCAL + rf"projects/({ID})/revision-assistant", path):
            project = self.api(f"projects/{match[1]}")
            if method == "GET":
                return {"pages": [{"id": s["id"], "title": s["title"]} for s in project["slides"]]}
            instructions = str(data.get("instructions", "")).strip()
            if not instructions:
                raise ValueError("请输入当前页的修改要求。")
            quote = self.api(f"projects/{match[1]}/generation-quotes", {"revision": project["revision"], "replace": True,
                             "page_ids": [data.get("page_id")], "instructions": instructions})
            return self.api(f"projects/{match[1]}/generation-jobs", {"quote_id": quote["id"]})
        if path == LOCAL + "author-skills" or re.fullmatch(LOCAL + rf"projects/({ID})/author-skill", path):
            choices = [{"id": "auto", "name": "自主设计"}] + self.api("skills")["skills"]
            value = "auto"
            if path != LOCAL + "author-skills":
                p = self.api(f"projects/{path.split('/')[-2]}")
                if method == "POST":
                    if data.get("author_skill") not in {c["id"] for c in choices}:
                        raise ValueError("请选择已通过评审的技能。")
                    p = self.patch(p, {"author_skill": data["author_skill"]})
                value = p["author_skill"]
            return {"value": value, "choices": choices}
        if match := re.fullmatch(LOCAL + rf"themes/({THEME_ID})/(cover|agenda|section|content|summary)\.png", path):
            return self.theme_preview(*match.groups())
        if match := re.fullmatch(LOCAL + rf"themes/({THEME_ID})/(cover|agenda|section|content|summary)\.html", path):
            image = escape(self.theme_preview_url(*match.groups()), quote=True)
            return "text/html; charset=utf-8", (
                '<!doctype html><html lang="zh-CN"><meta charset="utf-8">'
                '<body style="margin:0;height:100vh;display:grid;place-items:center">'
                f'<img src="{image}" alt="模板版式" style="width:100%;height:100%;object-fit:contain"></body></html>'
            ).encode()
        if match := re.fullmatch(LOCAL + rf"themes/({THEME_ID})/sample\.pptx", path):
            return self.api(f"templates/{match[1]}/sample.pptx", binary=True)
        if path == TRAIN + "theme/query":
            theme_id = str(data.get("themeId") or "")
            return self.custom_templates(data)
        if path == TRAIN + "layout/query":
            theme_id = str(data.get("themeId") or "")
            return self.custom_layouts(theme_id) if theme_id in {t["id"] for t in self.api("templates")} else ok({"layoutList": []})
        if path == "/api/pan/files/addFile":
            key = uuid4().hex
            self.put(key, "library", {k:v for k,v in data.items() if k in ("fileName","fileUrl","fileSize","filePath","fileNo","name","url")})
            return ok(key)
        if path == "/api/admin/file/upload":
            msg = BytesParser(policy=default).parsebytes(f"Content-Type: {content_type}\r\n\r\n".encode()+body)
            rows = []
            for part in msg.iter_parts():
                if part.get_filename():
                    filename = part.get_filename()
                    a = self.api("assets", files={"file": (filename, part.get_payload(decode=True), part.get_content_type())})
                    url = self.origin + LOCAL + "asset/" + a["id"]
                    rows.append({"fileNo": a["id"], "filePath": url, "accessUrl": url, "fileType": Path(filename).suffix,
                                 "fileName": a["filename"], "fileSize": a["size"], "uploadType": "local"})
            if not rows:
                raise ValueError("未收到上传文件")
            return ok(rows=rows, count=len(rows))
        if path.startswith("/api/admin/file/md5/"):
            return ok(rows=[], count=0)
        if path == "/api/doctool/jobs/submit":
            key = uuid4().hex
            ids = [self.asset_id(f["url"]) for f in data["files"]]
            self.put(key, "docs", ids)
            return ok({"jobId": key})
        if m := re.fullmatch(r"/api/doctool/jobs/("+ID+r")(/result)?", path):
            ids = self.get(m[1], "docs")
            if not m[2]:
                return ok({"status": "SUCCESS"})
            docs = []
            for key in ids:
                a = self.api("assets/" + key)
                docs.append({"name": a["filename"], "assets": [], "pages": [
                    {"pageNumber": i,"content": c["text"]} for i,c in enumerate(a["data"]["chunks"],1)]})
            return ok({"documents": docs})
        if path == "/api/user/trade/balance/info":
            return ok({"score": self.api("credits")["available"], "details": []})
        if path == TRAIN + "save":
            return self.save(data)
        if path == TRAIN + "query/create/history":
            return self.history(data)
        if path == AI + "generate/outline/stream":
            return self.outline(data)
        if match := re.fullmatch(AI + rf"generate/outline/stream/({ID})", path):
            return self.outline({"ppt_id": match[1]}, resume=True)
        if path == AI + "task/create":
            return self.generate(data)
        if path == AI + "ppt/export":
            key, kind = data["ppt_id"], data["export_type"]
            if not re.fullmatch(ID, key):
                return None
            self.get(key,"project")
            fmt = "pdf" if "pdf" in kind else "pptx" if "ppt" in kind else None
            if not fmt:
                raise ValueError("此导出类型未接入")
            p = self.api("projects/" + key)
            job = self.api(f"projects/{key}/exports", {"revision": p["revision"], "format": fmt})
            self.put(job["id"], "export", {"ppt_id": key, "export_type": kind, "ext": fmt})
            return ok({"export_id": job["id"], "status": "pending", "is_cached": False})
        if m := re.fullmatch(AI + f"ppt/export/({ID})/status", path):
            meta = self.get(m[1], "export")
            job = self.api("jobs/" + m[1])
            url = self.origin + LOCAL + f"export/{m[1]}/presentation.{meta['ext']}"
            return ok({**meta, "export_id": m[1], "status": job["status"], "url": url if job["status"]=="completed" else "",
                       "error": job.get("error"), "is_cached": False})
        if m := re.fullmatch(LOCAL + rf"export/({ID})/presentation\.(pptx|pdf)", path):
            self.get(m[1], "export")
            request = self.http.build_request("GET", f"jobs/{m[1]}/download", headers=self.api_auth())
            response = self.http.send(request, stream=True)
            try:
                response.raise_for_status()
            except httpx.HTTPStatusError:
                response.read()
                response.close()
                raise
            return response.headers["content-type"], self.download_chunks(response), {
                name: response.headers[name] for name in ("Content-Length", "Content-Disposition") if name in response.headers}
        if m := re.fullmatch(LOCAL + f"asset/({ID})", path):
            return self.api(f"assets/{m[1]}/download", binary=True)
        if m := re.fullmatch(AI + f"sse/session/({ID})", path):
            return ok({"exists": False, "status": "completed"})
        if m := re.fullmatch(AI + f"session/({ID})", path):
            return ok({"fileId": m[1], "data": []})
        if m := re.fullmatch(AI + f"ppt/({ID})(/.*)?", path):
            key, action = m[1], m[2] or ""
        elif m := re.fullmatch(LOCAL + f"projects/({ID})/(.*)", path):
            key, action = m[1], "/" + m[2]
        elif path in (TRAIN+"query", TRAIN+"query/content", AI+"ppt/update-title"):
            key, action = data.get("pptId") or data.get("ppt_id"), path
        else:
            return None
        if not re.fullmatch(ID, str(key)):
            return None  # Recorded examples have legacy 30-character IDs.
        meta = self.get(key, "project")
        p = self.api("projects/" + key)
        if not action or action.startswith(TRAIN):
            return ok(self.view(p, meta, snake=not action))
        if action == "/status":
            return self.status(p, meta)
        if action == "/qa":
            return ok({"pageNum": data["pageNum"], "hasQa": False, "passedIssues": [], "fixedIssues": []})
        if action.startswith("/regenerate/last-record/"):
            return ok({})
        if action == AI+"ppt/update-title":
            self.patch(p, {"title": data["creation_name"]})
            return ok(data)
        if action == "/batch-update":
            return self.batch(p, data)
        if action == "/notes.json":
            return [s["notes"] for s in p["slides"]]
        if action == "/cover.png" and method in {"GET","HEAD"}:
            if p["slides"]:
                return self.api(f"projects/{key}/slides/{p['slides'][0]['id']}/preview", binary=True)
            outline = p["outline"]
            title = outline[0]["title"] if outline else p["title"]
            return "image/png", draft_cover_png(title, len(outline), p["ratio"])
        if m := re.fullmatch(f"/({ID})/(page.json|preview.png)", action):
            for i,s in enumerate(p["slides"]):
                if s["id"] == m[1]:
                    if m[2]=="page.json":
                        return self.page(p,s,i,meta)
                    return self.api(f"projects/{key}/slides/{s['id']}/preview", binary=True)
        raise ValueError("此操作尚未接入本地项目")

    def handle(self, handler, method, path, body):
        if not path.startswith((AI, TRAIN, LOCAL, "/api/admin/file/", "/api/pan/files/addFile", "/api/doctool/jobs", "/api/user/trade/balance/info")):
            return False
        origins = {self.origin, self.origin.replace("127.0.0.1", "localhost")}
        if ("http://" + handler.headers.get("Host","") not in origins or
                handler.headers.get("Origin", self.origin) not in origins or
                handler.headers.get("Sec-Fetch-Site") == "cross-site"):
            handler.send_error(403)
            return True
        content_type = handler.headers.get("Content-Type","")
        try:
            data = json.loads(body) if body and "json" in content_type else {}
            if method == "POST" and path != AI + "generate/outline/stream":
                with self.lock:
                    result = self.dispatch(method, path, data, body, content_type)
            else:
                result = self.dispatch(method, path, data, body, content_type)
            if result is None:
                return False
            status = 200
        except (ValueError, KeyError, OSError, httpx.HTTPError, Problem) as e:
            message = str(e)
            if isinstance(e, httpx.HTTPStatusError):
                error = e.response.json()
                message = error.get("message") or str(error.get("detail", e.response.status_code))
            elif isinstance(e, Problem):
                message = e.payload["message"]
            if path.startswith(AI + "generate/outline/stream"):
                data = {"message": message, "error_code": e.payload["code"] if isinstance(e, Problem) else "outline_error"}
                result = ("text/event-stream; charset=utf-8", f"event: error\ndata: {dumps(data)}\n\n".encode())
                status = 200
            else:
                result = {"rspCode":"1000", "rspDesc":message, "success":False, "data":None}
                status = 400
        headers = {}
        if isinstance(result,httpx.Response):
            mime, payload = result.headers["content-type"], result.content
            if disposition := result.headers.get("content-disposition"):
                headers["Content-Disposition"] = disposition
        elif isinstance(result,tuple):
            mime,payload = result[:2]
            if len(result) == 3:
                headers.update(result[2])
        else:
            mime,payload = "application/json; charset=utf-8",dumps(result).encode()
        handler.send_response(status)
        if isinstance(payload, Iterator):
            handler.send_header("Content-Type", mime)
            handler.send_header("Cache-Control", "no-cache")
            handler.send_header("X-Accel-Buffering", "no")
            handler.send_header("Connection", "close")
            for name, value in headers.items():
                handler.send_header(name, value)
            handler.end_headers()
            handler.close_connection = True
            try:
                for chunk in payload:
                    handler.wfile.write(chunk)
                    handler.wfile.flush()
            except (ConnectionResetError, BrokenPipeError):
                pass
            finally:
                payload.close()
            return True
        policy = "default-src 'none'; img-src 'self'; style-src 'unsafe-inline'" if mime.startswith("text/html") else "default-src 'none'"
        for name,value in {"Content-Type":mime,"Content-Length":str(len(payload)), "Cache-Control":"no-store",
                           "X-Content-Type-Options":"nosniff","Content-Security-Policy":policy,**headers}.items():
            handler.send_header(name,value)
        handler.end_headers()
        if handler.command != "HEAD":
            handler.wfile.write(payload)
        return True

    @staticmethod
    def download_chunks(response):
        try:
            yield from response.iter_bytes(chunk_size=65536)
        finally:
            response.close()
