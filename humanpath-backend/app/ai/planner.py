"""LLMPlanner: the persona agent's brain, plugged into Kareem's browser engine.

Kareem's AgentSession calls ``await planner.next_action(ctx)`` before every step. We:
  1. describe the page the way THIS persona perceives it (keyboard users only see tabbable controls,
     a skimming user reads less text),
  2. ask Gemini what the person does next (+ what bothers them, + frustration 0-10),
  3. validate the answer (the element id must exist, no card fields, success needs visible proof),
  4. return an ``Action``.
If Gemini fails or answers nonsense, that single step is done by Kareem's ``HeuristicPlanner``, so the run
never stops. After ``AI_MAX_FAILURES`` failures in a row the agent stays rule-based for the rest of the run.

Persona patience is measured in *user* time: seconds spent waiting for Gemini are not counted, otherwise a
slow API would make the impatient mobile persona give up for the wrong reason.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import time
from typing import TYPE_CHECKING, Any, Optional

from ..browser.models import Action, Observation
from ..browser.planner import HeuristicPlanner, PlannerContext, fake_value
from .config import settings
from .llm import BaseLLM, LLMError
from .prompts import AGENT_SYSTEM, mind_for

if TYPE_CHECKING:
    from ..browser.config import GoalSpec, PersonaProfile

log = logging.getLogger("humanpath.ai.planner")

ALLOWED = {"click", "type", "select", "check", "scroll", "press", "back", "wait", "finish"}
NEEDS_TARGET = {"click", "type", "select", "check"}
VISIBLE_EFFECTS = ("url_changed", "mutated", "popup", "download", "scrolled", "focus_changed")


class LLMPlanner:
    def __init__(self, profile: "PersonaProfile", goal: "GoalSpec", llm: BaseLLM) -> None:
        self.profile, self.goal, self.llm = profile, goal, llm
        self.mind = mind_for(profile.id)
        self.fallback = HeuristicPlanner(profile, goal)   # same uid/password -> consistent test data
        self.system = AGENT_SYSTEM.format(name=self.mind.name, behaviour=self.mind.behaviour,
                                          watch_for=self.mind.watch_for, goal=goal.label)
        self.notes: list[dict] = []          # what the persona reported -> becomes "AI-" issues
        self.thoughts: list[dict] = []       # step -> thought, for the report timeline
        self.frustration: list[int] = []
        self.filled: dict[str, str] = {}     # element id -> value typed (ids are stable within a page)
        self.llm_seconds = 0.0
        self.llm_steps = 0
        self.fallback_steps = 0
        self.failures_in_row = 0
        self.disabled = False
        self.start_url = ""

    # ------------------------------------------------------------------ public
    async def next_action(self, ctx: PlannerContext) -> Action:
        self.start_url = ctx.start_url
        user_elapsed = max(0.0, ctx.elapsed_s - self.llm_seconds)
        if ctx.step > self.profile.max_steps:
            return self._finish(False, f"did not finish within {self.profile.max_steps} steps")
        if user_elapsed > self.profile.patience_s:
            return self._finish(False, f"gave up after {int(user_elapsed)}s (patience limit for this persona)")
        if self.disabled:
            return await self._rule_based(ctx, user_elapsed)

        t0 = time.monotonic()
        try:
            answer = await self.llm.json(self.system, self._prompt(ctx), model=settings.agent_model, purpose="agent")
            action = self._to_action(answer, ctx)
        except (LLMError, ValueError, TypeError, KeyError) as e:
            action = None
            log.warning("[%s] LLM step %s unusable: %s", self.profile.id, ctx.step, e)
        finally:
            self.llm_seconds += time.monotonic() - t0

        if action is None:
            self.failures_in_row += 1
            if self.failures_in_row >= settings.max_llm_failures:
                self.disabled = True
                log.warning("[%s] switching to rule-based planner for the rest of the run", self.profile.id)
            return await self._rule_based(ctx, user_elapsed)
        self.failures_in_row = 0
        self.llm_steps += 1
        return action

    @property
    def stats(self) -> dict[str, Any]:
        fr = self.frustration
        return {"llm_steps": self.llm_steps, "fallback_steps": self.fallback_steps,
                "llm_seconds": round(self.llm_seconds, 1), "switched_to_rules": self.disabled,
                "avg_frustration": round(sum(fr) / len(fr), 1) if fr else None,
                "max_frustration": max(fr) if fr else None}

    # ------------------------------------------------------------------ helpers
    async def _rule_based(self, ctx: PlannerContext, user_elapsed: float) -> Action:
        self.fallback_steps += 1
        return await self.fallback.next_action(dataclasses.replace(ctx, elapsed_s=user_elapsed))

    def _finish(self, reached: bool, reason: str, meta: Optional[dict] = None) -> Action:
        return Action("finish", label="Task finished" if reached else "Giving up", reason=reason,
                      goal_reached=reached, meta={"reason": reason, **(meta or {})})

    def _visible_elements(self, obs: Observation) -> list[dict]:
        els = [e for e in obs.elements if not e.get("disabled") or e.get("isField")]
        if self.mind.keyboard_only:
            els = [e for e in els if e.get("tabbable")]
        return els[:45]

    def _prompt(self, ctx: PlannerContext) -> str:
        obs = ctx.obs
        lines = []
        for e in self._visible_elements(obs):
            kind = e.get("role") or (f"{e['tag']}[{e['type']}]" if e.get("type") else e["tag"])
            parts = [f"[{e['id']}] {kind}"]
            name = (e.get("name") or "").strip()
            text = (e.get("text") or "").strip()
            if name:
                parts.append(f'name="{name[:60]}"')
            if text and text != name:
                parts.append(f'text="{text[:60]}"')
            if e.get("placeholder"):
                parts.append(f'placeholder="{e["placeholder"][:40]}"')
            if not name and not text:
                parts.append("(no name)")
            if e.get("isField"):
                if e["id"] in self.filled:
                    parts.append("(filled)")
                elif not e.get("payment"):
                    suggestion = fake_value(e, self.fallback.uid, self.fallback.password)
                    if suggestion:
                        parts.append(f'SUGGESTED="{suggestion}"')
                if e.get("payment"):
                    parts.append("(card/payment field - do not fill)")
            if e.get("required"):
                parts.append("required")
            if e.get("disabled"):
                parts.append("disabled")
            if not e.get("inView"):
                parts.append("(off-screen)")
            rect = e.get("rect") or {}
            if rect and (rect.get("w", 99) < 24 or rect.get("h", 99) < 24):
                parts.append(f"(tiny {rect.get('w')}x{rect.get('h')}px)")
            lines.append("  " + " ".join(parts))

        history = []
        for s in ctx.history[-8:]:
            seen = any(s.effects.get(k) for k in VISIBLE_EFFECTS) if s.effects else False
            res = "ok" if s.ok and seen else ("ok, but nothing visible changed" if s.ok else f"FAILED: {s.error}")
            history.append(f"{s.index}. {s.label} -> {res}")
        text = obs.text[: self.mind.text_budget]
        if len(obs.text) > self.mind.text_budget:
            text += " ...(you stopped reading here)"
        return (
            f"STEP {ctx.step} of at most {self.profile.max_steps}\n"
            f"WHAT YOU DID SO FAR:\n" + ("\n".join(history) or "(nothing yet)") + "\n"
            f"ISSUES YOU ALREADY REPORTED: {[n['title'] for n in self.notes] or 'none'}\n\n"
            f"PAGE: {obs.url}\nTITLE: {obs.title}\nTEXT YOU SEE: {text}\n"
            f"CONTROLS YOU CAN USE{' WITH THE KEYBOARD' if self.mind.keyboard_only else ''}:\n" + "\n".join(lines)
        )

    def _proof_of_success(self, ctx: PlannerContext) -> bool:
        obs = ctx.obs
        return bool(self.goal.success_text.search(obs.text or "") or self.goal.success_text.search(obs.title or "")
                    or (obs.url != ctx.start_url and self.goal.success_url.search(obs.url or "")))

    def _to_action(self, answer: Any, ctx: PlannerContext) -> Optional[Action]:
        if not isinstance(answer, dict):
            return None
        a = answer.get("action") or {}
        kind = str(a.get("type", "")).lower().strip()
        if kind not in ALLOWED:
            return None
        thought = str(answer.get("thought", ""))[:300]
        try:
            self.frustration.append(max(0, min(10, int(answer.get("frustration", 0) or 0))))
        except (TypeError, ValueError):
            pass
        self.thoughts.append({"step": ctx.step, "thought": thought})
        self._collect_issues(answer.get("issues") or [], ctx)

        obs = ctx.obs
        target = str(a.get("target") or "").strip() or None
        el = obs.el(target)
        if kind in NEEDS_TARGET:
            if el is None:
                return None                      # hallucinated id -> rule-based step instead
            if self.mind.keyboard_only and not el.get("tabbable"):
                return None
            if el.get("payment"):
                return self._finish(True, "reached the payment step; stopped before entering card details",
                                    meta={"stopped_at_payment": True})

        if kind == "finish":
            claimed = bool(a.get("success"))
            reason = str(a.get("reason") or thought or "")[:200]
            if claimed and not self._proof_of_success(ctx):
                self.notes.append({"title": "No clear confirmation that the task worked",
                                   "description": f"I thought I was done but the page never confirmed it ({reason}).",
                                   "category": "content", "severity": "medium", "step": ctx.step, "url": obs.url})
                return self._finish(False, f"unsure it worked: {reason}")
            return self._finish(claimed, reason)

        name = (el.get("name") or el.get("text") or "") if el else ""
        label = {"click": f'Clicking "{name[:40]}"', "type": f'Typing into "{name[:40]}"',
                 "select": f'Choosing an option in "{name[:40]}"', "check": f'Ticking "{name[:40]}"',
                 "scroll": "Scrolling", "press": f"Pressing {a.get('text') or 'Enter'}", "back": "Going back",
                 "wait": "Waiting"}[kind]
        text = a.get("text")
        if kind == "type":
            text = str(text if text is not None else "")
            if not text:
                text = fake_value(el, self.fallback.uid, self.fallback.password) or "Test"
            self.filled[el["id"]] = text
        goal_click = kind == "click" and bool(el) and (
            bool(el.get("isSubmit")) or bool(self.goal.cta.search(name or "")))
        if kind == "click" and goal_click and not ctx.allow_submit and el.get("isSubmit"):
            return self._finish(False, "submitting forms is disabled on this server")
        kw: dict[str, Any] = {}
        if kind == "scroll":
            kw["dy"] = -600 if str(text or "").lower() == "up" else 600
        if kind == "press":
            kw["key"] = str(text or "Enter")
        if kind == "wait":
            kw["dy"] = 1500
        return Action(kind, label=label, target=target if kind in NEEDS_TARGET else None,
                      text=str(text) if kind in ("type", "select") else None, reason=thought,
                      goal_click=goal_click, meta={"ai": True}, **kw)

    def _collect_issues(self, issues: list, ctx: PlannerContext) -> None:
        known = {n["title"].lower() for n in self.notes}
        for it in issues[:3]:
            if not isinstance(it, dict):
                continue
            title = str(it.get("title", "")).strip()[:90]
            if not title or title.lower() in known:
                continue
            known.add(title.lower())
            el = ctx.obs.el(str(it.get("target") or "")) if it.get("target") else None
            self.notes.append({
                "title": title, "description": str(it.get("description", ""))[:400],
                "category": str(it.get("category", "usability")).lower(),
                "severity": str(it.get("severity", "medium")).lower(),
                "step": ctx.step, "url": ctx.obs.url,
                "element": (el.get("name") or el.get("text") or el.get("sel")) if el else "",
                "selector": el.get("sel", "") if el else "",
            })


def summarize_context(ctx: PlannerContext) -> str:  # handy for debugging in a REPL
    return json.dumps(ctx.obs.summary(), ensure_ascii=False)[:2000]
