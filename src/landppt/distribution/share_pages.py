"""Standalone zero-login HTML5 read-only share viewers for `/s/ppt/{token}` and `/s/video/{token}`."""

from __future__ import annotations

import html
import json
from typing import Any, Dict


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
    data_json = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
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
  .slide-frame{{width:100%;height:100%;border:0;display:block;pointer-events:none;background:#fff;}}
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
  .thumb-title{{font-size:13px;font-weight:500;color:#f1f5f9;line-height:1.4;}}
</style>
</head>
<body oncontextmenu="return false">
  <header class="topbar">
    <div class="brand">
      <span>{title}</span>
      <span class="pill">只读互动课件 · 禁止下载源文件</span>
    </div>
    <div class="controls">
      <button id="btnPrev">上一页</button>
      <span id="pageCounter" style="font-size:13px;color:#cbd5e1;min-width:60px;text-align:center;">1 / 1</span>
      <button id="btnNext">下一页</button>
      <button id="btnPlay" class="primary">自动演播（含指针）</button>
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
      <div class="caption-bar" id="captionBar">正在加载讲解词…</div>
    </section>
    <aside class="sidebar">
      <h3>目录导览（点击切换）</h3>
      <div class="thumb-list" id="thumbList"></div>
    </aside>
  </main>
  <script>
    const DATA = {data_json};
    const slides = Array.isArray(DATA.slides) ? DATA.slides : [];
    let current = 0;
    let playing = false;
    let pointerTimers = [];

    const stage = document.getElementById('stage');
    const slideMount = document.getElementById('slideMount');
    const wmOverlay = document.getElementById('wmOverlay');
    const pointerNode = document.getElementById('pointerNode');
    const captionBar = document.getElementById('captionBar');
    const pageCounter = document.getElementById('pageCounter');
    const thumbList = document.getElementById('thumbList');
    const btnPrev = document.getElementById('btnPrev');
    const btnNext = document.getElementById('btnNext');
    const btnPlay = document.getElementById('btnPlay');

    if (DATA.watermark && DATA.watermark.enabled && DATA.watermark.preview_url) {{
      wmOverlay.style.backgroundImage = `url("${{DATA.watermark.preview_url}}")`;
      wmOverlay.style.backgroundSize = '100% 100%';
    }}

    function buildPointerSvg(shape) {{
      if (shape === 'arrow') {{
        return '<svg width="36" height="42" viewBox="0 0 24 28"><polygon points="1,1 21,9 13,14 8,25" fill="#ffffff" stroke="#0f172a" stroke-width="2.2" stroke-linejoin="round"/></svg>';
      }}
      if (shape === 'dot') {{
        return '<svg width="30" height="30" viewBox="0 0 30 30"><circle cx="15" cy="15" r="10" fill="#f43f5e" fill-opacity="0.88" stroke="#ffffff" stroke-width="3"/></svg>';
      }}
      return '<svg width="42" height="42" viewBox="0 0 32 32"><path d="M5 2 L14 19 L10 21 L4 22 L11 28 L20 28 L26 23 L29 15 L23 4 L20 5 L23 11 L18 5 L15 6 L18 12 L12 6 L9 7 L14 15 L7 2 Z" fill="#ffffff" stroke="#0f172a" stroke-width="2" stroke-linejoin="round"/></svg>';
    }}
    pointerNode.innerHTML = buildPointerSvg(DATA.pointer_shape || 'hand');

    function clearPointerTimers() {{
      pointerTimers.forEach(t => clearTimeout(t));
      pointerTimers = [];
    }}

    function movePointer(nx, ny) {{
      if (!DATA.pointer_enabled) {{
        pointerNode.style.display = 'none';
        return;
      }}
      pointerNode.style.display = 'block';
      const rect = stage.getBoundingClientRect();
      const px = Math.round(rect.width * nx);
      const py = Math.round(rect.height * ny);
      pointerNode.style.transform = `translate(${{px}}px, ${{py}}px)`;
    }}

    function runPointerTrack(slide, autoAdvance) {{
      clearPointerTimers();
      const acts = Array.isArray(slide.actions) && slide.actions.length ? slide.actions : [{{start:0,x:0.25,y:0.28}},{{start:0.45,x:0.55,y:0.52}}];
      const slideMs = Math.max(3600, Math.min(9000, ((slide.script || '').length || 24) * 180));
      acts.forEach(act => {{
        const delay = Math.round((act.start || 0) * slideMs);
        pointerTimers.push(setTimeout(() => movePointer(act.x, act.y), delay));
      }});
      if (autoAdvance) {{
        pointerTimers.push(setTimeout(() => {{
          if (!playing) return;
          if (current < slides.length - 1) {{
            go(current + 1, true);
          }} else {{
            playing = false;
            btnPlay.textContent = '自动演播（含指针）';
          }}
        }}, slideMs));
      }}
    }}

    function renderThumbs() {{
      thumbList.innerHTML = '';
      slides.forEach((sl, idx) => {{
        const btn = document.createElement('button');
        btn.className = 'thumb' + (idx === current ? ' active' : '');
        btn.innerHTML = `<span class="thumb-idx">P${{idx + 1}}</span><span class="thumb-title">${{(sl.title || ('第 ' + (idx + 1) + ' 页')).replace(/</g, '&lt;')}}</span>`;
        btn.onclick = () => {{ playing = false; btnPlay.textContent = '自动演播（含指针）'; go(idx, false); }};
        thumbList.appendChild(btn);
      }});
    }}

    function go(index, autoAdvance) {{
      if (!slides.length) return;
      current = Math.max(0, Math.min(slides.length - 1, index));
      const sl = slides[current];
      pageCounter.textContent = `${{current + 1}} / ${{slides.length}}`;
      btnPrev.disabled = current === 0;
      btnNext.disabled = current === slides.length - 1;
      captionBar.textContent = sl.script || `第 ${{current + 1}} 页：${{sl.title || '无讲解词'}}`;
      slideMount.innerHTML = '';
      if (sl.image_url) {{
        const img = document.createElement('img');
        img.className = 'slide-img';
        img.src = sl.image_url;
        img.alt = sl.title || '';
        slideMount.appendChild(img);
      }} else {{
        const iframe = document.createElement('iframe');
        iframe.className = 'slide-frame';
        iframe.setAttribute('sandbox', 'allow-same-origin');
        iframe.srcdoc = sl.html || '<html><body style="display:flex;align-items:center;justify-content:center;font-family:sans-serif;"><h2>暂无页面内容</h2></body></html>';
        slideMount.appendChild(iframe);
      }}
      renderThumbs();
      runPointerTrack(sl, autoAdvance);
    }}

    btnPrev.onclick = () => {{ playing = false; btnPlay.textContent = '自动演播（含指针）'; go(current - 1, false); }};
    btnNext.onclick = () => {{ playing = false; btnPlay.textContent = '自动演播（含指针）'; go(current + 1, false); }};
    btnPlay.onclick = () => {{
      playing = !playing;
      btnPlay.textContent = playing ? '暂停演播' : '自动演播（含指针）';
      if (playing) runPointerTrack(slides[current], true);
      else clearPointerTimers();
    }};
    window.addEventListener('keydown', e => {{
      if (e.key === 'ArrowRight' || e.key === 'PageDown') go(current + 1, false);
      if (e.key === 'ArrowLeft' || e.key === 'PageUp') go(current - 1, false);
    }});
    window.addEventListener('resize', () => {{
      if (slides[current]) runPointerTrack(slides[current], playing);
    }});

    if (slides.length) go(0, false);
    else captionBar.textContent = '该课件暂未生成页面。';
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
    badge = f"已启用「{html.escape(watermark_text)}」品牌水印保护" if watermark_enabled else "只读在线播放 · 禁止下载"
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
    <div class="foot">云智课件 · 只读分发链（若分享方关闭开关，此页面将立即失效）</div>
  </div>
</body>
</html>"""
