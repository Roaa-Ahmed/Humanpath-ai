"""Decides the next action for one persona.

``Planner`` is the integration point with Member 3 (AI Agents). The default
``HeuristicPlanner`` works with no LLM and no API key, so the whole pipeline runs
today. Member 3 can ship an ``LLMPlanner`` with the same ``next_action`` method and
pass a ``planner_factory`` to ``BrowserRunner``; nothing else has to change.

Contract:
  * input  -> PlannerContext (persona profile, goal, the latest Observation, history)
  * output -> one Action. ``target`` is a ``data-hp-id`` taken from ctx.obs.elements.
  * return Action("finish", goal_reached=True/False, meta={"reason": "..."}) to stop.
"""

from __future__ import annotations

import random
import re
import uuid
from dataclasses import dataclass, field
from typing import Any, Optional, Protocol
from urllib.parse import urlparse

from .config import GoalSpec, PersonaProfile
from .models import Action, Observation, StepRecord

_GENERIC_LINK = re.compile(r"learn more|read more|more info|click here|details|about|more\b|المزيد", re.I)
_SEARCHY = re.compile(r"search|find|query|بحث", re.I)
_SKIP_FIELD = re.compile(r"coupon|promo|voucher|discount|captcha|honeypot", re.I)
_TERMS = re.compile(r"terms|agree|accept|consent|privacy|policy|شروط|أوافق", re.I)
NONSENSE_QUERY = "zzqxv91kt"


@dataclass
class PlannerContext:
    profile: PersonaProfile
    goal: GoalSpec
    obs: Observation
    history: list[StepRecord]
    step: int
    start_url: str
    elapsed_s: float
    allow_submit: bool = True
    scratch: dict[str, Any] = field(default_factory=dict)  # free space for a planner's own notes


class Planner(Protocol):
    async def next_action(self, ctx: PlannerContext) -> Action: ...


def fake_value(el: dict, uid: str, password: str) -> Optional[str]:
    """Synthetic data only. example.com / 555 numbers are reserved for testing."""
    kind = el["type"] or "text"
    hint = f"{el['fname']} {el['fid']} {el['placeholder']} {el['name']} {el['autocomplete']}".lower()
    if kind == "password" or "password" in hint:
        return password
    if kind == "email" or re.search(r"e-?mail", hint):
        return f"humanpath.test+{uid}@example.com"
    if kind == "tel" or re.search(r"phone|mobile|\btel\b", hint):
        return "+15555550123"
    if kind == "url":
        return "https://example.com"
    if kind == "number":
        return "1"
    if kind == "date":
        return "1990-01-01"
    if re.search(r"first.?name|given", hint):
        return "Alex"
    if re.search(r"last.?name|family|surname", hint):
        return "Tester"
    if re.search(r"user.?name|handle|nickname", hint):
        return f"alex_tester_{uid}"
    if re.search(r"full.?name|\bname\b|الاسم", hint):
        return "Alex Tester"
    if re.search(r"zip|postal|post.?code", hint):
        return "12345"
    if re.search(r"city|town", hint):
        return "Testville"
    if re.search(r"address|street", hint):
        return "1 Test Street"
    if el["tag"] == "textarea" or re.search(r"message|comment|note|description", hint):
        return "Hello, this is an automated usability test."
    return "Test"


