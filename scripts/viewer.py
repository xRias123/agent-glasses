#!/usr/bin/env python3
"""
Local zero-dependency web viewer for agent-glasses.
Lets humans watch what the AI agent is inspecting in real time (live feed + sheet + full-res lightbox).
"""

from __future__ import annotations

import json
import mimetypes
import threading
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

HTML_PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>agent-glasses — Live Inspector</title>
<style>
  :root {
    --bg: #090d16; --panel: #0f172a; --card: #131c31; --border: #1e293b;
    --text: #f8fafc; --muted: #94a3b8; --accent: #38bdf8; --green: #34d399;
  }
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Inter, sans-serif; background: var(--bg); color: var(--text); height: 100vh; display: flex; overflow: hidden; }
  aside { width: 310px; background: var(--panel); border-right: 1px solid var(--border); display: flex; flex-direction: column; }
  .brand { padding: 16px 18px; border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; }
  .brand h1 { font-size: 16px; font-weight: 800; letter-spacing: -0.3px; }
  .live-pill { font-size: 11px; font-family: ui-monospace, Consolas, monospace; padding: 3px 8px; border-radius: 999px; background: rgba(52,211,153,.14); color: var(--green); border: 1px solid rgba(52,211,153,.35); cursor: pointer; }
  .live-pill.paused { background: rgba(148,163,184,.12); color: var(--muted); border-color: var(--border); }
  .run-list { flex: 1; overflow-y: auto; padding: 10px; display: flex; flex-direction: column; gap: 8px; }
  .run-item { padding: 11px 12px; border-radius: 10px; background: var(--card); border: 1px solid var(--border); cursor: pointer; transition: border-color .15s, background .15s; }
  .run-item:hover { border-color: #334155; }
  .run-item.active { border-color: var(--accent); background: #142238; }
  .run-title { font-size: 13px; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; margin-bottom: 4px; }
  .run-meta { font-size: 11px; color: var(--muted); font-family: ui-monospace, Consolas, monospace; display: flex; gap: 6px; flex-wrap: wrap; }
  .badge { padding: 1px 6px; border-radius: 4px; background: #1e293b; color: #cbd5e1; text-transform: uppercase; font-size: 10px; }
  main { flex: 1; display: flex; flex-direction: column; overflow: hidden; }
  header { padding: 14px 20px; border-bottom: 1px solid var(--border); display: flex; align-items: center; justify-content: space-between; gap: 12px; background: var(--panel); }
  .hdr-info { font-size: 13px; color: var(--muted); font-family: ui-monospace, Consolas, monospace; }
  .hdr-info strong { color: var(--text); font-family: inherit; }
  .tabs { display: flex; gap: 6px; }
  .tab { padding: 6px 12px; border-radius: 8px; border: 1px solid var(--border); background: var(--card); color: var(--muted); font-size: 12px; font-weight: 600; cursor: pointer; }
  .tab.active { border-color: var(--accent); color: var(--accent); background: rgba(56,189,248,.1); }
  .content { flex: 1; overflow-y: auto; padding: 20px; }
  .empty { height: 100%; display: flex; align-items: center; justify-content: center; flex-direction: column; gap: 10px; color: var(--muted); text-align: center; }
  .sheet-wrap { display: flex; flex-direction: column; gap: 18px; }
  .sheet-card { background: var(--panel); border: 1px solid var(--border); border-radius: 12px; padding: 12px; }
  .sheet-card img { width: 100%; height: auto; border-radius: 6px; display: block; }
  .sheet-lbl { font-size: 12px; color: var(--muted); font-family: ui-monospace, Consolas, monospace; margin-bottom: 8px; }
  .frame-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap: 12px; }
  .frame-card { background: var(--panel); border: 1px solid var(--border); border-radius: 10px; overflow: hidden; cursor: pointer; transition: transform .12s, border-color .12s; }
  .frame-card:hover { transform: translateY(-2px); border-color: var(--accent); }
  .frame-card img { width: 100%; aspect-ratio: 16/10; object-fit: contain; background: #05080f; display: block; }
  .frame-cap { padding: 7px 9px; font-size: 11px; font-family: ui-monospace, Consolas, monospace; color: #cbd5e1; display: flex; justify-content: space-between; }
  .lightbox { position: fixed; inset: 0; background: rgba(5,8,15,.92); display: none; flex-direction: column; align-items: center; justify-content: center; z-index: 50; padding: 24px; }
  .lightbox.open { display: flex; }
  .lightbox img { max-width: 92vw; max-height: 82vh; border-radius: 8px; border: 1px solid var(--border); }
  .lb-bar { margin-top: 14px; display: flex; align-items: center; gap: 14px; font-family: ui-monospace, Consolas, monospace; font-size: 13px; color: var(--text); }
  .lb-btn { padding: 6px 12px; border-radius: 6px; border: 1px solid var(--border); background: var(--card); color: var(--text); cursor: pointer; }
  .lb-btn:hover { border-color: var(--accent); }
</style>
</head>
<body>
  <aside>
    <div class="brand">
      <h1>agent-glasses</h1>
      <button id="liveBtn" class="live-pill" title="Toggle auto-follow newest run">LIVE</button>
    </div>
    <div id="runList" class="run-list"></div>
  </aside>
  <main>
    <header>
      <div id="hdrInfo" class="hdr-info">Waiting for agent inspections in <strong>_agent_glasses/</strong>…</div>
      <div class="tabs">
        <button id="tabSheet" class="tab active">Contact Sheet</button>
        <button id="tabFrames" class="tab">Frames (Zoom)</button>
      </div>
    </header>
    <div id="content" class="content"></div>
  </main>
  <div id="lightbox" class="lightbox">
    <img id="lbImg" src="" alt="Full-resolution frame" />
    <div class="lb-bar">
      <button id="lbPrev" class="lb-btn">← Prev</button>
      <span id="lbCaption"></span>
      <button id="lbNext" class="lb-btn">Next →</button>
      <button id="lbClose" class="lb-btn">Esc</button>
    </div>
  </div>
<script>
  let runs = [], activeId = null, viewMode = "sheet", liveFollow = true, lbIdx = 0;

  async function fetchRuns() {
    try {
      const res = await fetch("/api/runs", { cache: "no-store" });
      const data = await res.json();
      const prevTop = runs.length ? runs[0].id : null;
      runs = data.runs || [];
      if (runs.length && (!activeId || (liveFollow && runs[0].id !== prevTop))) {
        activeId = runs[0].id;
      }
      renderSidebar();
      renderMain();
    } catch (e) {}
  }

  function getActive() { return runs.find(r => r.id === activeId) || null; }

  function renderSidebar() {
    const el = document.getElementById("runList");
    if (!runs.length) {
      el.innerHTML = '<div style="padding:16px;color:#64748b;font-size:12px;">No runs yet. Run <code>agent_glasses.py peek ...</code></div>';
      return;
    }
    el.innerHTML = runs.map(r => `
      <div class="run-item ${r.id === activeId ? 'active' : ''}" data-id="${r.id}">
        <div class="run-title">${r.id}</div>
        <div class="run-meta">
          <span class="badge">${r.source_type || 'video'}</span>
          <span>${r.width}x${r.height}</span>
          <span>${(r.frames || []).length}f</span>
        </div>
      </div>
    `).join("");
    el.querySelectorAll(".run-item").forEach(node => {
      node.onclick = () => { activeId = node.dataset.id; renderSidebar(); renderMain(); };
    });
  }

  function renderMain() {
    const r = getActive();
    const hdr = document.getElementById("hdrInfo");
    const content = document.getElementById("content");
    if (!r) {
      hdr.innerHTML = 'Watching <strong>_agent_glasses/</strong> — runs appear automatically.';
      content.innerHTML = '<div class="empty"><h2>No inspections yet</h2><p>When your AI agent runs <code>agent_glasses.py peek</code>, its contact sheet and full-res frames will appear here live.</p></div>';
      return;
    }
    const w = r.window || {};
    hdr.innerHTML = `<strong>${r.id}</strong> • ${r.width}×${r.height} • ${w.frame_count || (r.frames||[]).length} frames • ${w.effective_fps || '?'} FPS`;

    if (viewMode === "sheet") {
      content.innerHTML = '<div class="sheet-wrap">' + (r.sheet_urls || []).map((url, idx) => `
        <div class="sheet-card">
          <div class="sheet-lbl">sheet_${String(idx+1).padStart(2,'0')}.png (${r.grid.cols}×${r.grid.rows})</div>
          <img src="${url}" alt="Contact sheet ${idx+1}" />
        </div>
      `).join("") + '</div>';
    } else {
      content.innerHTML = '<div class="frame-grid">' + (r.frames || []).map((f, idx) => `
        <div class="frame-card" data-idx="${idx}">
          <img src="${f.url}" loading="lazy" alt="Frame #${f.tile}" />
          <div class="frame-cap"><span>#${String(f.tile).padStart(2,'0')}</span><span>${Number(f.time_s).toFixed(2)}s</span></div>
        </div>
      `).join("") + '</div>';
      content.querySelectorAll(".frame-card").forEach(c => {
        c.onclick = () => openLightbox(Number(c.dataset.idx));
      });
    }
  }

  function openLightbox(idx) {
    const r = getActive();
    if (!r || !r.frames.length) return;
    lbIdx = (idx + r.frames.length) % r.frames.length;
    const f = r.frames[lbIdx];
    document.getElementById("lbImg").src = f.url;
    document.getElementById("lbCaption").textContent = `#${String(f.tile).padStart(2,'0')}  |  ${Number(f.time_s).toFixed(3)}s  (${lbIdx+1}/${r.frames.length})`;
    document.getElementById("lightbox").classList.add("open");
  }
  function closeLightbox() { document.getElementById("lightbox").classList.remove("open"); }

  document.getElementById("tabSheet").onclick = () => { viewMode = "sheet"; document.getElementById("tabSheet").classList.add("active"); document.getElementById("tabFrames").classList.remove("active"); renderMain(); };
  document.getElementById("tabFrames").onclick = () => { viewMode = "frames"; document.getElementById("tabFrames").classList.add("active"); document.getElementById("tabSheet").classList.remove("active"); renderMain(); };
  document.getElementById("liveBtn").onclick = (e) => { liveFollow = !liveFollow; e.target.textContent = liveFollow ? "LIVE" : "PAUSED"; e.target.classList.toggle("paused", !liveFollow); };
  document.getElementById("lbPrev").onclick = () => openLightbox(lbIdx - 1);
  document.getElementById("lbNext").onclick = () => openLightbox(lbIdx + 1);
  document.getElementById("lbClose").onclick = closeLightbox;
  document.getElementById("lightbox").onclick = (e) => { if (e.target.id === "lightbox") closeLightbox(); };
  window.addEventListener("keydown", (e) => {
    if (!document.getElementById("lightbox").classList.contains("open")) return;
    if (e.key === "ArrowLeft") openLightbox(lbIdx - 1);
    if (e.key === "ArrowRight") openLightbox(lbIdx + 1);
    if (e.key === "Escape") closeLightbox();
  });

  fetchRuns();
  setInterval(fetchRuns, 2000);
</script>
</body>
</html>
"""


def collect_runs(base_dir: Path) -> list[dict[str, Any]]:
    runs: list[dict[str, Any]] = []
    if not base_dir.exists():
        return runs

    manifests = sorted(
        base_dir.glob("*/manifest.json"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    for mpath in manifests:
        try:
            data = json.loads(mpath.read_text(encoding="utf-8"))
        except Exception:
            continue
        run_dir = mpath.parent
        sheet_urls: list[str] = []
        for s in data.get("sheets") or []:
            sp = Path(s).resolve()
            if sp.is_file() and sp.is_relative_to(base_dir):
                rel = sp.relative_to(base_dir).as_posix()
                sheet_urls.append("/files/" + urllib.parse.quote(rel))

        frames_out: list[dict[str, Any]] = []
        for f in data.get("frames") or []:
            fp = Path(f["path"]).resolve()
            if fp.is_file() and fp.is_relative_to(base_dir):
                rel = fp.relative_to(base_dir).as_posix()
                frames_out.append(
                    {
                        "tile": f["tile"],
                        "sheet": f.get("sheet", 1),
                        "time_s": f.get("time_s", 0.0),
                        "url": "/files/" + urllib.parse.quote(rel),
                    }
                )

        runs.append(
            {
                "id": run_dir.name,
                "source_type": data.get("source_type", "video"),
                "width": data.get("width", 0),
                "height": data.get("height", 0),
                "window": data.get("window", {}),
                "grid": data.get("grid", {}),
                "sheet_urls": sheet_urls,
                "frames": frames_out,
            }
        )
    return runs


def make_handler(base_dir: Path) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send(self, code: int, body: bytes, content_type: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self._send(200, HTML_PAGE.encode("utf-8"), "text/html; charset=utf-8")
                return
            if parsed.path == "/api/runs":
                payload = json.dumps({"dir": str(base_dir), "runs": collect_runs(base_dir)}).encode("utf-8")
                self._send(200, payload, "application/json; charset=utf-8")
                return
            if parsed.path.startswith("/files/"):
                rel = urllib.parse.unquote(parsed.path[len("/files/") :])
                target = (base_dir / rel).resolve()
                if not target.is_file() or not target.is_relative_to(base_dir):
                    self._send(404, b"Not found", "text/plain")
                    return
                ctype, _ = mimetypes.guess_type(str(target))
                self._send(200, target.read_bytes(), ctype or "application/octet-stream")
                return
            self._send(404, b"Not found", "text/plain")

    return Handler


def start_server(base_dir: Path, host: str = "127.0.0.1", port: int = 8765) -> ThreadingHTTPServer:
    base_dir = base_dir.resolve()
    base_dir.mkdir(parents=True, exist_ok=True)
    return ThreadingHTTPServer((host, port), make_handler(base_dir))


def serve_forever(base_dir: Path, host: str = "127.0.0.1", port: int = 8765, open_browser: bool = True) -> None:
    server = start_server(base_dir, host=host, port=port)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}/"
    print(f"[agent-glasses] Live viewer running at {url} (watching: {base_dir.resolve()})")
    print("[agent-glasses] Press Ctrl+C to stop.")
    if open_browser:
        threading.Timer(0.3, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
