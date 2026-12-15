"""Standalone zero-login HTML5 read-only share viewers for `/s/ppt/{token}` and `/s/video/{token}`."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Dict


_PLAYER = Path(__file__).with_name("interactive_player.js").read_text(encoding="utf-8")


def render_share_not_found_html(kind_label: str = "分享内容") -> str:
    safe_kind = html.escape(kind_label)
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{safe_kind}已关闭或不存在 · 云智课件</title>
<style>
  body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;font-family:"PingFang SC","Microsoft YaHei",sans-serif;background:linear-gradient(135deg,#eef2ff,#f8fafc,#f0f9ff);color:#0f172a;}}
  .card{{max-width:440px;padding:36px 32px;border-radius:20px;background:rgba(255,255,255,.9);border:1px solid rgba(148,163,184,.25);box-shadow:0 20px 50px rgba(79,70,229,.12);text-align:center;}}
  h1{{margin:0 0 12px;font-size:20px;}}
  p{{margin:0;font-size:14px;line-height:1.6;color:#475569;}}
</style>
</head>
<body>
  <div class="card">
    <h1>{safe_kind}暂不可访问</h1>
    <p>该只读外链已被作者关闭、重置，或链接地址无效。请联系分享方重新开启权限。</p>
  </div>
</body>
</html>"""


def render_public_ppt_share_html(payload: Dict[str, Any]) -> str:
    title = html.escape(str(payload.get("title") or "云智课件 · 只读互动演播"))
    data_json = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{title} · 只读互动演播 · 云智课件</title>