class HeuristicPlanner:
    """Rule-based persona behaviour. One instance per agent (it keeps state)."""

    def __init__(self, profile: PersonaProfile, goal: GoalSpec) -> None:
        self.profile, self.goal = profile, goal
        self.uid = uuid.uuid4().hex[:6]
        self.password = "Hp!Test-2468-xQ"
        self.queue: list[Action] = []
        self.queue_url: Optional[str] = ""
        self.pending_goal_click = False
        self.pending_label = ""
        self.prelude_done = False
        self.clicked: set[str] = set()
        self.goal_clicks = 0
        self.cta_scrolls = 0
        self.empty_waits = 0
        self.probed: set[str] = set()
        self.filled: set[str] = set()
        self.submitted_at: Optional[str] = None
        self.submit_count = 0
        self.search_stage = 0
        self.wizard_clicks = 0
        self.rng = random.Random(self.uid)

    # ------------------------------------------------------------------ public

    async def next_action(self, ctx: PlannerContext) -> Action:
        obs = ctx.obs
        # the previous action was the main button and it did not work: the visitor is stuck here
        if self.pending_goal_click:
            self.pending_goal_click = False
            last = ctx.history[-1] if ctx.history else None
            if last is not None and not last.ok:
                self.queue = []
                return self._finish(False, f"\"{self.pending_label}\" could not be used ({last.error or 'it failed'})",
                                    meta={"blocked_cta": True})
        if self.queue and (self.queue_url is None or self.queue_url == obs.url):
            return self.queue.pop(0)
        self.queue = []

        if ctx.elapsed_s > self.profile.patience_s:
            return self._finish(False, f"gave up after {int(ctx.elapsed_s)}s (patience limit for this persona)")
        if ctx.step >= self.profile.max_steps:
            return self._finish(False, f"did not finish within {self.profile.max_steps} steps")
        done = self._success(ctx)
        if done:
            return self._finish(True, done)
        if not obs.elements and len(obs.text) < 20 and self.empty_waits < 2:
            self.empty_waits += 1
            return Action("wait", label="Waiting for the page to render", dy=1500, reason="the page is still empty")

        if not self.prelude_done:
            self.prelude_done = True
            pre = self._prelude(ctx)
            if pre:
                self.queue, self.queue_url = pre[1:], None  # prelude steps may change the page (wrong turn, back)
                return pre[0]

        kind = self.goal.kind
        if kind == "search":
            return self._search(ctx)
        if kind == "wizard":
            return self._wizard(ctx)
        return self._form_goal(ctx)

    # ----------------------------------------------------------------- prelude

    def _prelude(self, ctx: PlannerContext) -> list[Action]:
        p, obs = self.profile, ctx.obs
        acts: list[Action] = []
        if p.keyboard_only:
            cta = self._best_cta(obs, self.goal, set())
            acts.append(Action("probe_keyboard", label="Pressing Tab to check keyboard focus",
                               meta={"cta_id": cta["id"] if cta else None, "max_tabs": 40},
                               reason="a keyboard-only visitor needs to see and reach every control"))
        elif p.explores_first:
            nav = [e for e in obs.clickables() if e["tag"] == "a" and e["href"] and not self._is_goal(e)][:4]
            for e in nav:
                acts.append(Action("hover", label="Trying to find where to start", target=e["id"],
                                   reason="looking at menu items before deciding"))
            wrong = self._wrong_turn(obs, ctx.start_url)
            if wrong:
                acts.append(Action("click", label="Opening a page by mistake", target=wrong["id"],
                                   meta={"probe": "wrong_turn", "expected_url": obs.url},
                                   reason=f"\"{wrong['name'][:30]}\" looks like it could be the right way"))
                acts.append(Action("back", label="Returning to the previous page",
                                   meta={"expected_url": obs.url}, reason="realised this is not the right page"))
        elif p.touch:
            acts.append(Action("scroll", label="Thumbing through the first screen", dy=300,
                               reason="quick look for the main button"))
        elif p.reads_hero:
            acts.append(Action("scroll", label="Reading the hero section", dy=400,
                               reason="a new visitor reads the first screen before acting"))
        return acts

    def _wrong_turn(self, obs: Observation, start_url: str) -> Optional[dict]:
        host = urlparse(start_url).hostname
        for e in obs.clickables():
            if e["tag"] != "a" or not e["href"] or e["href"].startswith(("#", "mailto:", "tel:", "javascript:")):
                continue
            if self._is_goal(e):
                continue
            h = urlparse(e["href"]).hostname
            if h and host and h != host:
                continue
            if _GENERIC_LINK.search(e["name"] or ""):
                return e
        return None

    # ----------------------------------------------------------------- success

    def _success(self, ctx: PlannerContext) -> Optional[str]:
        obs, g = ctx.obs, ctx.goal
        if g.kind == "form" and self.submitted_at is not None:
            if obs.url != self.submitted_at:
                return "the form was accepted and the page moved on"
            if g.success_text.search(obs.text):
                return "a confirmation message appeared"
            if not self._open_forms(obs):
                return "the form was accepted and disappeared"
        if g.kind == "search" and self.search_stage >= 3:
            return "search flow completed"
        return None

    # ------------------------------------------------------------- goal: forms

    def _open_forms(self, obs: Observation) -> list[dict]:
        forms = []
        for f in obs.forms:
            fields = [e for e in obs.form_fields(f["index"]) if not e["disabled"] and e["type"] not in ("search", "hidden")]
            if f.get("visible") and fields:
                forms.append(f)
        return forms

    def _form_goal(self, ctx: PlannerContext) -> Action:
        obs, goal = ctx.obs, ctx.goal
        forms = self._open_forms(obs)
        if forms:
            form = max(forms, key=lambda f: len(obs.form_fields(f["index"])))
            return self._handle_form(ctx, form)

        cta = self._best_cta(obs, goal, self.clicked)
        if cta is None:
            if self.cta_scrolls < 3:
                self.cta_scrolls += 1
                return Action("scroll", label="Looking for a primary action", dy=600,
                              reason="no matching button on screen, scrolling to look further")
            return self._finish(False, f"no way to {goal.label.lower()} was found on the page",
                                meta={"no_cta": True})
        if self.goal_clicks >= 5:
            return self._finish(False, "five clicks later there was still no form to complete")
        self.clicked.add(cta["id"])
        self.clicked.add((cta["name"] or "").lower())
        self.goal_clicks += 1
        self.pending_goal_click, self.pending_label = True, (cta["name"] or cta["text"])[:40]
        return Action("click", label="Clicking the main call to action", target=cta["id"], goal_click=True,
                      reason=f"\"{(cta['name'] or cta['text'])[:40]}\" matches the goal", meta={"is_cta": True})

    def _handle_form(self, ctx: PlannerContext, form: dict) -> Action:
        obs = ctx.obs
        key = f"{obs.url}#{form['index']}"
        fields = [e for e in obs.form_fields(form["index"]) if not e["disabled"]]
        submit = obs.el(form.get("submit")) or next(
            (e for e in obs.clickables() if e["formIndex"] == form["index"] and e["tag"] == "button"), None)

        if form.get("hasPayment"):
            return self._finish(True, "reached the payment step; stopped before entering card details",
                                meta={"stopped_at_payment": True})

        required = [e for e in fields if e["required"]]
        if (key not in self.probed and submit and ctx.allow_submit and required
                and not all(e["type"] == "search" for e in fields)):
            self.probed.add(key)
            return Action("probe_form", label="Submitting the form empty to see the errors", target=submit["id"],
                          reason="checking how the site explains a mistake")

        todo: list[Action] = []
        seen_radio: set[str] = set()
        for e in fields:
            if e["id"] in self.filled or e["type"] in ("hidden", "file", "submit", "button", "image", "search"):
                continue
            self.filled.add(e["id"])
            if _SKIP_FIELD.search(f"{e['fname']} {e['fid']} {e['placeholder']}") and not e["required"]:
                continue
            if e["tag"] == "select":
                todo.append(Action("select", label="Choosing an option", target=e["id"], reason=e["name"][:40]))
            elif e["type"] == "checkbox":
                if e["required"] or _TERMS.search(f"{e['name']} {e['fname']} {e['fid']}"):
                    todo.append(Action("check", label="Accepting the terms", target=e["id"], reason=e["name"][:40]))
            elif e["type"] == "radio":
                if e["fname"] not in seen_radio:
                    seen_radio.add(e["fname"])
                    todo.append(Action("check", label="Choosing an option", target=e["id"], reason=e["name"][:40]))
            else:
                value = fake_value(e, self.uid, self.password)
                if value:
                    todo.append(Action("type", label="Filling in the form", target=e["id"], text=value,
                                       reason=f"{(e['name'] or e['placeholder'] or e['fname'])[:40]} (test data)"))
        if todo:
            self.queue, self.queue_url = todo[1:], obs.url
            return todo[0]

        if not ctx.allow_submit:
            return self._finish(True, "form filled in; submitting is disabled for this run")
        if self.submit_count >= 1:
            return self._finish(False, "the form was submitted but the page did not move on")
        self.submit_count += 1
        self.submitted_at = obs.url
        if submit:
            return Action("click", label="Submitting the form", target=submit["id"], goal_click=True,
                          reason="all fields are filled in", meta={"is_submit": True})
        return Action("press", label="Submitting the form", key="Enter", reason="no submit button found; pressing Enter",
                      meta={"is_submit": True})

    # ------------------------------------------------------------ goal: search

    def _search_input(self, obs: Observation) -> Optional[dict]:
        for e in obs.elements:
            if e["isField"] and not e["disabled"] and (
                    e["type"] == "search" or e["role"] in ("searchbox", "combobox")
                    or _SEARCHY.search(f"{e['fname']} {e['fid']} {e['placeholder']} {e['name']}")):
                return e
        return None

    def _search(self, ctx: PlannerContext) -> Action:
        obs = ctx.obs
        box = self._search_input(obs)
        if box is None:
            opener = self._best_cta(obs, ctx.goal, self.clicked)
            if opener and self.goal_clicks < 2:
                self.goal_clicks += 1
                self.clicked.add(opener["id"])
                return Action("click", label="Opening the search", target=opener["id"], goal_click=True,
                              reason="no search box visible, trying the search button")
            return self._finish(False, "no search box was found", meta={"no_cta": True})
        if self.search_stage == 0:
            self.search_stage = 1
            self.queue, self.queue_url = [Action("press", key="Enter", label="Running the search",
                                                 reason="submit the query")], obs.url
            return Action("type", label="Typing a search", target=box["id"], text="test", reason="a normal query")
        if self.search_stage == 1:
            self.search_stage = 2
            self.queue, self.queue_url = [Action("press", key="Enter", label="Searching for something that does not exist",
                                                 meta={"probe": "empty_search"},
                                                 reason="a mistyped query should still lead somewhere")], obs.url
            return Action("type", label="Mistyping a search on purpose", target=box["id"], text=NONSENSE_QUERY,
                          reason="checking the empty-results page")
        self.search_stage = 3
        return self._finish(True, "search flow completed")

    # ----------------------------------------------------------- goal: wizard

    def _wizard(self, ctx: PlannerContext) -> Action:
        obs = ctx.obs
        forms = self._open_forms(obs)
        if forms:
            return self._handle_form(ctx, max(forms, key=lambda f: len(obs.form_fields(f["index"]))))
        cta = self._best_cta(obs, ctx.goal, set())
        if cta is None or self.wizard_clicks >= 7:
            if self.wizard_clicks >= 2 or ctx.goal.success_text.search(obs.text):
                return self._finish(True, f"walked through {self.wizard_clicks} steps")
            return self._finish(False, "no way to start or continue the flow", meta={"no_cta": True})
        self.wizard_clicks += 1
        return Action("click", label="Moving to the next step", target=cta["id"], goal_click=True,
                      reason=f"\"{(cta['name'] or cta['text'])[:40]}\"", meta={"is_cta": True, "wizard": True})

    # ---------------------------------------------------------------- helpers

    def _is_goal(self, el: dict) -> bool:
        label = el["name"] or el["text"]
        return bool(label and self.goal.cta.search(label))

    @staticmethod
    def _best_cta(obs: Observation, goal: GoalSpec, exclude: set[str]) -> Optional[dict]:
        hits = obs.find_by_pattern(goal.cta, exclude)
        if not hits:
            return None

        def score(e: dict) -> float:
            label = (e["name"] or e["text"] or "").strip()
            s = 0.0
            if e["tag"] == "button" or e["role"] == "button" or re.search(r"btn|button|cta|primary", e["cls"], re.I):
                s += 8
            if e["isSubmit"]:
                s += 4
            if e["inView"]:
                s += 4
            s += min(e["rect"]["w"] * e["rect"]["h"] / 2500, 5)
            if len(label) <= 25:
                s += 3
            if len(label) > 45:
                s -= 4
            if e["href"].startswith("#"):
                s -= 2
            return s

        return max(hits, key=score)

    @staticmethod
    def _finish(reached: bool, reason: str, meta: Optional[dict] = None) -> Action:
        m = {"reason": reason}
        m.update(meta or {})
        return Action("finish", label="Finishing the task" if reached else "Giving up on the task",
                      goal_reached=reached, reason=reason, meta=m)

    # exposed so the session can reuse the same CTA logic for its own checks
    best_cta = _best_cta
