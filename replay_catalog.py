"""Index captured portal routes and compare their declared frontend dependencies."""

from __future__ import annotations

import html
import json
import re


MODULE_ENTRY = re.compile(r'''src=["'](?:\./|/tdh-portal/)assets/([^"']+\.js)["']''')
VITE_DEPENDENCIES = re.compile(r'\bm\.f=(\["\./[^\n]*?\])\)\)')
VITE_ROUTES = re.compile(
    r'path:"(/[^"\n]+)",(?:(?!component:|path:"|\},\{(?:path|name):)[^\n]){0,650}?'
    r'component:\(\)=>[\w$]+\(\(\)=>import\("\./([^"\n]+)"\),__vite__mapDeps\(\[([\d,]+)\]\)'
)
FEATURE_NAMES = {
    "/workspaceperson": "创作空间首页",
    "/workspacevthird": "AI一键成片",
    "/pptGenerateHomeNext": "PPT制作首页",
    "/pptGenSyllabus": "PPT大纲",
    "/pptThemeStyle": "PPT主题",
    "/pptGenView": "PPT逐页编辑",
    "/myWorks": "我的作品",
    "/myDrafts": "我的草稿",
    "/videoTemplates": "视频模板",
    "/humanMoreList": "数字人专区",
    "/aiVideo": "AI视频",
    "/createSpace": "创作编辑器",
    "/customized": "我的定制",
    "/questionSpace": "试题空间",
    "/enterpriseTrain": "智能培训",
    "/knowledgeHome": "知识库",
    "/helpCenter": "帮助中心",
}


def entry_module(entry_html: bytes) -> str | None:
    """Return the main frontend bundle referenced in the captured portal HTML."""
    match = MODULE_ENTRY.search(entry_html.decode("utf-8", errors="replace"))
    return match[1] if match else None


def inspect_routes(bundle: bytes, captured: set[str]) -> dict:
    """Read route declarations and their Vite preload manifests from the bundle."""
    source = bundle.decode("utf-8", errors="replace")
    match = VITE_DEPENDENCIES.search(source)
    dependencies = [name.removeprefix("./") for name in json.loads(match[1])] if match else []
    routes = {}
    if dependencies:
        for path, module, indexes in VITE_ROUTES.findall(source):
            asset_indexes = [int(index) for index in indexes.split(",")]
            if max(asset_indexes) >= len(dependencies):
                continue
            expected = {module, *(dependencies[index] for index in asset_indexes)}
            routes[path] = {
                "path": path,
                "title": FEATURE_NAMES.get(path, path),
                "entry_module": module,
                "dependencies": len(expected),
                "missing": sorted(expected - captured),
            }

    manifest = set(dependencies)
    return {
        "declared_chunks": len(manifest),
        "captured_chunks": len(manifest & captured),
        "missing_chunks": sorted(manifest - captured),
        "routes": sorted(routes.values(), key=lambda route: route["path"]),
    }


def render_catalog(coverage: dict, entry_path: str, response_count: int, has_ppt: bool) -> str:
    """Build a local index of portal routes and the recorded PPT preview."""
    rows = []
    routes = {route["path"]: route for route in coverage["routes"]}
    featured = [routes[path] for path in FEATURE_NAMES if path in routes]
    rest = [route for path, route in routes.items() if path not in FEATURE_NAMES]
    for route in featured + rest:
        title = html.escape(route["title"])
        name = html.escape(route["path"], quote=True)
        module = html.escape(route["entry_module"])
        missing = route["missing"]
        if missing:
            state = f"缺少 {len(missing)} 个文件"
        else:
            state = f'<a href="{entry_path}#{name}">尝试回放</a>' if ":" not in name else "需要页面参数"
        rows.append(f"<tr><th scope=\"row\">{title}</th><td><code>{name}</code></td>"
                    f"<td><code>{module}</code></td><td>{state}</td></tr>")

    count = len(routes)
    complete = sum(not route["missing"] for route in routes.values())
    ppt = '<li><a href="/ppt-capture/">PPT成片、模板与大纲</a></li>' if has_ppt else ""
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>课件帮本地回放</title><style>'
        'body{font:16px/1.6 system-ui,sans-serif;max-width:75rem;margin:2rem auto;padding:0 1.5rem}'
        '.table{overflow-x:auto}table{border-collapse:collapse;width:100%}'
        'th,td{border-bottom:1px solid #ccc;padding:.45rem;text-align:left}code{overflow-wrap:anywhere}'
        '</style></head><body><h1>课件帮本地回放</h1>'
        f'<ul><li><a href="{entry_path}">打开录制的创作空间</a></li>{ppt}'
        '<li><a href="coverage.json">完整路由与缺失文件清单</a></li></ul>'
        f'<p>已载入 {response_count} 条响应。识别到 {count} 个路由，{complete} 个路由的声明依赖已齐。'
        '功能数据来自录制，部分页面还需要作品参数或接口响应。</p>'
        '<div class="table"><table><thead><tr><th scope="col">入口</th><th scope="col">路由</th>'
        '<th scope="col">前端模块</th><th scope="col">依赖与回放</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div></body></html>"
    )
