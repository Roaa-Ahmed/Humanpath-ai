# HumanPath AI — demo backend

A small FastAPI service that fakes the "real users testing your site" engine for
the HumanPath AI front-end. It keeps everything in memory (no database, no real
browser, no AI calls) and streams a run to the UI over Server-Sent Events so the
testing screen animates live.

Four personas walk a scripted session, find real-looking UX issues with fixes,
and produce a report you can compare against a retest.

## What you need

- Python 3.11 or newer (`python3 --version`)
- Nothing else. No Node, no database.

## Run it (3 commands)

```bash
cd humanpath-backend
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

Then open <http://localhost:8000/docs> — that is the interactive API page where
you can press "Try it out" on every endpoint.

Health check: <http://localhost:8000/health> returns `{"status": "ok", ...}`.

## Connect the front-end

In the front-end folder, create `.env` next to `package.json`:

```
VITE_API_BASE=http://localhost:8000
```

Then restart `npm run dev`. Vite only reads `.env` at startup. CORS already
allows `http://localhost:5173` (and any other localhost port).

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/runs` | Start a run. Body: `{url, goal, scenario_id, personas[], confirm_ownership}` → `{run_id, run_number, status}` |
| GET | `/api/runs` | All runs, newest first |
| GET | `/api/runs/{id}` | One run with `summary` (null until it finishes) |
| GET | `/api/runs/{id}/agents` | The four persona agents: `status`, `current_step`, `current_action`, `progress` |
| GET | `/api/runs/{id}/issues` | Issues with severity, cause, impact, suggested fix, `fix_code`, `screenshot_url` |
| GET | `/api/runs/{id}/report` | The run plus `timeline` and `next_steps` |
| GET | `/api/runs/{id}/events` | SSE stream (see below) |
| POST | `/api/runs/{id}/retest` | Starts a new run from the same settings; its `parent_run_id` points at the original |
| GET | `/api/compare?base=&target=` | `{base, target, delta, issues{fixed,remaining,new}, persona_delta}` |
| GET | `/api/personas` | Persona and goal lists (handy for dropdowns) |
| GET | `/health` | `{status: "ok", ...}` |

Persona ids: `new_user`, `confused_user`, `keyboard_lowvision`, `mobile_impatient`.
Severities: `critical`, `high`, `medium`, `low`.

### The summary object

```json
{
  "ux_score": 70,
  "ux_score_delta": 0,
  "tasks_completed": 1,
  "tasks_total": 2,
  "issues_total": 4,
  "issues_critical": 1,
  "avg_steps": 6.6,
  "expected_steps": 5,
  "score_by_persona": {"new_user": 82, "mobile_impatient": 74},
  "issues_by_severity": {"critical": 1, "high": 1, "medium": 2, "low": 0}
}
```

`ux_score_delta` is the change against the previous finished run.

## Live events (SSE)

A run streams for about 21 seconds. Event names: `run_status`, `agent_update`,
`step`, `issue_found`, `run_completed`.

Each message carries a flat JSON payload that repeats the event name in `type`:

```
event: issue_found
data: {"type":"issue_found","run_id":"run_a015b75e","issue":{...},"ts":"..."}
```

Because the events are named, `es.onmessage` will **not** fire. Use one listener
per event name (or the ready-made helper in `frontend-example/api.js`):

```js
const es = new EventSource(`${import.meta.env.VITE_API_BASE}/api/runs/${runId}/events`);
es.addEventListener("agent_update", (e) => updateAgent(JSON.parse(e.data)));
es.addEventListener("issue_found", (e) => addIssue(JSON.parse(e.data).issue));
es.addEventListener("run_completed", (e) => {
  setSummary(JSON.parse(e.data).summary);
  es.close();
});
```

If you reconnect to a finished run, the stream replays every event from the
start and then closes, so the screen can be rebuilt from scratch.

`screenshot_url` values are absolute (`http://localhost:8000/static/shots/...`)
and point at a generated SVG mock of the screen where the issue was found, so
`<img>` tags work with no extra assets.

## What is faked

- The personas and their steps come from `data/seed.json`.
- Issues are picked from the seed by goal and by which personas you selected,
  so a different persona selection gives a different report.
- A retest treats the previous run's critical and high issues as fixed, keeps
  the medium and low ones, and adds one new regression. That is what makes
  `/api/compare` show fixed / remaining / new.
- State lives in memory. Restarting the server clears all runs.

## Files

```
humanpath-backend/
  app/main.py            routes, CORS, SSE, placeholder screenshots
  app/engine.py          run creation, simulation loop, scoring, compare
  data/seed.json         personas, goals, issues, fixes
  frontend-example/api.js  drop-in client for the React app
  RUN_GUIDE_AR.md        run guide in Egyptian Arabic
  requirements.txt
```
