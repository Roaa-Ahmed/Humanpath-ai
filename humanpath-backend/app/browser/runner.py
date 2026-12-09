"""Runs every persona of one test run in a real browser and reports through the engine.

The runner publishes the same SSE events the demo simulation did (run_status,
agent_update, step, issue_found, run_completed) so the React front-end needs no change.

Hooks for the other members:
  * ``planner_factory(profile, goal) -> Planner``   Member 3: plug the LLM agents in here.
  * ``enrichers: [async fn(issues, outcomes, run) -> issues]``
        Member 3 (Main Analysis Agent: better causes / impact / fixes) and
        Member 5 (severity scoring, classification) post-process the merged issues here.
"""

from __future__ import annotations

import asyncio
import inspect
from collections import defaultdict
from dataclasses import asdict
from typing import Any, Awaitable, Callable, Optional, Union

from .catalog import SEVERITY_ORDER, build_issue
from .config import GoalSpec, PersonaProfile, RunnerConfig, goal_for, profile_for
from .models import Finding, StepRecord
from .planner import HeuristicPlanner, Planner
from .recorder import RunRecorder
from .session import AgentOutcome, AgentSession


class BrowserUnavailable(RuntimeError):
    """Playwright or Chromium is missing / cannot start. The engine falls back to the simulation."""


PlannerFactory = Callable[[PersonaProfile, GoalSpec], Planner]
Enricher = Callable[[list[dict], list[AgentOutcome], dict], Union[list[dict], Awaitable[list[dict]]]]
Publish = Callable[[str, dict[str, Any]], None]


def default_planner(profile: PersonaProfile, goal: GoalSpec) -> Planner:
    return HeuristicPlanner(profile, goal)


