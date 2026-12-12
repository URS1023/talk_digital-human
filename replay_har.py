"""Extract a browser HAR and replay its captured responses on localhost."""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import mimetypes
import re
import shutil
from collections import defaultdict
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

import httpx

from replay_catalog import entry_module, inspect_routes, render_catalog
from portal_ppt import PortalPPT


WORKSPACE = Path(__file__).resolve().parent
ARCHIVE = WORKSPACE / "kejian365.com.har"
DATA = WORKSPACE / "replay-data"
CAPTURE = WORKSPACE / "ppt-capture"
FLOW_CAPTURE = WORKSPACE / "ppt-flow"
OBSERVED = WORKSPACE / "platform-capture.json"
PRIMARY_HOST = "kejian365.com"
ENTRY_PATH = "/tdh-portal/"
STUDIO_PATH = "/local-ppt/studio/"
STUDIO_API = "/local-ppt/studio-api/"
STUDIO_FILES = {
    "index.html", "studio.js", "studio.css", "api.js", "views.js", "avatar-studio.js",
    "portal-entry.js", "portal-avatar.css", "portal-image-ppt.css", "image-ppt-preview.webp",
}
ASSET_PATH = f"{ENTRY_PATH}assets/"
EXTERNAL_PREFIX = "/_har/"
CAPTURE_PREFIX = "/ppt-capture/"
FLOW_PREFIX = "/ppt-flow/"
CATALOG_PATH = "/replay/"
ADDITIONAL_PORTALS = {
    "/square-portal/": "课件广场",
    "/pages/companyHome/": "智能培训介绍（页面快照）",
    "/pages/cooperationAgent/": "合作代理",
    "/pages/enterpriseCooperation/": "企业服务（页面快照）",
    "/oapi-portal/": "开放平台",
}
CONTENT_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+)")
REQUEST_RANGE = re.compile(r"bytes=(\d*)-(\d*)")
PPT_STATUS = re.compile(r"/api/aippt/v1/ppt/[^/]+/status")
PPT_DETAIL = re.compile(r"/api/aippt/v1/ppt/[^/]+")
PPT_SCRIPT = re.compile(r"/_har/[^/]+/aippt/workflow/[^/]+/generate_script/口播稿列表\.json")
LOCAL_POLICY = "default-src 'self' data: blob: 'unsafe-inline' 'unsafe-eval'; form-action 'self'"


def _body_digest(body: bytes) -> str:
    try:
        body = json.dumps(json.loads(body), sort_keys=True, separators=(",", ":")).encode("utf-8")
    except (ValueError, UnicodeError):
        pass
    return hashlib.sha256(body).hexdigest()


def _local_path(host: str, path: str) -> str:
    return path if host == PRIMARY_HOST else f"{EXTERNAL_PREFIX}{host}{path}"


def _extract_entries(source: list[dict], bodies: Path) -> list[dict]:
    routes = []
    for entry in source:
        request = entry["request"]
        response = entry["response"]
        content = response["content"]
        if "text" not in content or response["status"] not in {200, 206}:
            continue

        headers = {header["name"].lower(): header["value"] for header in response["headers"]}
        content_type = headers.get("content-type", content.get("mimeType", "application/octet-stream"))
        media_type = content_type.split(";", 1)[0].lower()
        body = content["text"].encode("utf-8")
        if content.get("encoding") == "base64":
            body = base64.b64decode(body)
        segment = None
        if response["status"] == 206:
            match = CONTENT_RANGE.fullmatch(headers.get("content-range", ""))
            if not match:
                continue
            segment = [int(value) for value in match.groups()]
            start, end, total = segment
            if not 0 <= start <= end < total or len(body) != end - start + 1:
                continue

        suffix = mimetypes.guess_extension(media_type) or ".bin"
        name = hashlib.sha256(body).hexdigest() + suffix
        output = bodies / name
        if not output.exists():
            output.write_bytes(body)

        address = urlsplit(request["url"])
        request_body = request.get("postData", {}).get("text", "").encode("utf-8")
        routes.append({
            "path": _local_path(address.netloc, unquote(address.path or "/")),
            "query": address.query,
            "method": request["method"],
            "digest": _body_digest(request_body) if request_body else "",
            "file": name,
            "content_type": content_type,
            "segment": segment,
        })
    return routes


