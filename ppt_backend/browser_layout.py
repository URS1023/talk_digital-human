"""Measure a self-contained slide with Chromium's actual fonts and line wrapping."""

from __future__ import annotations

import atexit
from concurrent.futures import Future
from contextlib import ExitStack, suppress
from queue import Empty, Queue
from threading import Lock, Thread


class BrowserUnavailable(RuntimeError):
    """The renderer could not run. Callers may use the legacy layout engine."""


# Only the generated document and embedded assets may be loaded. In particular,
# an uploaded HTML snippet must never cause a request from the backend machine.
_DOCUMENT = "https://slide.invalid/"
_CSP = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; base-uri 'none'; form-action 'none'"

_MEASURE = r"""
async () => {
    await document.fonts.ready;
    const root = document.querySelector('#slide');
    if (!root) throw new Error('缺少 #slide 画布');
    const frame = root.getBoundingClientRect();
    const boxes = Object.create(null);
    const issues = [];
    const rows = [];
    const add = (code, element, message) => issues.push({code, element, message});
    const scrolls = node => {
        const style = getComputedStyle(node);
        const axes = /^(auto|scroll)$/;
        return (axes.test(style.overflowX) && node.scrollWidth > node.clientWidth + 1) ||
               (axes.test(style.overflowY) && node.scrollHeight > node.clientHeight + 1);
    };
    if (scrolls(root)) add('page_overflow', 'slide', '画布出现滚动条');
    for (const svg of root.querySelectorAll('svg')) {
        if (scrolls(svg)) {
            add('svg_overflow', svg.closest('[data-node]')?.dataset.node || 'slide', 'SVG 出现滚动条');
        }
    }
    for (const node of root.querySelectorAll('[data-node]')) {
        const {node: id, kind} = node.dataset;
        if (!id || Object.hasOwn(boxes, id)) throw new Error('页面元素标识为空或重复');
        const rect = node.getBoundingClientRect();
        const font = parseFloat(getComputedStyle(node).fontSize);
        const lines = [];
        boxes[id] = {x: rect.x - frame.x, y: rect.y - frame.y, w: rect.width, h: rect.height, font, lines};
        if (!node.checkVisibility({checkOpacity: true, checkVisibilityCSS: true})) continue;
        if (node.matches('img[src]') && !node.naturalWidth) add('missing_image', id, '图片未加载');
        if (kind !== 'text' || !node.textContent) continue;
        if (/[\uFFFD\uE000-\uF8FF\u{F0000}-\u{FFFFD}\u{100000}-\u{10FFFD}]/u.test(node.textContent)) {
            add('missing_icon_glyph', id, '文字中有缺失的图标或替代字符');
        }
        if (/\$\$|\\[(\[]|\\(?:frac|sqrt|begin)\b/.test(node.textContent)) {
            add('formula_unrendered', id, '文字中存在未排版的公式');
        }

        // A Range follows CSS wrapping, CJK punctuation rules and fallback fonts.
        // Iterate by code point but keep UTF-16 offsets for the DOM.
        const range = document.createRange();
        const limits = {left: rect.left, right: rect.right, top: rect.top, bottom: rect.bottom};
        for (let parent = node.parentElement; parent && parent !== root; parent = parent.parentElement) {
            const style = getComputedStyle(parent);
            const bounds = parent.getBoundingClientRect();
            if (style.overflowX !== 'visible') {
                limits.left = Math.max(limits.left, bounds.left);
                limits.right = Math.min(limits.right, bounds.right);
            }
            if (style.overflowY !== 'visible') {
                limits.top = Math.max(limits.top, bounds.top);
                limits.bottom = Math.min(limits.bottom, bounds.bottom);
            }
        }
        let offset = 0, line = '', lineTop = null, ink = null;
        let outside = false, clipped = false;
        const finishLine = () => {
            lines.push(line);
            if (ink) {
                rows.push(ink);
                outside ||= ink.left < frame.left - 1 || ink.top < frame.top - 1 ||
                            ink.right > frame.right + 1 || ink.bottom > frame.bottom + 1;
                clipped ||= ink.left < limits.left - 1 || ink.right > limits.right + 1 ||
                           ink.top < limits.top - 1 || ink.bottom > limits.bottom + 1;
            }
            lineTop = null;
            line = '';
            ink = null;
        };
        const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
        for (let part = walker.nextNode(); part; part = walker.nextNode()) {
            offset = 0;
            for (const char of part.data) {
                const start = offset;
                offset += char.length;
                if (char === '\n') {
                    finishLine();
                    continue;
                }
                range.setStart(part, start);
                range.setEnd(part, offset);
                const glyph = range.getBoundingClientRect();
                if (glyph.height && lineTop !== null && Math.abs(glyph.top - lineTop) > font * 0.55) {
                    finishLine();
                }
                line += char;
                if (glyph.height) lineTop ??= glyph.top;
                if (!char.trim() || !glyph.width) continue;
                // Range includes font ascent/descent padding (e.g. a 42px CJK font
                // can yield a 55px selection). Test the em box for visual collisions.
                const padding = Math.max(0, (glyph.height - font) / 2);
                const top = glyph.top + padding, bottom = glyph.bottom - padding;
                if (!ink) {
                    ink = {id, left: glyph.left, top, right: glyph.right, bottom};
                } else {
                    ink.left = Math.min(ink.left, glyph.left);
                    ink.top = Math.min(ink.top, top);
                    ink.right = Math.max(ink.right, glyph.right);
                    ink.bottom = Math.max(ink.bottom, bottom);
                }
            }
        }
        finishLine();
        if (outside) add('outside_page', id, '文字超出页面边界');
        if (clipped || scrolls(node)) add('text_overflow', id, '文字超出排版区域');
    }
    // Intersect visible text rows, not whole layout boxes. Panels and photographs
    // can intentionally sit underneath text or extend beyond a clipping mask.
    const reported = new Set();
    for (let i = 0; i < rows.length; i++) {
        const a = rows[i];
        for (let j = 0; j < i; j++) {
            const b = rows[j];
            if (a.id === b.id || Math.min(a.right,b.right) - Math.max(a.left,b.left) <= 1 ||
                Math.min(a.bottom,b.bottom) - Math.max(a.top,b.top) <= 1) continue;
            const pair = JSON.stringify([a.id, b.id]);
            if (reported.has(pair)) continue;
            reported.add(pair);
            add('text_overlap', a.id, '文字与 ' + b.id + ' 重叠');
        }
    }
    return {boxes, issues};
}
"""


