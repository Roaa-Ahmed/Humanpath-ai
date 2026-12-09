"""Rule-based detectors: browser evidence in, Findings out.

Every detector is a plain function so Member 5 can unit-test it with a fake
Observation and add new ones. A detector never touches the browser; the session
decides when to call it and takes the screenshot for whatever it returns.
"""

from __future__ import annotations

import re
from typing import Optional

from .config import GoalSpec, PersonaProfile
from .models import Action, ActionResult, Finding, Observation

_TEXT_TYPES = {"text", "email", "password", "tel", "url", "search", "number", "textarea", "date", ""}
_NO_LABEL_TYPES = {"hidden", "submit", "button", "reset", "image"}
_EMAILISH = re.compile(r"e-?mail", re.I)
_PHONEISH = re.compile(r"phone|mobile|\btel\b|whatsapp|رقم", re.I)
_AUTOFILLABLE = re.compile(r"e-?mail|first.?name|last.?name|full.?name|\bname\b|phone|address|zip|postal|city|username", re.I)
_RULE_WORDS = re.compile(r"at least|minimum|min\.|characters|digit|number|uppercase|special|must contain|chars", re.I)
_SKIP = re.compile(r"skip|later|not now|close|dismiss|maybe|cancel|×|✕|تخطي|لاحقا", re.I)
_NO_RESULTS = re.compile(r"no (results?|matches|items|products)|nothing (found|matched)|0 results|did not match|لا توجد نتائج", re.I)
_RESULT_HELP = re.compile(r"try|suggest|browse|popular|clear|did you mean|instead|all products|لعلك|جرب", re.I)


def _f(code: str, persona: str, step: int, url: str, evidence: dict, selector: str = "",
       hp_id: Optional[str] = None, message: str = "", severity: Optional[str] = None) -> Finding:
    return Finding(code=code, persona=persona, step=step, url=url, evidence=evidence,
                   selector=selector, hp_id=hp_id, message=message, severity=severity)


def _label(el: dict) -> str:
    return (el.get("name") or el.get("text") or el.get("placeholder") or el.get("fname") or el.get("tag") or "").strip()[:60]


# --------------------------------------------------------------------------- page


