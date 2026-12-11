"""Index captured portal routes and compare their declared frontend dependencies."""

from __future__ import annotations

import html
import json
import re


MODULE_ENTRY = re.compile(r'''src=["'](?:\./|/tdh-portal/)assets/([^"']+\.js)["']''')
VITE_DEPENDENCIES = re.compile(r'\bm\.f=(\["\./[^\n]*?\])\)\)')
VITE_ROUTES = re.compile(
    r'path:"(/[^"\n]+)",(?:(?!component:|path:"|\},\{(?:path|name):)[^\n]){0,650}?'
    r'component:\(\)=>[\w$]+\(\(\)=>import\("\./([^"\n]+)"\),'
    r'(?:__vite__mapDeps\(\[([\d,]+)\]\)|\[\])'
)
FEATURE_NAMES = {
    "/workspaceperson": "创作空间首页",
    "/aiVideo": "AI一键成片",
    "/pptGenSyllabus": "PPT制作",
    "/pptGenerateHomeNext": "我的PPT",
    "/pptThemeStyle": "PPT主题",
    "/pptGenView": "PPT逐页编辑",
    "/myWorks": "我的作品",
    "/myDrafts": "我的草稿",
    "/videoTemplates": "视频模板",
    "/humanMoreList": "数字人专区",
    "/createSpace": "我的视频",
    "/pcVirtualHumanCreateV3/:creationId?/:courseId?/:sectionId?": "PPT／文档转视频",
    "/videoCustom": "视频定制",
    "/aiEdustudio": "AI互动课",
    "/customized": "我的定制",
    "/questionSpace": "我的试题",
    "/enterpriseTrain": "智能培训",
    "/fileManager": "我的知识库",
    "/helpCenter": "教程中心",
    "/inviteGift": "邀请有礼",
}
FEATURE_TARGETS = {
    "/pptGenSyllabus": "/pptGenSyllabus?source=ppt&type=theme",
    "/pcVirtualHumanCreateV3/:creationId?/:courseId?/:sectionId?": "/pcVirtualHumanCreateV3?type=ppt&autoUploadPPT=1",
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
            asset_indexes = [int(index) for index in indexes.split(",")] if indexes else []
            if asset_indexes and max(asset_indexes) >= len(dependencies):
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
            target = html.escape(FEATURE_TARGETS.get(route["path"], route["path"]), quote=True)
            state = f'<a href="{entry_path}#{target}">尝试回放</a>' if ":" not in target else "需要页面参数"
        rows.append(f"<tr><th scope=\"row\">{title}</th><td><code>{name}</code></td>"
                    f"<td><code>{module}</code></td><td>{state}</td></tr>")

    count = len(routes)
    complete = sum(not route["missing"] for route in routes.values())
    ppt = '<li><a href="/ppt-capture/">PPT成片、模板与大纲</a></li>' if has_ppt else ""
    flow = '<li><a href="/ppt-flow/">五页PPT实跑与导出样稿</a></li>' if coverage.get("ppt_flow") else ""
    portals = "".join(f'<li><a href="{path}">{title}</a></li>' for path, title in coverage.get("portals", {}).items())
    observed = '<li><a href="observed.json">实点功能与页面采集记录</a></li>' if coverage.get("observed") else ""
    return (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        '<title>课件帮本地回放</title><style>'
        'body{font:16px/1.6 system-ui,sans-serif;max-width:75rem;margin:2rem auto;padding:0 1.5rem}'
        '.table{overflow-x:auto}table{border-collapse:collapse;width:100%}'
        'th,td{border-bottom:1px solid #ccc;padding:.45rem;text-align:left}code{overflow-wrap:anywhere}'
        '</style></head><body><h1>课件帮本地回放</h1>'
        f'<ul><li><a href="{entry_path}">打开录制的创作空间</a></li>{portals}{ppt}{flow}'
        f'{observed}<li><a href="coverage.json">完整路由与缺失文件清单</a></li></ul>'
        f'<p>已载入 {response_count} 条响应。识别到 {count} 个路由，{complete} 个路由的声明依赖已齐。'
        '功能数据来自录制，部分页面还需要作品参数或接口响应。</p>'
        '<div class="table"><table><thead><tr><th scope="col">入口</th><th scope="col">路由</th>'
        '<th scope="col">前端模块</th><th scope="col">依赖与回放</th></tr></thead>'
        f"<tbody>{''.join(rows)}</tbody></table></div></body></html>"
    )