def _launch(stack: ExitStack):
    from playwright.sync_api import Error, sync_playwright

    runtime = stack.enter_context(sync_playwright())
    for channel in (None, "chrome", "msedge"):
        try:
            browser = runtime.chromium.launch(channel=channel, headless=True, timeout=10000)
        except Error:
            continue
        stack.callback(browser.close)
        return browser
    raise BrowserUnavailable("未找到可用的 Chromium、Chrome 或 Edge。")


def _measure(browser, html, width, height, screenshot):
    with browser.new_context(
        viewport={"width": width, "height": height},
        java_script_enabled=False,
        service_workers="block",
        offline=True,
        reduced_motion="reduce",
    ) as context:
        def serve(route):
            if route.request.url == _DOCUMENT and route.request.is_navigation_request():
                route.fulfill(body=html, content_type="text/html; charset=utf-8",
                              headers={"Content-Security-Policy": _CSP})
            else:
                route.abort()

        context.route("**/*", serve)
        page = context.new_page()
        page.set_default_timeout(6000)
        page.goto(_DOCUMENT)
        result = page.evaluate(_MEASURE)
        result["png"] = page.locator("#slide").screenshot(animations="disabled") if screenshot else None
        return result


# Playwright's sync objects are thread-affine. Serialize short measurements on
# their own thread while the page authors continue working independently.
_requests = Queue()
_lock = Lock()
_worker: Thread | None = None


def _render_loop():
    browser = None
    with ExitStack() as stack:
        while True:
            try:
                request = _requests.get(timeout=30 if browser else None)
            except Empty:
                with suppress(Exception):
                    stack.close()
                browser = None
                continue
            if request is None:
                return
            future, args = request
            try:
                if browser is None:
                    browser = _launch(stack)
                future.set_result(_measure(browser, *args))
            except Exception as error:
                future.set_exception(BrowserUnavailable(f"浏览器排版失败，{error}"))
                with suppress(Exception):
                    stack.close()
                browser = None


def _shutdown():
    if _worker is not None and _worker.is_alive():
        _requests.put(None)
        _worker.join(timeout=5)


atexit.register(_shutdown)


def measure_page(html: str, width: int, height: int, *, screenshot: bool = False) -> dict:
    """Return slide-relative CSS pixel boxes, wrapped lines, QA findings and optional PNG."""
    global _worker
    result = Future()
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = Thread(target=_render_loop, name="slide-layout", daemon=True)
            _worker.start()
        _requests.put((result, (html, width, height, screenshot)))
    return result.result()