def check_page(obs: Observation, profile: PersonaProfile, step: int) -> list[Finding]:
    """Static checks that apply to the page as loaded. The session calls this once per URL."""
    p, url = profile.id, obs.url
    out: list[Finding] = []
    vw = obs.viewport["w"]

    # -- load time
    load = obs.get("load")
    if load and load.get("load", 0) > 3000:
        out.append(_f("PERF-SLOW-LOAD", p, step, url, {
            "load_ms": load["load"], "ttfb_ms": load.get("ttfb", 0), "seconds": round(load["load"] / 1000, 1)}))

    # -- mobile / zoom
    meta = obs.get("viewportMeta")
    if profile.touch and meta is None:
        out.append(_f("MOB-NO-VIEWPORT-META", p, step, url, {}))
    if meta and re.search(r"user-scalable\s*=\s*(no|0)|maximum-scale\s*=\s*1(\.0)?\b", meta, re.I) \
            and (profile.touch or profile.keyboard_only):
        out.append(_f("A11Y-ZOOM-BLOCKED", p, step, url, {"content": meta}))
    overflow = obs.get("docWidth", 0) - obs.get("clientWidth", 0)
    if overflow > 4:
        if profile.touch:
            out.append(_f("MOB-HORIZONTAL-SCROLL", p, step, url, {"vw": vw, "doc_width": obs["docWidth"]}))
        elif profile.keyboard_only:
            out.append(_f("A11Y-REFLOW", p, step, url, {"vw": vw, "doc_width": obs["docWidth"]}))

    # -- document basics
    if not obs.get("lang"):
        out.append(_f("A11Y-NO-LANG", p, step, url, {}))
    h1 = obs.get("h1Count", 0)
    if h1 != 1 and obs.elements:
        out.append(_f("A11Y-HEADING-STRUCTURE", p, step, url, {"h1_count": h1}))

    # -- images
    imgs = obs.get("images", {})
    if imgs.get("broken"):
        out.append(_f("FUNC-BROKEN-IMAGE", p, step, url, {"count": imgs["broken"], "samples": imgs.get("brokenSamples", [])}))
    if imgs.get("noAlt"):
        out.append(_f("A11Y-IMG-NO-ALT", p, step, url, {"count": imgs["noAlt"], "samples": imgs.get("noAltSamples", [])}))

    # -- generic link labels
    generic = obs.get("genericLinks", [])
    total = sum(g["count"] for g in generic)
    if total >= 2:
        top = max(generic, key=lambda g: g["count"])
        out.append(_f("UX-VAGUE-LABELS", p, step, url, {"total": total, "top_label": top["name"], "top_count": top["count"]}))

    # -- accessible names
    nameless = [e for e in obs.elements if e["tag"] in ("button", "a") or e["role"] in ("button", "link")]
    nameless = [e for e in nameless if not e["name"] and not e["disabled"]]
    if nameless:
        out.append(_f("A11Y-BUTTON-NO-NAME", p, step, url, {
            "count": len(nameless), "samples": [{"sel": e["sel"]} for e in nameless[:3]]},
            selector=nameless[0]["sel"], hp_id=nameless[0]["id"]))

    out += check_fields(obs, profile, step)

    # -- tap targets (touch only: WCAG 2.5.8 / platform guidelines)
    if profile.touch:
        small = []
        for e in obs.elements:
            if e["inline"] or e["disabled"]:
                continue  # WCAG 2.5.8 exempts links inside a sentence
            if e["isField"] and e["type"] not in ("checkbox", "radio"):
                continue
            if e["rect"]["w"] < 44 or e["rect"]["h"] < 44:
                small.append(e)
        if len(small) >= 3:
            tiny = [e for e in small if e["rect"]["w"] < 24 or e["rect"]["h"] < 24]
            worst = sorted(small, key=lambda e: min(e["rect"]["w"], e["rect"]["h"]))[:3]
            out.append(_f("A11Y-SMALL-TARGET", p, step, url, {
                "count": len(small), "tiny": len(tiny),
                "samples": [f"{_label(e)} ({e['rect']['w']}x{e['rect']['h']}px)" for e in worst]},
                selector=worst[0]["sel"], hp_id=worst[0]["id"]))
    return out


def check_fields(obs: Observation, profile: PersonaProfile, step: int) -> list[Finding]:
    p, url = profile.id, obs.url
    out: list[Finding] = []
    fields = [e for e in obs.elements if e["isField"] and e["type"] not in _NO_LABEL_TYPES]

    unlabeled = [e for e in fields if not e["hasLabel"]]
    if unlabeled:
        out.append(_f("A11Y-INPUT-NO-LABEL", p, step, url, {
            "count": len(unlabeled),
            "samples": [{"text": e["placeholder"] or e["fname"] or e["sel"], "sel": e["sel"]} for e in unlabeled[:3]]},
            selector=unlabeled[0]["sel"], hp_id=unlabeled[0]["id"]))

    wrong = []
    for e in fields:
        hint = f"{e['fname']} {e['fid']} {e['placeholder']} {e['name']}"
        if e["type"] == "text" and _EMAILISH.search(hint):
            wrong.append(f"{_label(e)} (email as text)")
        elif e["type"] == "text" and _PHONEISH.search(hint):
            wrong.append(f"{_label(e)} (phone as text)")
    if wrong:
        out.append(_f("UX-WRONG-INPUT-TYPE", p, step, url, {"count": len(wrong), "samples": wrong[:3]}))

    no_ac = [e for e in fields if not e["autocomplete"] and e["type"] in ("text", "email", "tel", "")
             and _AUTOFILLABLE.search(f"{e['fname']} {e['fid']}") and not re.search(r"search|query|coupon", e["fname"] + e["fid"], re.I)]
    if len(no_ac) >= 2:
        out.append(_f("UX-NO-AUTOCOMPLETE", p, step, url, {"count": len(no_ac), "samples": [_label(e) for e in no_ac[:3]]}))

    for e in fields:
        if e["type"] == "password" and (e["minlength"] or e["pattern"]) and not e["describedBy"] \
                and not _RULE_WORDS.search(obs.text):
            rules = f"minlength={e['minlength']}" if e["minlength"] else "a pattern"
            out.append(_f("UX-PASSWORD-RULES-HIDDEN", p, step, url, {"rules": rules},
                          selector=e["sel"], hp_id=e["id"]))
            break
    return out


