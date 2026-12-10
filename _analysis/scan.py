import json
import re
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
d = json.loads((BASE / "replay-data/index.json").read_text(encoding="utf-8"))

files = {}
for r in d["routes"]:
    if r["path"].startswith("/tdh-portal/assets/") and "javascript" in r["content_type"]:
        files.setdefault(r["path"], r["file"])

texts = {}
for p, f in files.items():
    body = BASE / "replay-data/bodies" / f
    if not body.exists():
        continue
    try:
        texts[p] = body.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        continue

cn = re.compile(r"[一-龥][一-龥A-Za-z0-9·（）()、，。：!！?？\-]{1,18}")
counts = Counter()
for t in texts.values():
    counts.update(cn.findall(t))

lines = ["# 中文UI字符串词频 Top 300", ""]
for s, n in counts.most_common(300):
    lines.append(f"{n}\t{s}")

route_re = re.compile(
    r'"(?:/tdh-portal|/|[a-z]{2})?/[a-zA-Z0-9_\-./{}:?=&%]+"'
)
route_counts = Counter()
for name in ("index-B0jsQ-_Q.js", "index-BjcdzwRL.js", "index-BoBAPJhr.js",
             "index-B1vGA8w9.js", "index-BPDSnugk.js", "index-BT1pcjvt.js"):
    t = texts.get("/tdh-portal/assets/" + name)
    if not t:
        continue
    for m in route_re.findall(t):
        route_counts[m] += 1

lines += ["", "# 主bundle中的路由/路径字符串 Top 300", ""]
for s, n in route_counts.most_common(300):
    lines.append(f"{n}\t{s}")

# 功能型chunk清单（按命名推断的模块）
lines += ["", "# 功能型JS chunk（按文件名推断）", ""]
for p in sorted(files):
    name = p.rsplit("/", 1)[-1]
    if re.search(r"(Management|Management|workspace|create|Modal|Page|page|Home|home|View|view|vip|team|exam|tenant|human|video|ppt|course|aiVideo|member|coupon|card|share|upload|editor|customized|multilingual|import|quality|msg|user|info|update|feedback|storage|tts)", name, re.I):
        lines.append(name)

outdir = BASE / "_analysis"
outdir.mkdir(exist_ok=True)
(outdir / "scan-result.md").write_text("\n".join(lines), encoding="utf-8")

# API响应样本
sample_targets = [
    ("GET", None, "/api/user/info"),
    ("POST", None, "/api/train/tdh/index/templates"),
    ("POST", None, "/api/train/tdh/index/humans"),
    ("POST", None, "/api/aigc/video/template/list"),
    ("POST", None, "/api/aigc/video/session/list"),
    ("POST", None, "/api/user/vip/trial/info"),
    ("POST", None, "/api/user/trade/balance/info"),
    ("POST", None, "/api/user/msg/popup"),
    ("POST", None, "/api/train/ppt/theme/query"),
    ("POST", None, "/api/train/ppt/layout/query"),
    ("POST", None, "/api/train/tdh/anchor/list"),
    ("POST", None, "/api/train/tdh/human/list"),
    ("POST", None, "/api/admin/dict/list"),
    ("POST", None, "/api/admin/tenant/management/platform/info"),
    ("POST", None, "/api/admin/public/setting/info"),
    ("GET", None, "/api/aippt/v1/ppt/1dcc452fb05c336c3a5740e4dfefc6"),
    ("POST", None, "/api/aippt/v1/ppt/1dcc452fb05c336c3a5740e4dfefc6/qa"),
]
lines = []
for method, _, target in sample_targets:
    for r in d["routes"]:
        if r["path"] == target:
            body = (BASE / "replay-data/bodies" / r["file"]).read_text(
                encoding="utf-8", errors="ignore"
            )
            lines.append(f"===== {target} [{r['method']}] {len(body)} chars =====")
            lines.append(body[:3000])
            lines.append("")
            break

(outdir / "api-samples.md").write_text("\n".join(lines), encoding="utf-8")
print("done")
