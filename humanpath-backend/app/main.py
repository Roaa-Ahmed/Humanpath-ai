"""HumanPath AI - demo backend (FastAPI).

Run it with:
    uvicorn app.main:app --reload --port 8000

Every endpoint lives under /api. There is no database: state is kept in memory
and reset every time the server restarts, seeded from data/seed.json.
"""

import asyncio
import json
import time
from html import escape
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .engine import Engine

try:  # only present when the browser package imports (i.e. Playwright is installed)
    from .browser import UnsafeTarget
except ImportError:  # pragma: no cover
    class UnsafeTarget(ValueError):  # type: ignore[no-redef]
        pass

STARTED_AT = time.time()
engine = Engine()

app = FastAPI(
    title="HumanPath AI API",
    version="1.0.0",
    description="Simulated UX testing backend for the HumanPath AI hackathon demo.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
        "http://localhost:4173",
    ],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1):\d+",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Real screenshots taken by the browser engine: /static/runs/<run_id>/<file>.jpg
_runs_dir = engine.runs_dir
_runs_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static/runs", StaticFiles(directory=str(_runs_dir)), name="run-shots")


class RunCreate(BaseModel):
    url: str = Field(..., examples=["https://acme-store.com"])
    goal: str = Field("checkout", examples=["Checkout"])
    scenario_id: Optional[str] = None
    personas: list[str] = Field(default_factory=list, examples=[["new_user", "mobile_impatient"]])
    confirm_ownership: bool = False
    # internal: set by POST /runs/{id}/retest, not needed from the UI
    parent_run_id: Optional[str] = None


def _base(request: Request) -> str:
    return str(request.base_url).rstrip("/")


async def _check_target(url: str) -> None:
    """Refuse URLs on the internal network (see browser/security.py)."""
    try:
        await engine.check_target(url)
    except UnsafeTarget as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _get_run(run_id: str) -> dict:
    run = engine.runs.get(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail=f"Run {run_id} not found")
    return run


# --------------------------------------------------------------------- basics


@app.get("/health", tags=["system"])
def health() -> dict:
    return {
        "status": "ok",
        "service": "humanpath-ai-backend",
        "version": app.version,
        "runs": len(engine.runs),
        "engine": "browser" if engine.browser_enabled else "simulation",
        "engine_note": engine.browser_error,
        "ai": engine.ai.status() if getattr(engine, "ai", None) else {"ai": "off"},
        "uptime_seconds": round(time.time() - STARTED_AT, 1),
    }


@app.get("/api/health", tags=["system"], include_in_schema=False)
def api_health() -> dict:
    return health()


@app.get("/", tags=["system"])
def root() -> dict:
    return {
        "service": "HumanPath AI demo backend",
        "docs": "/docs",
        "health": "/health",
        "endpoints": [
            "POST /api/runs",
            "GET /api/runs",
            "GET /api/runs/{id}",
            "GET /api/runs/{id}/agents",
            "GET /api/runs/{id}/issues",
            "GET /api/runs/{id}/report",
            "GET /api/runs/{id}/events (SSE)",
            "GET /api/runs/{id}/trace/{persona}",
            "POST /api/runs/{id}/retest",
            "GET /api/compare?base=&target=",
            "GET /api/personas",
        ],
    }


@app.get("/api/personas", tags=["system"])
def personas() -> dict:
    """Handy for the UI: the persona and goal lists the backend knows about."""
    return {
        "personas": [
            {"id": p["id"], "label": p["label"], "description": p["description"], "color": p["color"]}
            for p in engine.seed["personas"]
        ],
        "goals": [{"id": g["id"], "label": g["label"]} for g in engine.seed["goals"].values()],
    }


# ----------------------------------------------------------------------- runs


@app.post("/api/runs", status_code=201, tags=["runs"])
async def create_run(payload: RunCreate, request: Request) -> dict:
    await _check_target(payload.url)
    run = engine.create_run(payload)
    run["_base"] = _base(request)
    engine.start(run)
    return {
        "run_id": run["id"],
        "run_number": run["run_number"],
        "status": run["status"],
        "url": run["url"],
        "goal": run["goal"],
        "personas": run["personas"],
        "created_at": run["created_at"],
    }


@app.get("/api/runs", tags=["runs"])
def list_runs(request: Request) -> dict:
    runs = [engine.public_run(engine.runs[rid], _base(request)) for rid in reversed(engine.order)]
    return {"runs": runs, "count": len(runs)}


@app.get("/api/runs/{run_id}", tags=["runs"])
def get_run(run_id: str, request: Request) -> dict:
    return engine.public_run(_get_run(run_id), _base(request))


@app.get("/api/runs/{run_id}/agents", tags=["runs"])
def get_agents(run_id: str) -> list:
    return _get_run(run_id)["agents"]


@app.get("/api/runs/{run_id}/issues", tags=["runs"])
def get_issues(run_id: str, request: Request) -> list:
    run = _get_run(run_id)
    base = _base(request)
    return [engine.public_issue(i, base) for i in run["issues"]]


@app.get("/api/runs/{run_id}/report", tags=["runs"])
def get_report(run_id: str, request: Request) -> dict:
    return engine.public_report(_get_run(run_id), _base(request))