def check_cta_position(obs: Observation, cta: dict, profile: PersonaProfile, step: int) -> Optional[Finding]:
    """The goal button exists but is not on the first screen."""
    vh = obs.viewport["h"]  # rect.y is in page coordinates, so scrolling beforehand does not hide the problem
    if cta["rect"]["y"] > vh:
        return _f("UX-CTA-BELOW-FOLD", profile.id, step, obs.url,
                  {"name": _label(cta), "vw": obs.viewport["w"], "vh": vh, "y": cta["rect"]["y"]},
                  selector=cta["sel"], hp_id=cta["id"])
    return None


def check_no_cta(obs: Observation, goal: GoalSpec, profile: PersonaProfile, step: int) -> Finding:
    return _f("FUNC-NO-PRIMARY-CTA", profile.id, step, obs.url,
              {"goal_label": goal.label.lower(), "clickable_count": len(obs.clickables())})


# ----------------------------------------------------------------------- contrast


def check_contrast(result: dict, cta_name: str, profile: PersonaProfile, step: int, url: str) -> Optional[Finding]:
    fails = result.get("failures", [])
    if not fails:
        return None
    in_cta = bool(cta_name) and any(cta_name.lower() in (f["text"] or "").lower() for f in fails)
    samples = [f"\"{f['text'][:30]}\" {f['fg']} on {f['bg']} = {f['ratio']}:1" for f in fails[:3]]
    return _f("A11Y-LOW-CONTRAST", profile.id, step, url,
              {"total": result.get("total", len(fails)), "worst": fails[0]["ratio"], "in_cta": in_cta, "samples": samples},
              selector=fails[0]["sel"], hp_id=fails[0].get("id"))


# ----------------------------------------------------------------------- keyboard


def check_keyboard_sweep(sweep: list[dict], obs: Observation, cta: Optional[dict],
                         profile: PersonaProfile, step: int, wrapped: bool = False) -> list[Finding]:
    """``sweep`` is the focusInfo of each Tab press, in order."""
    p, url = profile.id, obs.url
    out: list[Finding] = []
    focused = [s for s in sweep if not s.get("none")]

    no_indicator = [s for s in focused if not s["indicator"] and not s["inDialog"]]
    # one control without an indicator can be a quirk; report when it is a pattern or the CTA itself
    if no_indicator and (len(no_indicator) >= 2 or (cta and no_indicator[0]["id"] == cta["id"])):
        out.append(_f("A11Y-NO-FOCUS-INDICATOR", p, step, url,
                      {"count": len(no_indicator), "samples": [s["name"] or s["sel"] for s in no_indicator[:3]]},
                      selector=no_indicator[0]["sel"], hp_id=no_indicator[0]["id"]))

    unique = {s["id"] for s in focused}
    tabbable = [e for e in obs.elements if e["tabbable"]]
    if len(sweep) >= 20 and 0 < len(unique) <= 4 and len(tabbable) >= 8 and not any(s["inDialog"] for s in focused):
        out.append(_f("A11Y-FOCUS-TRAP", p, step, url,
                      {"tabs": len(sweep), "unique": len(unique), "samples": [s["name"] or s["sel"] for s in focused[:3]]}))

    if cta:
        reached = next((i + 1 for i, s in enumerate(sweep) if not s.get("none") and s["id"] == cta["id"]), None)
        if reached is None and (wrapped or len(sweep) >= 10):
            out.append(_f("A11Y-CTA-NOT-KEYBOARD", p, step, url, {"name": _label(cta), "tabs": len(sweep)},
                          selector=cta["sel"], hp_id=cta["id"]))
        elif reached and reached >= 12 and not obs.get("hasSkipLink"):
            out.append(_f("A11Y-NO-SKIP-LINK", p, step, url, {"tab_stops": reached}))
    return out


# ------------------------------------------------------------------------- forms


