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

from replay_catalog import entry_module, inspect_routes, render_catalog


WORKSPACE = Path(__file__).resolve().parent
ARCHIVE = WORKSPACE / "kejian365.com.har"
DATA = WORKSPACE / "replay-data"
CAPTURE = WORKSPACE / "ppt-capture"
PRIMARY_HOST = "kejian365.com"
ENTRY_PATH = "/tdh-portal/"
ASSET_PATH = f"{ENTRY_PATH}assets/"
EXTERNAL_PREFIX = "/_har/"
CAPTURE_PREFIX = "/ppt-capture/"
CATALOG_PATH = "/replay/"
CONTENT_RANGE = re.compile(r"bytes (\d+)-(\d+)/(\d+)")
REQUEST_RANGE = re.compile(r"bytes=(\d*)-(\d*)")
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
        self.response_count = len(index["routes"])
        self.coverage = self._inspect_catalog()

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
        return coverage

    def rewrite(self, body: bytes) -> bytes:
        def rewrite_origin(match: re.Match[str]) -> str:
            return self.origin + _local_path(match[1].lower(), "")

        try:
            return self.external_urls.sub(rewrite_origin, body.decode("utf-8")).encode("utf-8")
        except UnicodeDecodeError:
            return body


class _Handler(BaseHTTPRequestHandler):
    def __init__(self, *args, replay: _Replay, **kwargs) -> None:
        self.replay = replay
        super().__init__(*args, **kwargs)

    def do_GET(self) -> None:
        self._serve("GET")

    def do_HEAD(self) -> None:
        self._serve("GET")

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 <= length <= 32 * 1024 * 1024:
            self.send_error(413)
            return
        body = self.rfile.read(length)
        self._serve("POST", _body_digest(body) if body else "")

    def _serve(self, method: str, digest: str = "") -> None:
        address = urlsplit(self.path)
        path = unquote(address.path)
        if method == "GET" and path in ("/", ENTRY_PATH.rstrip("/"), CATALOG_PATH.rstrip("/")):
            self.send_response(302)
            self.send_header("Location", CATALOG_PATH if path.startswith(CATALOG_PATH.rstrip("/")) else ENTRY_PATH)
            self.end_headers()
            return
        if method == "GET" and path in (CATALOG_PATH, f"{CATALOG_PATH}coverage.json"):
            self._send_catalog(path)
            return
        if method == "GET" and path.startswith(CAPTURE_PREFIX):
            self._send_capture(path.removeprefix(CAPTURE_PREFIX))
            return

        candidates = self.replay.routes.get((method, path), [])
        if not candidates and method == "GET" and path.startswith(ENTRY_PATH):
            if self.headers.get("Sec-Fetch-Mode") == "navigate" or "text/html" in self.headers.get("Accept", ""):
                candidates = self.replay.routes.get(("GET", ENTRY_PATH), [])
        candidates = [route for route in candidates if route["query"] == address.query] or candidates
        candidates = [route for route in candidates if route["digest"] == digest] or candidates
        if not candidates:
            self.send_error(404, "Response was not captured")
            return

        full_response = next((route for route in candidates if route["segment"] is None), None)
        if full_response:
            self._send_file(DATA / "bodies" / full_response["file"], full_response["content_type"])
            return
        self._send_partial(candidates)

    def _send_catalog(self, path: str) -> None:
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

    def _send_capture(self, relative_path: str) -> None:
        relative_path = relative_path or "index.html"
        index_files = {"index.html", "evidence.json", "outline.txt"}
        if relative_path not in index_files and not re.fullmatch(r"pages/\d+/\d+\.html", relative_path):
            self.send_error(404)
            return
        path = CAPTURE / relative_path
        if not path.is_file():
            self.send_error(404)
            return
        media_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        self._send_file(path, f"{media_type}; charset=utf-8")

    def _send_file(self, body_path: Path, content_type: str) -> None:
        media_type = content_type.split(";", 1)[0].lower()
        if media_type.startswith("text/") or any(kind in media_type for kind in ("json", "javascript", "xml")):
            body = self.replay.rewrite(body_path.read_bytes())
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
