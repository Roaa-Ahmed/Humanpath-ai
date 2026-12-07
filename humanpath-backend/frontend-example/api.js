/**
 * Drop-in client for the HumanPath AI demo backend.
 *
 * Copy this file into the front-end (for example src/lib/api.js) and import it:
 *
 *   import { createRun, getRun, subscribeToRun, compareRuns } from "./lib/api";
 *
 * It reads the backend address from VITE_API_BASE (see .env.example).
 */

const BASE = (import.meta?.env?.VITE_API_BASE || "http://localhost:8000").replace(/\/$/, "");

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { "content-type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`${res.status} ${res.statusText} ${text}`.trim());
  }
  return res.json();
}

export function createRun({ url, goal, scenarioId, personas, confirmOwnership = true }) {
  return request("/api/runs", {
    method: "POST",
    body: JSON.stringify({
      url,
      goal,
      scenario_id: scenarioId ?? null,
      personas,
      confirm_ownership: confirmOwnership,
    }),
  });
}

export const getRun = (runId) => request(`/api/runs/${runId}`);
export const getAgents = (runId) => request(`/api/runs/${runId}/agents`);
export const getIssues = (runId) => request(`/api/runs/${runId}/issues`);
export const getReport = (runId) => request(`/api/runs/${runId}/report`);
export const retest = (runId) => request(`/api/runs/${runId}/retest`, { method: "POST" });
export const compareRuns = (base, target) => request(`/api/compare?base=${base}&target=${target}`);
export const getPersonas = () => request("/api/personas");

/**
 * Stream a live run. Returns a function that closes the stream.
 *
 * handlers = {
 *   onRunStatus(event), onAgentUpdate(event), onStep(event),
 *   onIssueFound(event), onCompleted(event), onError(error)
 * }
 *
 * Every event is a flat object that repeats its name in `type`, so one
 * handler can also be used: onEvent(event) receives all of them.
 */
export function subscribeToRun(runId, handlers = {}) {
  const es = new EventSource(`${BASE}/api/runs/${runId}/events`);

  const dispatch = (name) => (e) => {
    let event;
    try {
      event = JSON.parse(e.data);
    } catch {
      return;
    }
    handlers.onEvent?.(event);
    handlers[
      { run_status: "onRunStatus", agent_update: "onAgentUpdate", step: "onStep",
        issue_found: "onIssueFound", run_completed: "onCompleted" }[name]
    ]?.(event);
  };

  const names = ["run_status", "agent_update", "step", "issue_found", "run_completed"];
  names.forEach((name) => es.addEventListener(name, dispatch(name)));

  es.addEventListener("error", (error) => {
    // the stream closes itself after run_completed; only report real failures
    if (es.readyState === EventSource.CLOSED) handlers.onError?.(error);
  });

  return () => es.close();
}