def check_form_feedback(fb: dict, result: ActionResult, profile: PersonaProfile, step: int, url: str) -> Optional[Finding]:
    """What happened after the form was submitted empty."""
    if fb.get("nativeInvalid", 0) > 0:
        return None  # the browser's own validation blocked it and explained why
    errors = fb.get("errors") or fb.get("added") or []
    if errors:
        announced = any(e["inLive"] for e in errors) or fb.get("ariaInvalid", 0) > 0 or fb.get("describedByErr", 0) > 0
        if not announced:
            return _f("A11Y-ERRORS-NOT-ANNOUNCED", profile.id, step, url, {"message": errors[0]["text"]},
                      selector=errors[0]["sel"])
        return None
    if not result.effects.get("mutated") and not result.effects.get("url_changed"):
        return _f("FUNC-FORM-SILENT-FAILURE", profile.id, step, url, {})
    return None


# ------------------------------------------------------------------------ actions


def check_action(action: Action, result: ActionResult, el: Optional[dict], cover: Optional[dict],
                 profile: PersonaProfile, step: int, nav_status: Optional[int]) -> list[Finding]:
    p, url = profile.id, result.url_before
    out: list[Finding] = []
    name = _label(el) if el else (action.label or action.type)

    if action.type in ("click", "check") and result.error_kind == "blocked":
        c = cover or {}
        out.append(_f("FUNC-CLICK-BLOCKED", p, step, url, {
            "name": name, "by": c.get("by", "another element"), "byPosition": c.get("byPosition", "?"),
            "overlapPx": c.get("overlapPx", 0)}, selector=el["sel"] if el else "", hp_id=el["id"] if el else None))
    elif action.type == "click" and action.goal_click and result.ok and not result.had_effect:
        out.append(_f("FUNC-DEAD-CLICK", p, step, url, {"name": name}, selector=el["sel"] if el else "",
                      hp_id=el["id"] if el else None))

    if action.type in ("click", "navigate", "back") and nav_status and nav_status >= 400 and result.effects.get("url_changed"):
        out.append(_f("FUNC-BROKEN-LINK", p, step, result.url_after,
                      {"name": name, "status": nav_status, "url": result.url_after}))

    slow_ms = result.duration_ms
    if action.type in ("click", "press") and slow_ms > 3500 and result.ok and not result.data.get("busy"):
        out.append(_f("PERF-SLOW-ACTION", p, step, url, {"name": name, "ms": slow_ms, "seconds": round(slow_ms / 1000, 1)}))
    return out


def check_dead_end(obs: Observation, goal: GoalSpec, profile: PersonaProfile, step: int) -> Optional[Finding]:
    links = [e for e in obs.elements if e["tag"] == "a" and e["href"] and not e["href"].startswith("#")]
    if obs.find_by_pattern(goal.cta) or len(links) > 2:
        return None
    return _f("UX-DEAD-END", profile.id, step, obs.url,
              {"title": obs.title or obs.url, "url": obs.url, "link_count": len(links)})


def check_back(expected_url: str, result: ActionResult, profile: PersonaProfile, step: int) -> Optional[Finding]:
    def norm(u: str) -> str:
        return u.split("#")[0].rstrip("/")
    if norm(result.url_after) != norm(expected_url):
        return _f("UX-BACK-BROKEN", profile.id, step, result.url_after,
                  {"from_url": result.url_before, "url": result.url_after, "expected": expected_url})
    return None


def check_empty_search(obs: Observation, profile: PersonaProfile, step: int) -> Optional[Finding]:
    m = _NO_RESULTS.search(obs.text)
    if not m or _RESULT_HELP.search(obs.text):
        return None
    return _f("UX-SEARCH-EMPTY-DEADEND", profile.id, step, obs.url, {"message": m.group(0)})


def check_wizard(steps_seen: int, saw_skip: bool, profile: PersonaProfile, step: int, url: str) -> Optional[Finding]:
    if steps_seen >= 3 and not saw_skip:
        return _f("UX-NO-SKIP-OPTION", profile.id, step, url, {"steps": steps_seen})
    return None


def has_skip(obs: Observation) -> bool:
    return any(_SKIP.search(e["name"] or "") for e in obs.clickables())
