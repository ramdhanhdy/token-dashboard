"""TokenBoard server — FastAPI app serving the dashboard + export endpoints.

Endpoints:
  GET /            -> dashboard HTML
  GET /api/data    -> normalized dataset (from disk)
  GET /api/refresh -> re-run agent-log extraction + aggregation (blocking, ~1 min)
  GET /export.csv  -> CSV download
  GET /export.json -> normalized JSON download

Run:  python server.py   (then open http://localhost:8377)
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
CONFIG_DIR = ROOT / "config"

app = FastAPI(title="TokenBoard", version="0.1.0")


@app.get("/", response_class=HTMLResponse)
def index() -> HTMLResponse:
    return HTMLResponse((ROOT / "web" / "index.html").read_text(encoding="utf-8"))


@app.get("/app.js")
def app_js() -> FileResponse:
    return FileResponse(ROOT / "web" / "app.js", media_type="text/javascript")


@app.get("/api/data")
def api_data():
    path = DATA / "normalized.json"
    if not path.exists():
        return JSONResponse({"error": "no data yet — run refresh"}, status_code=404)
    payload = json.loads(path.read_text(encoding="utf-8"))
    ag = DATA / "activity-graph.json"
    if ag.exists():
        try:
            payload["activityGraph"] = json.loads(ag.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            pass
    return payload


@app.get("/api/config")
def api_config():
    return FileResponse(CONFIG_DIR / "pricing.yaml", media_type="text/yaml")


@app.post("/api/refresh")
def api_refresh():
    """Re-run agent-log extraction + aggregation. Blocking (~60-90s)."""
    npx = "npx.cmd" if sys.platform == "win32" else "npx"
    steps = []
    for cmd, out in [
        ([npx, "-y", "tokscale@latest", "models", "--json",
          "--group-by", "client,provider,model"], "agent-models.json"),
        ([npx, "-y", "tokscale@latest", "monthly", "--json"], "agent-monthly.json"),
        ([npx, "-y", "tokscale@latest", "hourly", "--json"], "agent-hourly.json"),
        ([npx, "-y", "tokscale@latest", "graph",
          "--output", str(DATA / "activity-graph.json")], None),
    ]:
        if out:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=240, cwd=str(ROOT))
            (DATA / out).write_text(r.stdout, encoding="utf-8")
            steps.append({"step": out, "ok": r.returncode == 0})
        else:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=240, cwd=str(ROOT))
            steps.append({"step": "activity-graph", "ok": r.returncode == 0})
    # aggregate
    r = subprocess.run([sys.executable, str(ROOT / "aggregate.py")],
                       capture_output=True, text=True, timeout=120, cwd=str(ROOT))
    steps.append({"step": "aggregate", "ok": r.returncode == 0, "stdout": r.stdout.strip()})
    ok = all(s["ok"] for s in steps)
    return JSONResponse({"ok": ok, "steps": steps}, status_code=200 if ok else 500)


@app.get("/export.csv")
def export_csv():
    return FileResponse(DATA / "export.csv", media_type="text/csv",
                        filename="tokenboard-export.csv")


@app.get("/export.json")
def export_json():
    return FileResponse(DATA / "normalized.json", media_type="application/json",
                        filename="tokenboard-export.json")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8377, log_level="warning")