def _extract(archives: list[Path]) -> None:
    bodies = DATA / "bodies"
    bodies.mkdir(parents=True, exist_ok=True)
    hosts = set()
    routes = []
    for path in archives:
        with path.open(encoding="utf-8-sig") as archive:
            source = json.load(archive)["log"]["entries"]
        hosts.update(urlsplit(entry["request"]["url"]).netloc for entry in source)
        routes.extend(_extract_entries(source, bodies))
        del source

    manifest = DATA / "index.json"
    pending = manifest.with_suffix(".tmp")
    pending.write_text(json.dumps({"hosts": sorted(hosts), "routes": routes}), encoding="utf-8")
    pending.replace(manifest)
    print(f"Extracted {len(routes)} responses to {DATA}", flush=True)


class _Replay:
    def __init__(self, port: int) -> None:
        index = json.loads((DATA / "index.json").read_text(encoding="utf-8"))
        self.origin = f"http://127.0.0.1:{port}"
        origins = "|".join(re.escape(host) for host in index["hosts"])
        self.external_urls = re.compile(rf"(?:https?:)?//({origins})(?![\w.-])", re.IGNORECASE)
        self.routes = defaultdict(list)
        for route in index["routes"]:
            self.routes[route["method"], route["path"]].append(route)
        self.ppt_snapshots = self._completed_ppt_snapshots()
        self.response_count = len(index["routes"])
        self.coverage = self._inspect_catalog()
        self.portal = PortalPPT(self.origin, DATA.parent, self.routes)

    def _completed_ppt_snapshots(self) -> dict[tuple[str, str, str], str]:
        snapshots = {}
        for (method, path), routes in self.routes.items():
            if method == "GET" and PPT_SCRIPT.fullmatch(path):
                script = next((route for route in reversed(routes) if route["segment"] is None), None)
                if script:
                    snapshots[method, path, ""] = script["file"]
                continue
            is_status = PPT_STATUS.fullmatch(path)
            is_query = method == "POST" and path in {"/api/train/ppt/query", "/api/train/ppt/query/content"}
            if not is_query and (method != "GET" or not (is_status or PPT_DETAIL.fullmatch(path))):
                continue
            for route in reversed(routes):
                if route["segment"] is not None or "json" not in route["content_type"]:
                    continue
                try:
                    response = json.loads((DATA / "bodies" / route["file"]).read_bytes())
                except (OSError, ValueError):
                    continue
                payload = response.get("data") if isinstance(response, dict) else None
                if not isinstance(payload, dict):
                    continue
                page_count = payload.get("partCount" if is_query else "part_count")
                ready = (payload.get("status") == "completed" if is_status
                         else isinstance(page_count, int) and page_count > 0 and payload.get("status") == 1)
                if ready:
                    snapshots.setdefault((method, path, route["digest"] if is_query else ""), route["file"])
                    if not is_query:
                        break
        return snapshots

    def _inspect_catalog(self) -> dict:
        html_files = self.routes.get(("GET", ENTRY_PATH), [])
        scripts = {
            path.removeprefix(ASSET_PATH): next(route for route in routes if route["segment"] is None)
            for (method, path), routes in self.routes.items()
            if method == "GET" and path.startswith(ASSET_PATH) and any(route["segment"] is None for route in routes)
        }
        module = entry_module((DATA / "bodies" / html_files[0]["file"]).read_bytes()) if html_files else None
        bundle = (DATA / "bodies" / scripts[module]["file"]).read_bytes() if module in scripts else b""
        coverage = inspect_routes(bundle, set(scripts))
        coverage["entry_module"] = module
        coverage["response_count"] = self.response_count
        coverage["portals"] = {path: text for path, text in ADDITIONAL_PORTALS.items() if ("GET", path) in self.routes}
        coverage["observed"] = OBSERVED.is_file()
        coverage["ppt_flow"] = (FLOW_CAPTURE / "index.html").is_file()
        return coverage

    def rewrite(self, body: bytes) -> bytes:
        def rewrite_origin(match: re.Match[str]) -> str:
            return self.origin + _local_path(match[1].lower(), "")

        try:
            return self.external_urls.sub(rewrite_origin, body.decode("utf-8")).encode("utf-8")
        except UnicodeDecodeError:
            return body


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def __init__(self, *args, replay: _Replay, **kwargs) -> None:
        self.replay = replay
        super().__init__(*args, **kwargs)

    def do_GET(self) -> None:
        self._serve("GET")

    def do_HEAD(self) -> None:
        self._serve("GET")

    def do_POST(self) -> None:
        self._serve_request("POST")

    def do_PATCH(self) -> None:
        self._serve_request("PATCH")

    def do_DELETE(self) -> None:
        self._serve_request("DELETE")

    def _serve_request(self, method: str) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 <= length <= 32 * 1024 * 1024:
            self.send_error(413)
            return
        body = self.rfile.read(length)
        self._serve(method, body=body)

    def _serve(self, method: str, body: bytes = b"") -> None:
        address = urlsplit(self.path)
        path = unquote(address.path)
        if path.startswith(STUDIO_API):
            self._studio_api("HEAD" if self.command == "HEAD" else method, path.removeprefix(STUDIO_API),
                             address.query, body)
            return
        if method == "GET" and path in ("/local-ppt", "/local-ppt/", STUDIO_PATH.rstrip("/")):
            target = STUDIO_PATH + ("?" + address.query if address.query else "")
            if path in ("/local-ppt", "/local-ppt/") and not address.query:
                target = ENTRY_PATH + "#/pptGenSyllabus?source=ppt&type=theme&mode=image"
            self.send_response(302)
            self.send_header("Location", target)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if method == "GET" and path.startswith(STUDIO_PATH):
            filename = path.removeprefix(STUDIO_PATH) or "index.html"
            if filename not in STUDIO_FILES:
                self.send_error(404)
                return
            file = WORKSPACE / "ppt_backend" / "studio" / filename
            kind = mimetypes.guess_type(filename)[0] or "text/plain"
            content_type = kind if kind.startswith("image/") else kind + "; charset=utf-8"
            self._send_headers(200, content_type, file.stat().st_size)
            if self.command != "HEAD":
                self.wfile.write(file.read_bytes())
            return
        if method == "GET" and path in ("/manage", "/manage/"):
            self.send_response(302)
            self.send_header("Location", self.replay.portal.api_origin + "/manage/")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.replay.portal.handle(self, method, path, body):
            return
        digest = _body_digest(body) if body else ""
        if method == "GET" and path in ("/", ENTRY_PATH.rstrip("/"), CATALOG_PATH.rstrip("/")):
            self.send_response(302)
            self.send_header("Location", CATALOG_PATH if path.startswith(CATALOG_PATH.rstrip("/")) else ENTRY_PATH)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if method == "GET" and path in (CATALOG_PATH, f"{CATALOG_PATH}coverage.json", f"{CATALOG_PATH}observed.json"):
            self._send_catalog(path)
            return
        if method == "GET" and path.startswith(CAPTURE_PREFIX):
            self._send_capture(CAPTURE, path.removeprefix(CAPTURE_PREFIX))
            return
        if method == "GET" and path.startswith(FLOW_PREFIX):
            self._send_capture(FLOW_CAPTURE, path.removeprefix(FLOW_PREFIX))
            return

        candidates = self.replay.routes.get((method, path), [])
        if method == "GET" and not candidates and not path.endswith("/"):
            directory = self.replay.routes.get((method, f"{path}/"), [])
            if any(route["content_type"].startswith("text/html") for route in directory):
                location = address.path + "/" + (f"?{address.query}" if address.query else "")
                self.send_response(302)
                self.send_header("Location", location)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
        if not candidates and method == "GET" and path.startswith(ENTRY_PATH):
            if self.headers.get("Sec-Fetch-Mode") == "navigate" or "text/html" in self.headers.get("Accept", ""):
                candidates = self.replay.routes.get(("GET", ENTRY_PATH), [])
        snapshot = self.replay.ppt_snapshots.get((method, path, digest))
        if snapshot and PPT_SCRIPT.fullmatch(path):
            # The script's query string is a cache buster. Reopen the saved version.
            candidates = [route for route in candidates if route["file"] == snapshot] or candidates
        candidates = [route for route in candidates if route["query"] == address.query] or candidates
        candidates = [route for route in candidates if route["digest"] == digest] or candidates
        if not candidates:
            self.send_error(404, "Response was not captured")
            return

        full_response = next((route for route in candidates if route["file"] == snapshot), None)
        if full_response is None:
            full_response = next((route for route in candidates if route["segment"] is None), None)
        if full_response:
            self._send_file(DATA / "bodies" / full_response["file"], full_response["content_type"])
            return
        self._send_partial(candidates)

    def _studio_api(self, method: str, route: str, query: str, body: bytes) -> None:
        origins = {self.replay.origin, self.replay.origin.replace("127.0.0.1", "localhost")}
        if (self.headers.get("X-PPT-Portal") != "studio"
                or "http://" + self.headers.get("Host", "") not in origins
                or self.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}
                or self.headers.get("Origin", self.replay.origin) not in origins):
            self.send_error(403)
            return
        if not re.fullmatch(r"[a-z0-9_-]+(?:/[a-z0-9_-]+)*", route) or route.split("/")[0] not in {
            "avatar-studio", "projects", "jobs", "templates", "assets", "credits","skills",
        }:
            self.send_error(404)
            return
        started = False
        try:
            headers = self.replay.portal.api_auth()
            for name in ("Content-Type", "Idempotency-Key", "Range", "If-Range", "Last-Event-ID"):
                if value := self.headers.get(name):
                    headers[name] = value
            location = route + (f"?{query}" if query else "")
            with self.replay.portal.http.stream(method, location, headers=headers, content=body or None) as response:
                self.send_response(response.status_code)
                for name in ("Content-Type", "Content-Length", "Content-Encoding", "Content-Disposition", "Content-Range",
                             "Accept-Ranges", "Cache-Control"):
                    if value := response.headers.get(name):
                        self.send_header(name, value)
                if "content-length" not in response.headers:
                    self.send_header("Connection", "close")
                    self.close_connection = True
                self.end_headers()
                started = True
                for chunk in response.iter_raw():
                    if method != "HEAD":
                        self.wfile.write(chunk)
        except (httpx.HTTPError, FileNotFoundError) as exc:
            self.log_error("Local PPT service error: %s", type(exc).__name__)
            if started:
                self.close_connection = True
            else:
                self.send_error(502, "Local PPT service unavailable")
        except (BrokenPipeError, ConnectionResetError):
            self.close_connection = True

    def _send_catalog(self, path: str) -> None:
        if path.endswith("/observed.json"):
            if OBSERVED.is_file():
                self._send_file(OBSERVED, "application/json; charset=utf-8")
            else:
                self.send_error(404)
            return
        if path == CATALOG_PATH:
            content_type = "text/html"
            page = render_catalog(self.replay.coverage, ENTRY_PATH, self.replay.response_count,
                                  (CAPTURE / "index.html").is_file())
        else:
            content_type = "application/json"
            page = json.dumps(self.replay.coverage, ensure_ascii=False, indent=2)
        body = page.encode("utf-8")
        self._send_headers(200, f"{content_type}; charset=utf-8", len(body))
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_capture(self, root: Path, relative_path: str) -> None:
        relative_path = relative_path or "index.html"
        index_files = {"index.html", "evidence.json", "outline.txt"}
        if root == FLOW_CAPTURE:
            index_files.update({"outline.json", "outline-initial.json", "progress.json", "meeting-workflow.pdf"})
        if relative_path not in index_files and not re.fullmatch(r"pages/\d+/\d+\.html", relative_path):
            self.send_error(404)
            return
        path = root / relative_path
        if not path.is_file():
            self.send_error(404)
            return
        media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        content_type = media_type
        if media_type.startswith("text/") or media_type == "application/json":
            content_type += "; charset=utf-8"
        self._send_file(path, content_type)

    def _send_file(self, body_path: Path, content_type: str) -> None:
        media_type = content_type.split(";", 1)[0].lower()
        if media_type.startswith("text/") or any(kind in media_type for kind in ("json", "javascript", "xml")):
            body = self.replay.rewrite(body_path.read_bytes())
            path = urlsplit(self.path).path
            if media_type == "text/html" and path.startswith(ENTRY_PATH) and not path.startswith(ASSET_PATH):
                launcher = f'<script defer src="{STUDIO_PATH}portal-entry.js"></script>'.encode()
                body = body.replace(b"</body>", launcher + b"</body>", 1)
            if path == ASSET_PATH + "index-Cv6hRwE9.js":
                body = body.replace(b'await w.push({path:"/pptThemeStyle",query:{pptId:D}})',
                                    b'await window.startGordenOriginal(D)',1)
                body = body.replace('R.$t("pptGenSyllabus.selectTemplateAndGenerate",{defaultValue:"挑选模板并生成"})'.encode(),
                                    '"生成 PPT"'.encode(),1)
            if path in {"/api/train/ppt/theme/query", "/api/train/ppt/layout/query"}:
                decoded = self.replay.portal.template_response(path, json.loads(body))
                body = json.dumps(decoded, ensure_ascii=False).encode()
            if path == "/api/admin/public/setting/info":
                config = json.loads(body)
                settings = config.get("data") or {}
                if settings.get("appFunLimitSetting"):
                    limits = json.loads(settings["appFunLimitSetting"])
                    limits["majorPptPrice"] = {"singlePage": 1, "preDeductedImageModelCompute": 0,
                                               "preDeductedImageModelDiscount": 1}
                    settings["appFunLimitSetting"] = json.dumps(limits, ensure_ascii=False)
                    body = json.dumps(config, ensure_ascii=False).encode()
            self._send_headers(200, content_type, len(body))
            if self.command != "HEAD":
                self.wfile.write(body)
            return
        self._send_headers(200, content_type, body_path.stat().st_size)
        if self.command != "HEAD":
            with body_path.open("rb") as body:
                shutil.copyfileobj(body, self.wfile)

    def _send_partial(self, candidates: list[dict]) -> None:
        total = candidates[0]["segment"][2]
        header = self.headers.get("Range", "")
        match = REQUEST_RANGE.fullmatch(header)
        if match and any(match.groups()):
            first, last = match.groups()
            start = int(first) if first else max(0, total - int(last))
            end = min(int(last), total - 1) if first and last else total - 1
            for route in candidates:
                segment_start, segment_end, segment_total = route["segment"]
                if segment_total == total and segment_start <= start <= end <= segment_end:
                    length = end - start + 1
                    self._send_headers(206, route["content_type"], length, f"bytes {start}-{end}/{total}")
                    if self.command != "HEAD":
                        with (DATA / "bodies" / route["file"]).open("rb") as body:
                            body.seek(start - segment_start)
                            self.wfile.write(body.read(length))
                    return
        self._send_headers(416, "text/plain", 0, f"bytes */{total}")

    def _send_headers(self, status: int, content_type: str, length: int, content_range: str = "") -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        if urlsplit(self.path).path.startswith(ENTRY_PATH) and content_type.startswith("text/html"):
            # The saved client needs a session marker before it will request an outline.
            # This marker is valid only for the local portal and carries no API credentials.
            self.send_header("Set-Cookie", "auth-token=local-workspace; Path=/; SameSite=Strict")
        self.send_header("Content-Length", str(length))
        self.send_header("Content-Security-Policy", LOCAL_POLICY)
        if content_range:
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Range", content_range)
        self.end_headers()

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        self.log_message("%s %s %s", self.command, urlsplit(self.path).path, code)


def main() -> None:
    """Extract the HAR if needed and serve the captured content."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--extract", action="store_true", help="Rebuild the extracted response index.")
    parser.add_argument("--har", type=Path, action="append", default=[],
                        help="Add a HAR capture to the original recording. Repeat for multiple captures.")
    options = parser.parse_args()
    if options.har or options.extract or not (DATA / "index.json").exists():
        archives = list(dict.fromkeys(path.resolve() for path in [*reversed(options.har), ARCHIVE]))
        for archive in archives:
            if not archive.is_file():
                parser.error(f"HAR file not found: {archive}")
        _extract(archives)

    replay = _Replay(options.port)
    with ThreadingHTTPServer(("127.0.0.1", options.port), partial(_Handler, replay=replay)) as server:
        print(f"Serving {replay.origin}{ENTRY_PATH}", flush=True)
        print(f"Coverage: {replay.origin}{CATALOG_PATH}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