class BrowserRunner:
    def __init__(self, cfg: Optional[RunnerConfig] = None, planner_factory: PlannerFactory = default_planner,
                 enrichers: Optional[list[Enricher]] = None) -> None:
        self.cfg = cfg or RunnerConfig()
        self.planner_factory = planner_factory
        self.enrichers = enrichers or []
        self._sem: Optional[asyncio.Semaphore] = None

    # ------------------------------------------------------------------- public

    async def run(self, run: dict, publish: Publish, persona_labels: dict[str, str]) -> dict[str, Any]:
        """Execute the whole run. Mutates ``run`` (agents, issues) and returns the facts the summary needs."""
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:  # pragma: no cover
            raise BrowserUnavailable("playwright is not installed (pip install playwright)") from exc

        if self._sem is None:
            self._sem = asyncio.Semaphore(self.cfg.max_parallel_browsers)
        recorder = RunRecorder(run["id"], self.cfg.runs_dir, self.cfg.jpeg_quality)
        goal = goal_for(run["goal"])
        agents = {a["persona"]: a for a in run["agents"]}
        live_codes: set[str] = set()

        async def emit(kind: str, payload: dict[str, Any]) -> None:
            if kind == "step":
                rec: StepRecord = payload["record"]
                agent = agents[payload["persona"]]
                total = max(goal.expected_steps + 3, rec.index + 1)
                agent["status"] = "running"
                agent["current_step"] = rec.index
                agent["current_action"] = rec.action
                agent["progress"] = min(95, int(rec.index * 100 / total))
                event = {
                    "run_id": run["id"], "agent_id": agent["id"], "persona": payload["persona"],
                    "step": rec.index, "total_steps": total, "label": rec.label, "action": rec.action,
                    "ok": rec.ok, "url": rec.url, "duration_ms": rec.duration_ms, "reason": rec.reason,
                }
                if rec.error:
                    event["error"] = rec.error
                if rec.screenshot:
                    event["screenshot_url"] = recorder.public_path(rec.screenshot)
                publish("step", event)
                publish("agent_update", dict(agent))
            elif kind == "finding":
                f: Finding = payload["finding"]
                if f.code in live_codes:
                    return
                live_codes.add(f.code)
                issue = build_issue(f.code, [f], persona_labels, set())
                publish("issue_found", {"run_id": run["id"], "issue": self._public(issue, recorder)})

        try:
            pw_cm = async_playwright()
            pw = await pw_cm.start()
        except Exception as exc:  # pragma: no cover
            raise BrowserUnavailable(f"could not start Playwright: {exc}") from exc

        try:
            try:
                browser = await pw.chromium.launch(headless=self.cfg.headless, slow_mo=self.cfg.slow_mo_ms or None)
            except Exception as exc:
                raise BrowserUnavailable(
                    f"Chromium could not start ({str(exc).splitlines()[0][:120]}). "
                    "Run: python -m playwright install chromium") from exc
            try:
                outcomes = await self._run_agents(run, goal, browser, pw.devices, recorder, emit, persona_labels)
            finally:
                await browser.close()
        finally:
            await pw.stop()

        return await self._finish(run, goal, outcomes, recorder, persona_labels)

    # ----------------------------------------------------------------- internals

    async def _run_agents(self, run, goal, browser, devices, recorder, emit, persona_labels) -> list[AgentOutcome]:
        async def one(persona: str) -> AgentOutcome:
            profile = profile_for(persona)
            async with self._sem:  # type: ignore[union-attr]
                session = AgentSession(
                    browser=browser, devices=devices, profile=profile, goal=goal, cfg=self.cfg, recorder=recorder,
                    planner=self.planner_factory(profile, goal), url=run["url"], emit=emit,
                    persona_label=persona_labels.get(persona, persona))
                return await session.run()

        results = await asyncio.gather(*(one(p) for p in run["personas"]), return_exceptions=True)
        outcomes: list[AgentOutcome] = []
        for persona, res in zip(run["personas"], results):
            if isinstance(res, BaseException):
                outcomes.append(AgentOutcome(persona=persona, reason="agent crashed", error=f"{type(res).__name__}: {res}"[:200]))
            else:
                outcomes.append(res)
        return outcomes

    async def _finish(self, run, goal, outcomes: list[AgentOutcome], recorder: RunRecorder,
                      persona_labels: dict[str, str]) -> dict[str, Any]:
        failed = {o.persona for o in outcomes if not o.goal_reached}
        by_code: dict[str, list[Finding]] = defaultdict(list)
        for o in outcomes:
            for f in o.findings:
                by_code[f.code].append(f)

        issues = [build_issue(code, fs, persona_labels, failed) for code, fs in by_code.items()]
        for enrich in self.enrichers:
            result = enrich(issues, outcomes, run)
            issues = await result if inspect.isawaitable(result) else result
        issues.sort(key=lambda i: (SEVERITY_ORDER.index(i["severity"]), -i["occurrences"], i["code"]))
        run["issues"] = [self._public(i, recorder) for i in issues]

        for agent in run["agents"]:
            o = next((x for x in outcomes if x.persona == agent["persona"]), None)
            agent["goal_reached"] = bool(o and o.goal_reached)
            agent["note"] = (o.reason if o else "") or ""
            if o and o.error:
                agent["error"] = o.error

        done_steps = [o.task_steps for o in outcomes if o.goal_reached] or [o.task_steps for o in outcomes]
        facts = {
            "tasks_completed": sum(1 for o in outcomes if o.goal_reached),
            "tasks_total": len(outcomes),
            "avg_steps": round(sum(done_steps) / len(done_steps), 1) if done_steps else 0.0,
            "failed_personas": failed,
            "max_steps": max((len(o.steps) for o in outcomes), default=1),
        }
        recorder.save_json("run.json", {
            "run_id": run["id"], "url": run["url"], "goal": run["goal"], "issues": run["issues"],
            "facts": {**facts, "failed_personas": sorted(failed)},
            "outcomes": [{"persona": o.persona, "goal_reached": o.goal_reached, "reason": o.reason, "error": o.error,
                          "task_steps": o.task_steps, "elapsed_s": o.elapsed_s} for o in outcomes],
        })
        return facts

    @staticmethod
    def _public(issue: dict, recorder: RunRecorder) -> dict:
        out = {k: v for k, v in issue.items() if k != "screenshot_path"}
        shot = issue.get("screenshot_path")
        # no real screenshot (e.g. a console error): the API serves a generated wireframe card instead
        out["screenshot_url"] = recorder.public_path(shot) if shot else f"/static/shots/{issue['code']}.svg"
        out["has_screenshot"] = bool(shot)
        return out
