"""Orchestrator (Member 3) - a LangGraph state graph on top of Kareem's BrowserRunner.

    START -> decide_mode -> run_agents -> quality_gate --(ai run broke)--> run_agents (rule-based retry)
                                                      \\-(ok)-----------> report -> END

* decide_mode   : AI agents (Gemini) if a key is configured, otherwise Kareem's rule-based agents.
* run_agents    : distributes the work - one browser + one persona agent per persona, in parallel
                  (Kareem's runner), each agent's brain = our LLMPlanner; the Main Analysis Agent runs as
                  the runner's enricher once all agents finished.
* quality_gate  : if every AI agent crashed (e.g. Gemini down at the worst moment), run again rule-based
                  so the user still gets a real report.
* report        : attaches what the AI did (calls, fallbacks, frustration per persona) to the run.

LangGraph is optional at runtime: if it is not installed, the same node functions run in the same order.
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional, TypedDict

from ..browser.planner import HeuristicPlanner
from .analyst import MainAnalysisAgent
from .config import settings
from .llm import BaseLLM, GeminiLLM, LLMError
from .planner import LLMPlanner

log = logging.getLogger("humanpath.ai.orchestrator")

try:
    from langgraph.graph import END, START, StateGraph

    HAS_LANGGRAPH = True
except ImportError:  # pragma: no cover
    HAS_LANGGRAPH = False


class RunState(TypedDict, total=False):
    run: dict
    publish: Callable[[str, dict], None]
    labels: dict[str, str]
    runner: Any
    mode: str                 # "ai" | "rules"
    attempts: int
    facts: dict
    planners: dict
    error: Optional[str]
    path: list[str]


class AIOrchestrator:
    def __init__(self, llm: Optional[BaseLLM] = None) -> None:
        self.llm = llm
        if self.llm is None and settings.enabled:
            try:
                self.llm = GeminiLLM(settings.gemini_api_key)
            except LLMError as e:
                log.warning("AI disabled: %s", e)
        self.analyst = MainAnalysisAgent(self.llm)
        self.graph = self._build() if HAS_LANGGRAPH else None

    # --------------------------------------------------------------- public
    @property
    def ai_enabled(self) -> bool:
        return self.llm is not None

    def status(self) -> dict:
        return {"ai": "gemini" if self.ai_enabled else "off (rule-based agents)",
                "agent_model": settings.agent_model if self.ai_enabled else None,
                "analyst_model": settings.analyst_model if self.ai_enabled else None,
                "orchestrator": "langgraph" if self.graph is not None else "sequential",
                "llm_usage": dict(self.llm.usage) if self.llm else {}}

    async def run(self, runner, run: dict, publish, labels: dict[str, str]) -> dict:
        """Same signature/return as BrowserRunner.run, so the Engine can call either."""
        state: RunState = {"run": run, "publish": publish, "labels": labels, "runner": runner,
                           "attempts": 0, "planners": {}, "path": []}
        if self.graph is not None:
            state = await self.graph.ainvoke(state)
        else:
            state.update(await self.decide_mode(state))
            while True:
                state.update(await self.run_agents(state))
                state.update(await self.quality_gate(state))
                if self.after_gate(state) == "report":
                    break
            state.update(await self.report(state))
        if state.get("error") and not state.get("facts"):
            raise RuntimeError(state["error"])
        return state["facts"]

    # ---------------------------------------------------------------- graph
    def _build(self):
        g = StateGraph(RunState)
        g.add_node("decide_mode", self.decide_mode)
        g.add_node("run_agents", self.run_agents)
        g.add_node("quality_gate", self.quality_gate)
        g.add_node("report", self.report)
        g.add_edge(START, "decide_mode")
        g.add_edge("decide_mode", "run_agents")
        g.add_edge("run_agents", "quality_gate")
        g.add_conditional_edges("quality_gate", self.after_gate, {"retry": "run_agents", "report": "report"})
        g.add_edge("report", END)
        return g.compile()

    # ---------------------------------------------------------------- nodes
    async def decide_mode(self, state: RunState) -> dict:
        mode = "ai" if self.ai_enabled else "rules"
        log.info("run %s: %s agents", state["run"].get("id"), mode)
        return {"mode": mode, "path": state.get("path", []) + [f"decide_mode:{mode}"]}

    async def run_agents(self, state: RunState) -> dict:
        runner, run = state["runner"], state["run"]
        planners: dict[str, LLMPlanner] = {}
        saved = (runner.planner_factory, runner.enrichers, runner.cfg.agent_timeout_s)
        if state["mode"] == "ai":
            def factory(profile, goal):
                p = LLMPlanner(profile, goal, self.llm)
                planners[profile.id] = p
                return p

            async def enrich(issues, outcomes, run_):
                return await self.analyst.enrich(issues, outcomes, run_, planners)

            runner.planner_factory = factory
            runner.enrichers = list(saved[1]) + [enrich]
            runner.cfg.agent_timeout_s = max(runner.cfg.agent_timeout_s, settings.agent_timeout_s)
        else:
            runner.planner_factory = lambda profile, goal: HeuristicPlanner(profile, goal)
        try:
            facts = await runner.run(run, state["publish"], state["labels"])
            error = None
        except Exception as e:  # BrowserUnavailable is handled by the Engine: re-raise it untouched
            if type(e).__name__ == "BrowserUnavailable":
                raise
            log.exception("agents failed")
            facts, error = None, f"{type(e).__name__}: {e}"[:300]
        finally:
            runner.planner_factory, runner.enrichers, runner.cfg.agent_timeout_s = saved
        return {"facts": facts, "planners": planners, "error": error, "attempts": state.get("attempts", 0) + 1,
                "path": state.get("path", []) + [f"run_agents:{state['mode']}"]}

    async def quality_gate(self, state: RunState) -> dict:
        broken = state.get("facts") is None
        if not broken and state["mode"] == "ai":
            agents = state["run"].get("agents", [])
            broken = bool(agents) and all(a.get("error") for a in agents)
        if broken and state["mode"] == "ai" and state.get("attempts", 0) < 2:
            log.warning("AI run unusable (%s) -> retrying with rule-based agents", state.get("error"))
            state["run"]["ai_note"] = "The AI agents failed, so this run was repeated with rule-based agents."
            return {"mode": "rules", "path": state.get("path", []) + ["quality_gate:retry"]}
        return {"path": state.get("path", []) + ["quality_gate:ok"]}

    @staticmethod
    def after_gate(state: RunState) -> str:
        last = (state.get("path") or [""])[-1]
        return "retry" if last == "quality_gate:retry" else "report"

    async def report(self, state: RunState) -> dict:
        run = state["run"]
        planners = state.get("planners") or {}
        run["ai"] = {
            "mode": state["mode"],
            "orchestrator": "langgraph" if self.graph is not None else "sequential",
            "graph_path": state.get("path", []) + ["report"],
            "agents": {p: pl.stats for p, pl in planners.items()},
            "analyst": self.analyst.last,
            "llm_usage": dict(self.llm.usage) if self.llm else {},
        }
        # the agents' own words, for the report timeline
        for agent in run.get("agents", []):
            pl = planners.get(agent.get("persona"))
            if pl:
                agent["thoughts"] = pl.thoughts[-12:]
                agent["frustration"] = pl.stats["avg_frustration"]
        return {"path": state.get("path", []) + ["report"]}