<style>
  :root{{--bg:#0b1020;--panel:rgba(15,23,42,.78);--border:rgba(148,163,184,.2);--accent:#6366f1;--accent2:#38bdf8;--text:#f8fafc;--muted:#94a3b8;}}
  *{{box-sizing:border-box;user-select:none;-webkit-user-select:none;}}
  body{{margin:0;min-height:100vh;background:radial-gradient(circle at 18% 12%,rgba(99,102,241,.28),transparent 42%),radial-gradient(circle at 82% 88%,rgba(56,189,248,.22),transparent 45%),var(--bg);color:var(--text);font-family:"PingFang SC","Microsoft YaHei",system-ui,sans-serif;display:flex;flex-direction:column;}}
  .topbar{{height:58px;padding:0 22px;display:flex;align-items:center;justify-content:space-between;background:rgba(15,23,42,.72);backdrop-filter:blur(14px);border-bottom:1px solid var(--border);}}
  .brand{{display:flex;align-items:center;gap:10px;font-weight:600;font-size:15px;}}
  .pill{{font-size:11px;padding:2px 9px;border-radius:999px;background:rgba(99,102,241,.24);color:#c7d2fe;border:1px solid rgba(129,140,248,.35);}}
  .controls{{display:flex;align-items:center;gap:8px;}}
  button{{border:1px solid rgba(148,163,184,.28);background:rgba(30,41,59,.8);color:var(--text);padding:7px 14px;border-radius:10px;font-size:13px;cursor:pointer;transition:all .16s ease;}}
  button:hover{{border-color:#818cf8;background:rgba(51,65,85,.92);}}
  button.primary{{background:linear-gradient(135deg,#6366f1,#3b82f6);border-color:transparent;font-weight:600;}}
  button:disabled{{opacity:.4;cursor:not-allowed;}}
  .workspace{{flex:1;display:grid;grid-template-columns:1fr 310px;gap:18px;padding:18px 22px;max-width:1560px;width:100%;margin:0 auto;}}
  @media (max-width:1024px){{.workspace{{grid-template-columns:1fr;}}}}
  .stage-wrap{{display:flex;flex-direction:column;gap:12px;min-width:0;}}
  .stage{{position:relative;width:100%;aspect-ratio:16/9;background:#0f172a;border-radius:18px;overflow:hidden;border:1px solid rgba(148,163,184,.24);box-shadow:0 24px 60px rgba(2,6,23,.55);}}
  .slide-frame{{width:1280px;height:720px;transform-origin:top left;border:0;display:block;pointer-events:none;background:#fff;}}
  .slide-img{{width:100%;height:100%;object-fit:contain;display:block;-webkit-user-drag:none;}}
  .wm-overlay{{position:absolute;inset:0;pointer-events:none;z-index:12;background-repeat:repeat;}}
  .pointer-layer{{position:absolute;inset:0;pointer-events:none;z-index:15;overflow:hidden;}}
  .pointer-node{{position:absolute;left:0;top:0;transform:translate(-999px,-999px);transition:transform .48s cubic-bezier(.22,1,.36,1);filter:drop-shadow(0 6px 12px rgba(15,23,42,.55));}}
  .caption-bar{{padding:12px 16px;border-radius:14px;background:var(--panel);border:1px solid var(--border);font-size:14px;line-height:1.65;color:#e2e8f0;min-height:54px;}}
  .sidebar{{background:var(--panel);border:1px solid var(--border);border-radius:18px;padding:14px;display:flex;flex-direction:column;gap:10px;max-height:calc(100vh - 96px);overflow:hidden;}}
  .sidebar h3{{margin:0;font-size:13px;color:var(--muted);font-weight:600;}}
  .thumb-list{{overflow-y:auto;display:flex;flex-direction:column;gap:8px;padding-right:4px;}}
  .thumb{{text-align:left;padding:10px 12px;border-radius:12px;background:rgba(30,41,59,.55);border:1px solid transparent;display:flex;gap:10px;align-items:flex-start;}}
  .thumb.active{{background:rgba(99,102,241,.24);border-color:#818cf8;}}
  .thumb-idx{{font-size:11px;font-weight:700;padding:2px 7px;border-radius:6px;background:rgba(148,163,184,.18);color:#cbd5e1;flex-shrink:0;}}
  #playback{{display:flex;align-items:center;gap:12px;font-size:13px;color:#cbd5e1;}}
  #progress{{flex:1;min-width:0;height:7px;accent-color:#818cf8;}}
  .thumb-list{{position:relative;}}
  .topbar{{height:auto;min-height:58px;gap:10px;padding-block:10px;flex-wrap:wrap;}}
  .brand,.controls{{flex-wrap:wrap;max-width:100%;}}
  .brand,.caption-bar,.thumb-title{{overflow-wrap:anywhere;}}
  button:focus-visible{{outline:2px solid #a5b4fc;outline-offset:-3px;}}
  @media(max-width:1024px){{.workspace{{grid-template-columns:minmax(0,1fr);}}}}
  @media(max-width:600px){{
    .pill{{display:none;}}
    .topbar,.workspace{{padding:12px;}}
    .controls{{gap:5px;}}
    .controls button{{padding:6px 8px;min-height:40px;}}
    #pageCounter{{min-width:42px!important;}}
    .pointer-node svg{{width:26px;height:26px;}}
  }}
  @media(prefers-reduced-motion:reduce){{.pointer-node,button{{transition:none;}}}}
  .thumb-title{{font-size:13px;font-weight:500;color:#f1f5f9;line-height:1.4;}}
</style>
</head>
<body oncontextmenu="return false">
  <header class="topbar">
    <div class="brand">
      <span>{title}</span>
      <span class="pill">互动课件 · 只读</span>
    </div>
    <div class="controls">
      <button id="btnPrev">上一页</button>
      <span id="pageCounter" style="font-size:13px;color:#cbd5e1;min-width:60px;text-align:center;">1 / 1</span>
      <button id="btnNext">下一页</button>
      <button id="btnPlay" class="primary">播放讲解</button>
    </div>
  </header>
  <main class="workspace">
    <section class="stage-wrap">
      <div class="stage" id="stage">
        <div id="slideMount" style="width:100%;height:100%;"></div>
        <div class="wm-overlay" id="wmOverlay"></div>
        <div class="pointer-layer" id="pointerLayer">
          <div class="pointer-node" id="pointerNode"></div>
        </div>
      </div>
      <div id="playback"><span id="audioStatus" role="status"></span>
        <progress aria-label="本页播放进度" id="progress" value="0" max="1"></progress>
      </div>
      <div class="caption-bar" id="captionBar">正在加载讲解词…</div>
    </section>
    <aside class="sidebar">
      <h3>目录导览（点击切换）</h3>
      <div class="thumb-list" id="thumbList"></div>
    </aside>
  </main>
  <script>
    const DATA = {data_json};
    {_PLAYER}
  </script>
</body>
</html>"""


def render_public_video_share_html(
    *,
    title: str,
    stream_url: str,
    watermark_enabled: bool,
    watermark_text: str,
) -> str:
    safe_title = html.escape(title or "云智课件 · 只读讲解视频")
    safe_stream = html.escape(stream_url, quote=True)
    badge = f"已启用「{html.escape(watermark_text)}」品牌水印保护" if watermark_enabled else "只读在线播放"
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>{safe_title} · 只读视频分享 · 云智课件</title>
<style>
  *{{box-sizing:border-box;user-select:none;-webkit-user-select:none;}}
  body{{margin:0;min-height:100vh;background:radial-gradient(circle at 20% 10%,rgba(99,102,241,.28),transparent 42%),#080d1a;color:#f8fafc;font-family:"PingFang SC","Microsoft YaHei",sans-serif;display:flex;flex-direction:column;align-items:center;justify-content:center;padding:24px;}}
  .shell{{width:min(1120px,100%);display:flex;flex-direction:column;gap:14px;}}
  .head{{display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:10px;}}
  h1{{margin:0;font-size:20px;font-weight:600;}}
  .badge{{font-size:12px;padding:4px 12px;border-radius:999px;background:rgba(99,102,241,.24);border:1px solid rgba(129,140,248,.35);color:#c7d2fe;}}
  .player-box{{position:relative;border-radius:18px;overflow:hidden;background:#000;border:1px solid rgba(148,163,184,.24);box-shadow:0 28px 65px rgba(2,6,23,.65);aspect-ratio:16/9;}}
  video{{width:100%;height:100%;display:block;background:#000;}}
  .foot{{font-size:12px;color:#94a3b8;text-align:center;}}
</style>
</head>
<body oncontextmenu="return false">
  <div class="shell">
    <div class="head">
      <h1>{safe_title}</h1>
      <span class="badge">{badge}</span>
    </div>
    <div class="player-box">
      <video src="{safe_stream}" controls controlsList="nodownload noplaybackrate" disablePictureInPicture playsinline preload="metadata"></video>
    </div>
    <div class="foot">云智课件 · 作者撤回分享后，链接将失效。</div>
  </div>
</body>
</html>"""
