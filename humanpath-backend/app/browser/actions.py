"""Browser primitives: navigate / click / type / scroll / press / hover / back, plus the two probes.

``execute`` never raises for a site problem: a blocked or missing element comes back
as ``ActionResult(ok=False, error_kind=...)`` so the session can turn it into a Finding.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any, Optional

from playwright.async_api import Error as PWError
from playwright.async_api import TimeoutError as PWTimeout

from . import observer
from .models import Action, ActionResult, Observation

if TYPE_CHECKING:  # pragma: no cover
    from .session import AgentSession


@dataclass
class NetState:
    """Filled by the page listeners in session.py, read here to measure what an action caused."""

    requests: int = 0
    inflight: int = 0
    popups: int = 0
    downloads: int = 0
    last_doc_status: Optional[int] = None
    console_errors: list[dict] = field(default_factory=list)
    failed: list[dict] = field(default_factory=list)


def _loc(sess: "AgentSession", target: Optional[str]):
    return sess.page.locator(f'[data-hp-id="{target}"]').first


def _classify(exc: Exception) -> tuple[str, str]:
    msg = str(exc)
    low = msg.lower()
    if "intercepts pointer events" in low:
        return "blocked", "Another element intercepts the click"
    if "not visible" in low or "outside of the viewport" in low:
        return "hidden", "Element is not visible"
    if "not enabled" in low or "disabled" in low:
        return "disabled", "Element is disabled"
    if "no element" in low or "strict mode" in low:
        return "not_found", "Element not found"
    if isinstance(exc, PWTimeout):
        return "timeout", "Timed out waiting for the element"
    return "error", msg.splitlines()[0][:160]


async def _wait_inflight(sess: "AgentSession", max_ms: int) -> None:
    waited = 0
    while sess.net.inflight > 0 and waited < max_ms:
        await sess.page.wait_for_timeout(100)
        waited += 100


async def _settle(sess: "AgentSession", url_before: str) -> None:
    page = sess.page
    await page.wait_for_timeout(350)
    if page.url != url_before:
        try:
            await page.wait_for_load_state("domcontentloaded", timeout=8000)
            await page.wait_for_load_state("load", timeout=4000)
        except PWError:
            pass
    await _wait_inflight(sess, 2500)


async def execute(sess: "AgentSession", action: Action, obs: Optional[Observation]) -> ActionResult:
    page = sess.page
    cfg, profile, net = sess.cfg, sess.profile, sess.net
    res = ActionResult(url_before=page.url)
    mark = {"req": net.requests, "pop": net.popups, "dl": net.downloads}
    scroll_before, focus_before = 0, None
    try:
        await observer.call(page, "watchStart()")
        scroll_before = await page.evaluate("window.scrollY")
        focus_before = await page.evaluate("document.activeElement && document.activeElement.getAttribute('data-hp-id')")
    except Exception:
        pass
    t0 = time.perf_counter()

    try:
        await HANDLERS[action.type](sess, action, obs, res)
    except (PWTimeout, PWError) as exc:
        res.ok = False
        res.error_kind, res.error = _classify(exc)
    except Exception as exc:  # a bug in our code must not stop the other agents
        res.ok = False
        res.error_kind, res.error = "error", f"{type(exc).__name__}: {exc}"[:160]

    page = sess.page  # a click may have opened a new tab and switched to it
    if action.type not in ("wait", "finish"):
        try:
            await _settle(sess, res.url_before)
        except Exception:
            pass
    res.duration_ms = int((time.perf_counter() - t0) * 1000)
    res.url_after = page.url

    popup = net.popups > mark["pop"]
    mutated, scroll_after, focus_after = False, scroll_before, focus_before
    if not popup:
        try:
            mutated = (await observer.call(page, "mutations()")) > 0
            scroll_after = await page.evaluate("window.scrollY")
            focus_after = await page.evaluate("document.activeElement && document.activeElement.getAttribute('data-hp-id')")
        except Exception:
            pass
    res.effects = {
        "url_changed": res.url_after != res.url_before,
        "mutated": mutated,
        "requests": net.requests - mark["req"],
        "popup": popup,
        "download": net.downloads > mark["dl"],
        "scrolled": abs((scroll_after or 0) - (scroll_before or 0)) > 4,
        "focus_changed": focus_after != focus_before and focus_after is not None,
    }
    try:
        res.data["busy"] = bool((await observer.call(page, "snapshot(arg)", 1)).get("busy"))
    except Exception:
        pass
    return res


# ---------------------------------------------------------------------- handlers


async def _navigate(sess, action, obs, res):
    resp = await sess.page.goto(action.url, wait_until="domcontentloaded", timeout=sess.cfg.nav_timeout_ms)
    sess.net.last_doc_status = resp.status if resp else None
    try:
        await sess.page.wait_for_load_state("load", timeout=8000)
    except PWError:
        pass
    if resp is not None and resp.status >= 400:
        res.data["status"] = resp.status


async def _keyboard_activate(sess, action):
    loc = _loc(sess, action.target)
    await loc.focus(timeout=2000)
    active = await sess.page.evaluate("document.activeElement && document.activeElement.getAttribute('data-hp-id')")
    if active != action.target:
        return False
    await sess.page.keyboard.press("Enter")
    return True


async def _click(sess, action, obs, res):
    loc = _loc(sess, action.target)
    timeout = sess.cfg.action_timeout_ms
    if sess.profile.keyboard_only:
        if not await _keyboard_activate(sess, action):
            res.ok, res.error_kind = False, "not_focusable"
            res.error = "Element cannot receive keyboard focus"
        return
    await loc.scroll_into_view_if_needed(timeout=timeout)
    if sess.profile.touch:
        await loc.tap(timeout=timeout)
    else:
        await loc.click(timeout=timeout)


async def _type(sess, action, obs, res):
    loc = _loc(sess, action.target)
    timeout = sess.cfg.action_timeout_ms
    text = action.text or ""
    el = obs.el(action.target) if obs else None
    kind = (el or {}).get("type") or "text"
    if sess.profile.keyboard_only:
        await loc.focus(timeout=timeout)
    else:
        await loc.scroll_into_view_if_needed(timeout=timeout)
        await loc.click(timeout=timeout) if not sess.profile.touch else await loc.tap(timeout=timeout)
    if kind in ("date", "number", "time", "month", "week", "range", "color") or len(text) > 40:
        await loc.fill(text, timeout=timeout)
    else:
        await loc.fill("", timeout=timeout)
        await loc.press_sequentially(text, delay=25, timeout=timeout)


async def _select(sess, action, obs, res):
    loc = _loc(sess, action.target)
    count = await loc.locator("option").count()
    await loc.select_option(index=1 if count > 1 else 0, timeout=sess.cfg.action_timeout_ms)


async def _check(sess, action, obs, res):
    loc = _loc(sess, action.target)
    if sess.profile.keyboard_only:
        await loc.focus(timeout=2000)
        await sess.page.keyboard.press("Space")
        return
    try:
        await loc.check(timeout=sess.cfg.action_timeout_ms)
    except PWError:
        await loc.check(force=True, timeout=sess.cfg.action_timeout_ms)  # custom-styled checkbox


async def _scroll(sess, action, obs, res):
    await sess.page.mouse.wheel(0, action.dy or 500)
    await sess.page.wait_for_timeout(250)


async def _press(sess, action, obs, res):
    await sess.page.keyboard.press(action.key or "Enter")


async def _hover(sess, action, obs, res):
    if sess.profile.touch:
        return  # nothing to hover on a touch screen
    await _loc(sess, action.target).hover(timeout=3000)


async def _back(sess, action, obs, res):
    if len(sess.pages) > 1:  # a link opened a new tab: "back" closes it
        old = sess.pages.pop()
        await old.close()
        sess.page = sess.pages[-1]
        return
    resp = await sess.page.go_back(wait_until="domcontentloaded", timeout=sess.cfg.nav_timeout_ms)
    sess.net.last_doc_status = resp.status if resp else sess.net.last_doc_status


async def _wait(sess, action, obs, res):
    await sess.page.wait_for_timeout(action.dy or 500)


async def _noop(sess, action, obs, res):
    return


async def _probe_keyboard(sess, action, obs, res):
    page = sess.page
    cta_id = action.meta.get("cta_id")
    tabbable = len([e for e in (obs.elements if obs else []) if e["tabbable"]])
    await page.evaluate("window.scrollTo(0,0); document.activeElement && document.activeElement.blur()")
    sweep: list[dict] = []
    first_id, reached_at, wrapped = None, None, False
    for i in range(int(action.meta.get("max_tabs", 40))):
        await page.keyboard.press("Tab")
        await page.wait_for_timeout(45)
        info = await observer.call(page, "focusInfo()")
        sweep.append(info)
        if info.get("none"):
            continue
        if first_id is None:
            first_id = info["id"]
        elif info["id"] == first_id:  # focus wrapped around
            unique = {s["id"] for s in sweep if not s.get("none")}
            if not (tabbable >= 8 and len(unique) <= 4 and len(sweep) < 20):  # keep going to confirm a trap
                wrapped = True
                break
        if cta_id and info["id"] == cta_id and reached_at is None:
            reached_at = i
        if reached_at is not None and len(sweep) >= max(12, reached_at + 3):
            break
    res.data["sweep"] = sweep
    res.data["wrapped"] = wrapped
    await page.evaluate("window.scrollTo(0,0); document.activeElement && document.activeElement.blur()")


async def _probe_form(sess, action, obs, res):
    """Submit the form without filling it and look at how the page reports the mistake."""
    loc = _loc(sess, action.target)
    if sess.profile.keyboard_only:
        await _keyboard_activate(sess, action)
    elif sess.profile.touch:
        await loc.scroll_into_view_if_needed(timeout=3000)
        await loc.tap(timeout=sess.cfg.action_timeout_ms)
    else:
        await loc.scroll_into_view_if_needed(timeout=3000)
        await loc.click(timeout=sess.cfg.action_timeout_ms)
    await sess.page.wait_for_timeout(500)
    res.data["feedback"] = await observer.call(sess.page, "formFeedback()")


HANDLERS = {
    "navigate": _navigate, "click": _click, "type": _type, "select": _select, "check": _check,
    "scroll": _scroll, "press": _press, "hover": _hover, "back": _back, "wait": _wait, "finish": _noop,
    "probe_keyboard": _probe_keyboard, "probe_form": _probe_form,
}
