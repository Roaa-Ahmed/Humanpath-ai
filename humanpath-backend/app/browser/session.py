"""One persona, one real browser context.

Loop: observe the page -> run detectors -> ask the planner -> execute -> record the
step (and a screenshot when something is wrong) -> repeat until the planner finishes.
"""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Awaitable, Callable, Optional
from urllib.parse import urlparse

from playwright.async_api import Error as PWError
from playwright.async_api import TimeoutError as PWTimeout

from . import actions, detectors, observer
from .config import GoalSpec, PersonaProfile, RunnerConfig
from .models import Action, ActionResult, Finding, Observation, StepRecord
from .planner import Planner, PlannerContext
from .recorder import FULL_PAGE_CODES, RunRecorder
from .security import RequestGuard

Emit = Callable[[str, dict[str, Any]], Awaitable[None]]
MAX_PAGES_CHECKED = 6


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


@dataclass
class AgentOutcome:
    persona: str
    goal_reached: bool = False
    reason: str = ""
    steps: list[StepRecord] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    task_steps: int = 0
    elapsed_s: float = 0.0
    error: Optional[str] = None
    console_errors: int = 0
    failed_requests: int = 0


def describe(action: Action, el: Optional[dict]) -> str:
    """Short technical description shown as the agent's 'current action'."""
    name = ((el or {}).get("name") or (el or {}).get("text") or "")[:28]
    sel = (el or {}).get("sel", "")
    t = action.type
    if t == "navigate":
        return f"GET {urlparse(action.url or '').path or '/'}"
    if t == "click":
        return f"click {sel or action.target}" + (f" \"{name}\"" if name else "")
    if t == "type":
        return f"type into {sel or action.target}"
    if t in ("select", "check", "hover"):
        return f"{t} {sel or action.target}"
    if t == "scroll":
        return f"scroll {action.dy}px"
    if t == "press":
        return f"key {action.key}"
    if t == "probe_keyboard":
        return "key Tab x N + inspect :focus-visible"
    if t == "probe_form":
        return f"submit empty form {sel or ''}".strip()
    return t


