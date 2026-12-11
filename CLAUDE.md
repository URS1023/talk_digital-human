# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

Single-file, stdlib-only Python tool that replays a captured browser HAR (`kejian365.com.har`, ~240 MB) as a locally served site. `replay_har.py` has two phases: extract the HAR into `replay-data/` (manifest + deduplicated bodies), then serve those captured responses on localhost so the original web app runs offline.

There are no dependencies, no build step, and no tests. The only source file is `replay_har.py`; `replay-data/` is generated output — edit the script and re-extract rather than hand-editing the index or bodies. Python 3.10+ syntax is used (tested with 3.14).

## Commands

```bash
python replay_har.py              # extract if needed, then serve on http://127.0.0.1:8080/tdh-portal/
python replay_har.py --port 9000 # serve on a different port
python replay_har.py --extract    # rebuild replay-data/index.json + bodies from the HAR, then serve
```

- Extraction only re-runs automatically when `replay-data/index.json` is missing; after any change to the HAR or extraction logic, pass `--extract` explicitly or delete `index.json`.
- The server logs requests to stderr; prior runs were captured in `replay.stdout.log` / `replay.stderr.log`.
- Sanity-check the extracted manifest with a quick JSON read, e.g. `python -c "import json; print(len(json.load(open('replay-data/index.json'))['routes']))"`.

## Architecture

**Extraction (`_extract`)** — reads `log.entries` from the HAR, keeps only responses with status 200/206 and an available body text. Bodies are deduplicated by SHA-256 of the content (`replay-data/bodies/<sha256><ext>`) and referenced from `replay-data/index.json`, which holds the full host list and per-request routes `{path, query, method, digest, file, content_type, segment}`. The manifest is written atomically via a `.tmp` rename. Note the on-disk extension is cosmetic (`mimetypes.guess_extension`, often `.bin` for JS); serving always uses the stored `content_type`.

**Path mapping** — responses for the primary host `kejian365.com` are served at their original paths; every other captured host (`chatfiles.tydiczt.com`, aliyun endpoints, `res.wx.qq.com`, etc.) is mounted under `/_har/<host>/<original-path>` so all traffic can come from one local origin.

**Route matching (`_Handler._serve`)** — for a `(method, path)` bucket, candidates are filtered in order: exact query string, then request-body digest (POSTs are matched by SHA-256 of the canonicalized JSON body from `_body_digest`), then any candidate. `/` and `/tdh-portal` 302 to `/tdh-portal/`; an unmatched GET under that prefix with navigation intent (`Sec-Fetch-Mode: navigate` or `Accept: text/html`) falls back to the captured entry HTML (SPA-style routing). Anything else returns 404 "Response was not captured" — that 404 is expected for requests the capture didn't record, not a bug.

**Range support** — 206 responses are stored as segments (`segment: [start, end, total]`). `_send_partial` answers arbitrary `Range` headers (open-ended `bytes=N-` and suffix `bytes=-N` too) by seeking into whichever stored segment contains the requested window; requests that don't fit any segment get 416. This is why large media replays fine from partial captures.

**Origin rewriting** — for text-like responses (`text/*`, json/javascript/xml), `_Replay.rewrite` replaces absolute URLs to captured hosts with the local origin (`http://127.0.0.1:<port>/...`), so client-side code and config never reaches the live internet. Binary responses are streamed untouched. A permissive-but-local CSP (`default-src 'self' data: blob: ...`) is sent on every response to enforce the same.

**Limits** — POST bodies over 32 MB are rejected with 413.

## Product documentation

`产品文档/` holds the enterprise-grade product planning set (requirements, UI design system, UX interaction specs, page/interface design, and the extracted baseline analysis appendix). It is documentation only — do not treat it as source code, and update the docs (not the code) when requirements change. `产品文档/附录/A-抓取数据分析与信息清单.md` records what the captured baseline site does and which files the claims come from; `产品文档/附录/B-二轮素材增量分析.md` covers the later capture round (live HAR, PPT flow, plaza and open platform).

## Notes for editing

- Hosts are enumerated from *all* HAR entries (even non-extractable ones), because client code may reference them; the rewrite regex is built from that list. Adding a new host means re-extracting.
- When response bytes change for the same URL, the digest/file changes; stale bodies in `replay-data/bodies/` are never pruned by extraction.