@app.get("/api/runs/{run_id}/trace/{persona}", tags=["runs"])
def get_trace(run_id: str, persona: str) -> Response:
    """Raw step-by-step log of one agent (steps, findings, console errors). Real-browser runs only."""
    run = _get_run(run_id)
    if persona not in run["personas"]:
        raise HTTPException(status_code=404, detail=f"Persona {persona} is not part of this run")
    path = engine.runs_dir / run_id / f"trace-{persona}.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail="No trace for this run (simulated runs do not record one)")
    return FileResponse(path, media_type="application/json")


@app.post("/api/runs/{run_id}/retest", status_code=201, tags=["runs"])
async def retest(run_id: str, request: Request) -> dict:
    old = _get_run(run_id)
    await _check_target(old["url"])
    payload = RunCreate(
        url=old["url"],
        goal=old["goal"],
        scenario_id=old["scenario_id"],
        personas=old["personas"],
        confirm_ownership=old["confirm_ownership"],
        parent_run_id=old["id"],
    )
    run = engine.create_run(payload)
    run["_base"] = _base(request)
    engine.start(run)
    return {
        "run_id": run["id"],
        "run_number": run["run_number"],
        "status": run["status"],
        "parent_run_id": old["id"],
        "message": "Retest started. Compare it with the original run when it finishes.",
    }


@app.get("/api/compare", tags=["runs"])
def compare(base: str, target: str, request: Request) -> dict:
    base_run = _get_run(base)
    target_run = _get_run(target)
    return engine.compare(base_run, target_run, _base(request))


# ------------------------------------------------------------------ SSE stream


def _sse(event: dict) -> str:
    # flat payload: the event name is repeated in "type" so one handler can switch on it
    payload = json.dumps({"type": event["type"], **event["data"], "ts": event["ts"]}, ensure_ascii=False)
    return f"id: {event['id']}\nevent: {event['type']}\ndata: {payload}\n\n"


@app.get("/api/runs/{run_id}/events", tags=["runs"])
async def run_events(run_id: str, request: Request) -> StreamingResponse:
    """Server-Sent Events: replays what already happened, then streams live."""
    run = _get_run(run_id)

    async def stream():
        queue: asyncio.Queue = asyncio.Queue(maxsize=500)
        history = list(run["events"])
        engine.subscribers.setdefault(run_id, []).append(queue)
        yield "retry: 2000\n\n"
        try:
            for event in history:
                yield _sse(event)
            if run["status"] != "running":
                return
            while True:
                if await request.is_disconnected():
                    return
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=10)
                except asyncio.TimeoutError:
                    yield ": keep-alive\n\n"
                    continue
                yield _sse(event)
                if event["type"] == "run_completed":
                    return
        finally:
            listeners = engine.subscribers.get(run_id, [])
            if queue in listeners:
                listeners.remove(queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ------------------------------------------------- placeholder screenshots


def _find_issue(code: str) -> Optional[dict]:
    for goal in engine.seed["goals"].values():
        for issue in goal["issues"] + ([goal["regression"]] if goal.get("regression") else []):
            if issue["code"] == code:
                return issue
    for rid in reversed(engine.order):  # issues found by the real browser
        for issue in engine.runs[rid]["issues"]:
            if issue["code"] == code:
                return issue
    return None


SEVERITY_COLOR = {
    "critical": "#ef4444",
    "high": "#f97316",
    "medium": "#eab308",
    "low": "#38bdf8",
}


@app.get("/static/shots/{code}.svg", include_in_schema=False)
def issue_screenshot(code: str) -> Response:
    """A stand-in 'screenshot' for an issue: a small wireframe with the finding."""
    issue = _find_issue(code)
    if issue is None:
        raise HTTPException(status_code=404, detail="Unknown issue code")
    color = SEVERITY_COLOR.get(issue["severity"], "#94a3b8")
    title = escape(issue["title"])
    category = escape(issue["category"])
    severity = escape(issue["severity"].upper())
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="720" height="420" viewBox="0 0 720 420">
  <rect width="720" height="420" fill="#0f172a"/>
  <rect x="24" y="24" width="672" height="44" rx="10" fill="#1e293b"/>
  <circle cx="48" cy="46" r="7" fill="#ef4444"/><circle cx="70" cy="46" r="7" fill="#eab308"/><circle cx="92" cy="46" r="7" fill="#22c55e"/>
  <rect x="128" y="36" width="300" height="20" rx="6" fill="#334155"/>
  <rect x="24" y="88" width="380" height="26" rx="6" fill="#334155"/>
  <rect x="24" y="126" width="300" height="14" rx="5" fill="#27364b"/>
  <rect x="24" y="150" width="340" height="14" rx="5" fill="#27364b"/>
  <rect x="24" y="188" width="150" height="42" rx="10" fill="{color}" opacity="0.9"/>
  <rect x="24" y="256" width="672" height="1" fill="#1e293b"/>
  <rect x="24" y="278" width="672" height="110" rx="12" fill="#111c2e" stroke="{color}" stroke-width="2" stroke-dasharray="6 5"/>
  <text x="44" y="308" fill="{color}" font-family="ui-monospace, monospace" font-size="13">{severity} · {category}</text>
  <text x="44" y="336" fill="#e2e8f0" font-family="ui-sans-serif, system-ui" font-size="17">{title[:62]}</text>
  <text x="44" y="366" fill="#64748b" font-family="ui-monospace, monospace" font-size="12">{escape(code)}</text>
</svg>"""
    return Response(content=svg, media_type="image/svg+xml")