class AgentSession:
    def __init__(self, *, browser, devices: dict, profile: PersonaProfile, goal: GoalSpec, cfg: RunnerConfig,
                 recorder: RunRecorder, planner: Planner, url: str, emit: Emit, persona_label: str = "") -> None:
        self.browser, self.devices = browser, devices
        self.profile, self.goal, self.cfg = profile, goal, cfg
        self.recorder, self.planner, self.url, self.emit = recorder, planner, url, emit
        self.persona_label = persona_label or profile.id
        self.net = actions.NetState()
        self.guard = RequestGuard(cfg.allow_private_hosts)
        self.page = None
        self.pages: list = []
        self.context = None
        self.steps: list[StepRecord] = []
        self.findings: list[Finding] = []
        self.shot_codes: set[str] = set()
        self.shots_taken = 0
        self.seen_urls: set[str] = set()
        self.t0 = 0.0
        self.rng = random.Random()
        self.start_host = (urlparse(url).hostname or "").lower()
        self.wizard_steps = 0
        self.wizard_skip = False
        self.outcome = AgentOutcome(persona=profile.id)

    # ------------------------------------------------------------------- setup

    def _context_kwargs(self) -> dict[str, Any]:
        p = self.profile
        kw: dict[str, Any] = {"locale": "en-US", "accept_downloads": False, "service_workers": "block"}
        if p.device:
            kw.update(self.devices[p.device])
        else:
            kw.update(viewport={"width": p.viewport[0], "height": p.viewport[1]}, device_scale_factor=p.device_scale_factor)
        return kw

    def _attach(self, page) -> None:
        net = self.net

        def on_console(msg) -> None:
            if msg.type == "error" and not msg.text.startswith("Failed to load resource"):
                if len(net.console_errors) < 20:
                    net.console_errors.append({"text": msg.text[:160], "url": page.url})

        def on_pageerror(exc) -> None:
            if len(net.console_errors) < 20:
                net.console_errors.append({"text": str(exc)[:160], "url": page.url})

        def on_request(req) -> None:
            net.requests += 1
            if req.resource_type in ("document", "xhr", "fetch", "script", "stylesheet", "image", "font"):
                net.inflight += 1
                req._hp_counted = True  # type: ignore[attr-defined]

        def done(req) -> None:
            if getattr(req, "_hp_counted", False):
                req._hp_counted = False  # type: ignore[attr-defined]
                net.inflight = max(0, net.inflight - 1)

        def on_response(resp) -> None:
            req = resp.request
            if req.is_navigation_request() and resp.frame == page.main_frame:
                net.last_doc_status = resp.status
            host = (urlparse(resp.url).hostname or "").lower()
            if resp.status >= 400 and self._first_party(host) and len(net.failed) < 30:
                net.failed.append({"url": resp.url[:140], "status": resp.status, "type": req.resource_type})

        def on_failed(req) -> None:
            done(req)
            failure = (req.failure or "")
            if "BLOCKED_BY_CLIENT" in failure or "ERR_ABORTED" in failure:
                return
            host = (urlparse(req.url).hostname or "").lower()
            if self._first_party(host) and len(net.failed) < 30:
                net.failed.append({"url": req.url[:140], "status": 0, "type": req.resource_type, "error": failure[:80]})

        async def on_dialog(dialog) -> None:
            try:
                await dialog.dismiss()
            except PWError:
                pass

        page.on("console", on_console)
        page.on("pageerror", on_pageerror)
        page.on("request", on_request)
        page.on("requestfinished", done)
        page.on("requestfailed", on_failed)
        page.on("response", on_response)
        page.on("dialog", on_dialog)
        page.on("download", lambda _d: setattr(net, "downloads", net.downloads + 1))

    def _first_party(self, host: str) -> bool:
        return bool(host) and (host == self.start_host or host.endswith("." + self.start_host)
                               or self.start_host.endswith("." + host))

    def _on_new_page(self, page) -> None:
        if page in self.pages:
            return
        self.net.popups += 1
        self.pages.append(page)
        self._attach(page)
        self.page = page

    # --------------------------------------------------------------------- run

    async def run(self) -> AgentOutcome:
        self.t0 = time.perf_counter()
        out = self.outcome
        try:
            self.context = await self.browser.new_context(**self._context_kwargs())
            self.context.set_default_timeout(self.cfg.action_timeout_ms)
            await observer.install(self.context)
            await self.context.route("**/*", self.guard)
            first = await self.context.new_page()
            self.pages = [first]
            self.page = first
            self._attach(first)
            self.context.on("page", self._on_new_page)
            await asyncio.wait_for(self._loop(), timeout=self.cfg.agent_timeout_s)
        except asyncio.TimeoutError:
            out.reason = out.reason or f"agent timed out after {int(self.cfg.agent_timeout_s)}s"
        except Exception as exc:
            out.error = f"{type(exc).__name__}: {exc}"[:200]
            out.reason = out.reason or "browser error"
        finally:
            out.elapsed_s = round(time.perf_counter() - self.t0, 1)
            try:
                await self._final_checks()
            except Exception:
                pass
            out.steps, out.findings = self.steps, self.findings
            out.console_errors, out.failed_requests = len(self.net.console_errors), len(self.net.failed)
            out.task_steps = self._task_steps()
            self.recorder.save_trace(self.profile.id, self.steps, self.findings, {
                "goal": self.goal.id, "goal_reached": out.goal_reached, "reason": out.reason, "error": out.error,
                "elapsed_s": out.elapsed_s, "task_steps": out.task_steps,
                "console_errors": self.net.console_errors, "failed_requests": self.net.failed,
                "blocked_requests": self.guard.blocked[:20],
            })
            if self.context:
                try:
                    await self.context.close()
                except Exception:
                    pass
        return out

    async def _loop(self) -> None:
        out = self.outcome
        opened = await self._do(Action("navigate", label="Opening the landing page", url=self.url), None)
        if not opened.ok:
            out.reason = f"could not open the site: {opened.error}"
            f = Finding("FUNC-SITE-UNREACHABLE", self.profile.id, 1, self.url, {"error": opened.error or "unknown error"})
            await self._add_finding(f, screenshot=False)
            return

        while True:
            obs = await self._observe()
            await self._page_checks(obs)
            ctx = PlannerContext(profile=self.profile, goal=self.goal, obs=obs, history=self.steps,
                                 step=len(self.steps) + 1, start_url=self.url,
                                 elapsed_s=time.perf_counter() - self.t0, allow_submit=self.cfg.allow_submit)
            action = await self.planner.next_action(ctx)

            if action.type == "finish":
                await self._finish(action, obs)
                return

            if self.cfg.think_scale > 0:
                lo, hi = self.profile.think_ms
                await asyncio.sleep(self.rng.uniform(lo, hi) / 1000 * self.cfg.think_scale)
            await self._do(action, obs)

    # ------------------------------------------------------------------ pieces

    async def _observe(self) -> Observation:
        return await observer.observe(self.page)

    async def _do(self, action: Action, obs: Optional[Observation]) -> ActionResult:
        el = obs.el(action.target) if obs else None
        step = len(self.steps) + 1
        started = _now()

        if action.goal_click and el and obs:
            f = detectors.check_cta_position(obs, el, self.profile, step)
            if f:
                await self._add_finding(f)
        if action.meta.get("wizard") and obs:
            self.wizard_steps += 1
            self.wizard_skip = self.wizard_skip or detectors.has_skip(obs)

        res = await actions.execute(self, action, obs)
        cover = None
        if res.error_kind == "blocked" and action.target:
            try:
                cover = await observer.call(self.page, "coverCheck(arg)", action.target)
            except Exception:
                cover = None

        await self._analyse(action, res, el, cover, obs, step)

        shot = None
        if not res.ok or step == 1:
            shot = await self.recorder.shot(self.page, self.profile.id, step, action.type + ("-failed" if not res.ok else ""))
            self.shots_taken += 1 if shot else 0
        rec = StepRecord(index=step, persona=self.profile.id, label=action.label or action.type,
                         action=describe(action, el), type=action.type, ok=res.ok, url=self.page.url,
                         duration_ms=res.duration_ms, ts=started, error=res.error, screenshot=shot,
                         effects={k: v for k, v in res.effects.items() if v}, reason=action.reason)
        self.steps.append(rec)
        await self.emit("step", {"persona": self.profile.id, "record": rec, "task_steps": self._task_steps()})
        return res

    async def _analyse(self, action: Action, res: ActionResult, el: Optional[dict], cover: Optional[dict],
                       obs: Optional[Observation], step: int) -> None:
        p = self.profile
        status = res.data.get("status") or self.net.last_doc_status
        for f in detectors.check_action(action, res, el, cover, p, step, status):
            await self._add_finding(f)

        if action.type == "probe_keyboard" and obs is not None:
            cta = obs.el(action.meta.get("cta_id"))
            for f in detectors.check_keyboard_sweep(res.data.get("sweep", []), obs, cta, p, step, res.data.get("wrapped", False)):
                await self._add_finding(f)

        if action.type == "probe_form":
            f = detectors.check_form_feedback(res.data.get("feedback", {}), res, p, step, res.url_after)
            if f:
                await self._add_finding(f)

        probe = action.meta.get("probe")
        if probe == "wrong_turn" and res.effects.get("url_changed"):
            new_obs = await self._observe()
            f = detectors.check_dead_end(new_obs, self.goal, p, step)
            if f:
                await self._add_finding(f)
        elif probe == "empty_search":
            new_obs = await self._observe()
            f = detectors.check_empty_search(new_obs, p, step)
            if f:
                await self._add_finding(f)
        if action.type == "back" and action.meta.get("expected_url"):
            f = detectors.check_back(action.meta["expected_url"], res, p, step)
            if f:
                await self._add_finding(f)

    async def _page_checks(self, obs: Observation) -> None:
        key = obs.url.split("#")[0]
        if key in self.seen_urls or len(self.seen_urls) >= MAX_PAGES_CHECKED:
            return
        self.seen_urls.add(key)
        step = max(1, len(self.steps))
        for f in detectors.check_page(obs, self.profile, step):
            await self._add_finding(f)
        try:
            cta = self.planner.best_cta(obs, self.goal, set()) if hasattr(self.planner, "best_cta") else None
            contrast = await observer.call(self.page, "contrast()")
            f = detectors.check_contrast(contrast, (cta or {}).get("name", ""), self.profile, step, obs.url)
            if f:
                await self._add_finding(f)
        except Exception:
            pass

    async def _finish(self, action: Action, obs: Observation) -> None:
        out = self.outcome
        out.goal_reached = bool(action.goal_reached)
        out.reason = action.reason or action.meta.get("reason", "")
        step = len(self.steps) + 1
        if self.goal.kind == "wizard":
            f = detectors.check_wizard(self.wizard_steps, self.wizard_skip, self.profile, step, obs.url)
            if f:
                await self._add_finding(f)
        if not out.goal_reached and action.meta.get("no_cta"):
            await self._add_finding(detectors.check_no_cta(obs, self.goal, self.profile, step))
        if not out.goal_reached:
            f = Finding("UX-TASK-ABANDONED", self.profile.id, step, obs.url, {
                "persona_label": self.persona_label, "seconds": int(time.perf_counter() - self.t0),
                "steps": len(self.steps), "reason": out.reason})
            await self._add_finding(f)
        rec = StepRecord(index=step, persona=self.profile.id, label=action.label, action="finish",
                         type="finish", ok=out.goal_reached, url=self.page.url, duration_ms=0, ts=_now(),
                         error=None if out.goal_reached else out.reason, reason=out.reason)
        self.steps.append(rec)
        await self.emit("step", {"persona": self.profile.id, "record": rec, "task_steps": self._task_steps()})

    async def _final_checks(self) -> None:
        step = max(1, len(self.steps))
        url = self.page.url if self.page else self.url
        if self.net.console_errors:
            await self._add_finding(Finding("FUNC-CONSOLE-ERROR", self.profile.id, step, url, {
                "count": len(self.net.console_errors), "samples": [e["text"] for e in self.net.console_errors[:3]]}),
                screenshot=False)
        unreachable = bool(self.steps) and not self.steps[0].ok
        if self.net.failed and not unreachable:
            await self._add_finding(Finding("FUNC-FAILED-REQUEST", self.profile.id, step, url, {
                "count": len(self.net.failed),
                "samples": [f"{f['url'].split('?')[0]} ({f['status'] or f.get('error', 'failed')})" for f in self.net.failed[:3]]}),
                screenshot=False)
        out = self.outcome
        if out.goal_reached and self.goal.kind == "form":
            expected = self.goal.expected_steps
            steps = self._task_steps()
            if steps > expected * 1.6:
                await self._add_finding(Finding("UX-TOO-MANY-STEPS", self.profile.id, step, url,
                                                {"steps": steps, "expected": expected}), screenshot=False)

    def _task_steps(self) -> int:
        """Moves a visitor would count: page loads, clicks, key submits, back, plus one for 'filling the form'."""
        moves = sum(1 for s in self.steps if s.type in ("navigate", "click", "press", "back"))
        typed = any(s.type in ("type", "select", "check") for s in self.steps)
        return moves + (1 if typed else 0)

    async def _add_finding(self, f: Finding, screenshot: bool = True) -> None:
        if f.persona != self.profile.id:
            return
        if any(x.code == f.code and x.url == f.url for x in self.findings):
            return  # the same problem on the same page is reported once per persona
        if screenshot and f.code not in self.shot_codes and self.shots_taken < self.cfg.max_shots_per_agent \
                and self.page is not None:
            f.screenshot = await self.recorder.shot(self.page, f.persona, f.step, f.code, hp_id=f.hp_id,
                                                    full_page=f.code in FULL_PAGE_CODES)
            if f.screenshot:
                self.shot_codes.add(f.code)
                self.shots_taken += 1
        self.findings.append(f)
        await self.emit("finding", {"persona": self.profile.id, "finding": f})
