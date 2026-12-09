"""Turns raw Findings into issues in the shape the front-end already renders.

Every number in an issue comes from ``evidence`` measured in the real browser.
Nothing here invents statistics. Member 5 (QA / severity scoring) can change a
severity in ``SEVERITY_RULES`` or in the templates, and Member 3's Main
Analysis Agent can replace the wording through ``enrich`` hooks in runner.py.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Iterable

from .models import Finding

SEVERITY_ORDER = ["critical", "high", "medium", "low"]


class _Safe(dict):
    def __missing__(self, key: str) -> str:
        return "?"


@dataclass(frozen=True)
class Template:
    category: str            # front-end id: functional | usability | accessibility | performance
    subcategory: str
    severity: str
    title: str
    cause: str
    impact: str
    fix: str
    fix_code: str = ""

    def fmt(self, text: str, ev: dict[str, Any]) -> str:
        try:
            return text.format_map(_Safe(ev))
        except (ValueError, IndexError, KeyError):
            return text


T = Template
CATALOG: dict[str, Template] = {
    # ------------------------------------------------------------------ functional
    "FUNC-SITE-UNREACHABLE": T(
        "functional", "availability", "critical",
        "The site could not be opened",
        "The browser could not load {url}: {error}.",
        "Visitors see a browser error instead of the site.",
        "Check that the domain resolves, the TLS certificate is valid and the server answers within a few seconds.",
        "",
    ),
    "FUNC-DEAD-CLICK": T(
        "functional", "interaction", "high",
        "Clicking \"{name}\" does nothing",
        "The element looks clickable but no navigation, DOM change or network request followed the click "
        "(selector {selector}). Usually the handler is missing, throws, or is attached to a different element.",
        "The visitor clicks the main action and nothing happens, so they cannot tell if the site is broken.",
        "Make sure the control has a working handler or a real href, and show feedback (loading state, navigation) immediately.",
        '<a class="btn btn-primary" href="/signup">Create account</a>\n<!-- or -->\n<button type="button" id="cta">Create account</button>\n<script>document.getElementById("cta").addEventListener("click", startSignup);</script>',
    ),
    "FUNC-CLICK-BLOCKED": T(
        "functional", "interaction", "high",
        "\"{name}\" is covered by another element",
        "Another element ({by}, position: {byPosition}) sits on top of the control and intercepts the click"
        "{overlap_txt}.",
        "The control is visible but cannot be used, so the task stops at this step for anyone who is not able to work around it.",
        "Give the covering element a smaller footprint or add bottom padding equal to its height so content can scroll clear of it.",
        ".sticky-bar { position: fixed; bottom: 0; }\nmain { padding-bottom: calc(var(--sticky-bar-h, 72px) + env(safe-area-inset-bottom)); }",
    ),
    "FUNC-NO-PRIMARY-CTA": T(
        "functional", "navigation", "high",
        "No clear way to {goal_label} was found",
        "None of the {clickable_count} visible controls on {url} are labelled in a way that leads to the goal ({goal_label}).",
        "Visitors who arrive wanting to {goal_label} have no obvious next step.",
        "Add one clearly labelled primary button for this goal on the first screen.",
        '<a class="btn btn-primary" href="/signup">Create your free account</a>',
    ),
    "FUNC-FORM-SILENT-FAILURE": T(
        "functional", "forms", "high",
        "Submitting the form empty gives no feedback",
        "After pressing submit with the required fields empty, nothing visible changed: no error text, no focus move, "
        "no browser validation.",
        "A visitor who makes a mistake gets no signal at all and is likely to give up or retry blindly.",
        "Validate on submit and show a message next to each invalid field; move focus to the first one.",
        '<input id="email" type="email" required aria-describedby="email-err">\n<p id="email-err" role="alert">Enter a valid email address</p>',
    ),
    "FUNC-BROKEN-LINK": T(
        "functional", "navigation", "high",
        "A link leads to an error page ({status})",
        "Following \"{name}\" loaded {url} which answered HTTP {status}.",
        "Visitors who follow this link land on an error page and have to find their own way back.",
        "Fix or remove the link, or redirect the old address to the right page.",
        '<a href="/pricing">Pricing</a>   <!-- point to a URL that exists -->',
    ),
    "FUNC-FAILED-REQUEST": T(
        "functional", "reliability", "medium",
        "{count} request(s) failed while using the page",
        "The browser received errors for: {samples_txt}.",
        "Parts of the page (data, images, scripts) may be missing or stale for visitors.",
        "Check the failing endpoints / asset URLs and fix or remove the references.",
        "",
    ),
    "FUNC-CONSOLE-ERROR": T(
        "functional", "reliability", "medium",
        "JavaScript errors appear in the console ({count})",
        "The page logged errors while the agent used it: {samples_txt}.",
        "Script errors often mean a feature silently stopped working for some visitors.",
        "Reproduce with DevTools open, fix the failing script, and add error monitoring.",
        "",
    ),
    "FUNC-BROKEN-IMAGE": T(
        "functional", "content", "low",
        "{count} image(s) failed to load",
        "The image URL returned an error or is not a valid image: {samples_txt}.",
        "Visitors see empty boxes where content should be, which looks unfinished.",
        "Fix the image paths or remove the elements; add width/height so layout does not jump.",
        '<img src="/images/hero.jpg" alt="Product photo" width="1200" height="600">',
    ),
    # ------------------------------------------------------------------ usability
    "UX-CTA-BELOW-FOLD": T(
        "usability", "visual hierarchy", "medium",
        "Main button \"{name}\" is below the fold on a {vw}px-wide screen",
        "The button's top edge is at y={y}px but the first screen is only {vh}px tall.",
        "Visitors have to scroll to discover the main action; anyone who does not scroll never sees it.",
        "Move the primary action above the fold, or pin it to a sticky bar on small screens.",
        '<a class="btn btn-primary cta-sticky" href="/cart">Go to checkout</a>\n\n.cta-sticky { position: sticky; bottom: 0; width: 100%; }',
    ),
    "UX-VAGUE-LABELS": T(
        "usability", "copy", "low",
        "Several links share a vague label (\"{top_label}\" x{top_count})",
        "{total} links use generic text like \"{top_label}\", so their purpose is unclear out of context.",
        "People scanning the page, and screen-reader users listing links, cannot tell where each link goes.",
        "Name each link after its destination.",
        '<a href="/pricing">See pricing plans</a>   <!-- instead of "Learn more" -->',
    ),
    "UX-DEAD-END": T(
        "usability", "navigation", "medium",
        "\"{title}\" is a dead end",
        "After opening {url} there is no visible way to continue toward the goal, only {link_count} link(s).",
        "A visitor who lands here by mistake has nowhere to go except the browser back button.",
        "Keep the main navigation and a clear next step on every page.",
        '<header><nav>...main navigation...</nav></header>\n<a class="btn btn-primary" href="/signup">Get started</a>',
    ),
    "UX-BACK-BROKEN": T(
        "usability", "navigation", "medium",
        "The browser Back button does not return to the previous page",
        "After going back from {from_url} the browser ended on {url} instead of {expected}.",
        "Visitors who back out of a mistake lose their place.",
        "Use real links or history.pushState so Back returns to the previous view.",
        "",
    ),
    "UX-PASSWORD-RULES-HIDDEN": T(
        "usability", "forms", "medium",
        "Password rules are not shown before the visitor types",
        "The password field has validation rules ({rules}) but no visible hint next to it.",
        "Visitors only learn the rules after a failed attempt.",
        "Show the rules under the field and link them with aria-describedby.",
        '<input id="pw" type="password" minlength="8" aria-describedby="pw-hint">\n<p id="pw-hint">At least 8 characters, one number.</p>',
    ),
    "UX-WRONG-INPUT-TYPE": T(
        "usability", "forms", "low",
        "{count} field(s) use the wrong input type",
        "Fields look like email/phone inputs but use type=\"text\": {samples_txt}.",
        "Phones show the full keyboard instead of the email/number keyboard, and browsers cannot validate the value.",
        "Use type=\"email\" / type=\"tel\" and inputmode where appropriate.",
        '<input type="email" name="email" autocomplete="email">\n<input type="tel" name="phone" autocomplete="tel">',
    ),
    "UX-NO-AUTOCOMPLETE": T(
        "usability", "forms", "low",
        "Personal-data fields do not use autocomplete",
        "{count} field(s) ask for name/email/address without an autocomplete attribute: {samples_txt}.",
        "Visitors must retype information their browser could fill in one tap.",
        "Add the matching autocomplete token to each field.",
        '<input name="email" type="email" autocomplete="email">',
    ),
    "UX-SEARCH-EMPTY-DEADEND": T(
        "usability", "search", "high",
        "A search with no results is a dead end",
        "Searching for a term that cannot match showed \"{message}\" and no suggestion, filter reset or alternative.",
        "Visitors who mistype a word are stuck with nothing to click.",
        "Offer spelling suggestions, popular items, or a clear-search button on the empty state.",
        '<p>No results for "xyz".</p>\n<a href="/search">Clear search</a> · <a href="/popular">Browse popular items</a>',
    ),
    "UX-NO-SKIP-OPTION": T(
        "usability", "onboarding", "medium",
        "The {steps}-step flow cannot be skipped or closed",
        "No skip, close or later control was found in any of the {steps} steps.",
        "Returning or impatient visitors are forced through every step.",
        "Add a visible Skip / Not now control and let people leave the flow.",
        '<button type="button" class="link">Skip for now</button>',
    ),
    "UX-TASK-ABANDONED": T(
        "usability", "task flow", "high",
        "Task not completed: {persona_label} gave up after {seconds}s",
        "The agent spent {steps} steps and {seconds}s without finishing the goal ({reason}).",
        "A real visitor with this profile would most likely have left before finishing.",
        "Follow the other findings for this persona: they point to where the flow stopped.",
        "",
    ),
    "UX-TOO-MANY-STEPS": T(
        "usability", "task flow", "low",
        "Finishing the task took {steps} steps (expected about {expected})",
        "The path to the goal passes through extra pages or repeated clicks.",
        "Every extra step loses some visitors.",
        "Remove unnecessary pages and merge steps where possible.",
        "",
    ),
    # --------------------------------------------------------------- accessibility
    "A11Y-INPUT-NO-LABEL": T(
        "accessibility", "forms", "high",
        "{count} form field(s) have no label",
        "Fields rely on placeholder text only, which disappears while typing and is not read reliably by screen readers: {samples_txt}.",
        "People using screen readers, and anyone who forgets what a field was for, cannot tell what to enter.",
        "Give every field a visible <label> connected with for/id.",
        '<label for="email">Email</label>\n<input id="email" type="email" autocomplete="email">',
    ),
    "A11Y-BUTTON-NO-NAME": T(
        "accessibility", "interaction", "high",
        "{count} button(s) or link(s) have no accessible name",
        "Icon-only controls without text or aria-label: {samples_txt}.",
        "Screen readers announce just \"button\" or \"link\", so the purpose is unknown.",
        "Add visible text or an aria-label that says what the control does.",
        '<button aria-label="Open menu"><svg aria-hidden="true">...</svg></button>',
    ),
    "A11Y-IMG-NO-ALT": T(
        "accessibility", "content", "medium",
        "{count} image(s) have no alt attribute",
        "Images without alt: {samples_txt}.",
        "Screen-reader users hear the file name or nothing, and miss the image's meaning.",
        "Describe meaningful images; use alt=\"\" for decorative ones.",
        '<img src="chart.png" alt="Sales grew 20% in Q3">\n<img src="divider.svg" alt="">',
    ),
    "A11Y-ERRORS-NOT-ANNOUNCED": T(
        "accessibility", "forms", "high",
        "Form errors are not announced to assistive technology",
        "Error messages appeared ({message}) but are not in a live region, fields are not marked aria-invalid and are not linked with aria-describedby.",
        "Screen-reader and keyboard users do not know the submit failed or what to fix.",
        "Put errors in role=\"alert\", mark invalid fields with aria-invalid and move focus to the first error.",
        '<input id="email" aria-invalid="true" aria-describedby="email-err">\n<p id="email-err" role="alert">Enter a valid email</p>',
    ),
    "A11Y-NO-FOCUS-INDICATOR": T(
        "accessibility", "keyboard", "high",
        "Keyboard focus is not visible on {count} control(s)",
        "Focusing these controls with Tab shows no outline or style change: {samples_txt}. Often caused by outline: none.",
        "Keyboard users cannot see where they are on the page.",
        "Restore a clear :focus-visible style.",
        ":focus-visible { outline: 3px solid #1d4ed8; outline-offset: 2px; }",
    ),
    "A11Y-FOCUS-TRAP": T(
        "accessibility", "keyboard", "critical",
        "Keyboard focus gets stuck in a small group of controls",
        "After {tabs} Tab presses focus only visited {unique} distinct controls ({samples_txt}) while the page has more.",
        "Keyboard-only visitors cannot reach the rest of the page, including the main action.",
        "Make sure only open modal dialogs trap focus, and release it when they close.",
        "",
    ),
    "A11Y-CTA-NOT-KEYBOARD": T(
        "accessibility", "keyboard", "critical",
        "\"{name}\" cannot be reached with the keyboard",
        "Pressing Tab {tabs} times never focused the main action ({selector}). It is probably a <div>/<span> with a click handler instead of a button or link.",
        "Keyboard and switch-device users cannot complete the task at all.",
        "Use a real <button> or <a href>, or add role, tabindex=\"0\" and key handlers.",
        '<button type="button" class="cta">Create account</button>',
    ),
    "A11Y-NO-SKIP-LINK": T(
        "accessibility", "keyboard", "low",
        "{tab_stops} Tab presses are needed to reach the main action; there is no skip link",
        "Keyboard users must tab through the whole header/navigation on every page.",
        "It makes every page slow to use without a mouse.",
        "Add a \"Skip to main content\" link as the first focusable element.",
        '<a class="skip-link" href="#main">Skip to main content</a>\n<main id="main">...</main>',
    ),
    "A11Y-LOW-CONTRAST": T(
        "accessibility", "visual", "medium",
        "{total} text element(s) have too little contrast (worst {worst}:1)",
        "Text/background pairs below WCAG AA (4.5:1, or 3:1 for large text), e.g. {samples_txt}.",
        "Low-vision visitors, and anyone in bright light, struggle to read this text.",
        "Darken the text or lighten the background until the ratio is at least 4.5:1.",
        ".muted { color: #595959; }   /* 7:1 on white */",
    ),
    "A11Y-NO-LANG": T(
        "accessibility", "content", "low",
        "The page does not declare its language",
        "The <html> element has no lang attribute.",
        "Screen readers may use the wrong voice and pronunciation.",
        "Add lang to the html element.",
        '<html lang="en">',
    ),
    "A11Y-HEADING-STRUCTURE": T(
        "accessibility", "content", "low",
        "The page has {h1_count} <h1> headings",
        "A page should have exactly one main heading.",
        "Screen-reader users navigate by headings and lose the page outline.",
        "Use one <h1> and nest the rest in order.",
        "",
    ),
    "A11Y-ZOOM-BLOCKED": T(
        "accessibility", "visual", "medium",
        "Pinch-zoom is disabled ({content})",
        "The viewport meta tag blocks scaling (user-scalable=no or maximum-scale=1).",
        "Low-vision visitors cannot enlarge the page on their phone.",
        "Remove user-scalable=no and maximum-scale.",
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
    ),
    "A11Y-REFLOW": T(
        "accessibility", "visual", "medium",
        "Content needs horizontal scrolling at 200% zoom",
        "At a {vw}px-wide viewport the page is {doc_width}px wide.",
        "Low-vision visitors who zoom in must scroll sideways to read each line.",
        "Use responsive layout (max-width: 100%, flexible grids) so content reflows.",
        "img, table, pre { max-width: 100%; }\n.container { width: min(100%, 72rem); }",
    ),
    "A11Y-SMALL-TARGET": T(
        "accessibility", "touch", "low",
        "{count} tap target(s) are smaller than 44x44px",
        "Smallest: {samples_txt}.",
        "People tap the wrong control, especially one-handed or with motor difficulties.",
        "Make interactive elements at least 44x44px (24x24px is the WCAG minimum).",
        ".btn, a.nav-link { min-height: 44px; min-width: 44px; padding: 12px; }",
    ),
    # ---------------------------------------------------------------------- mobile
    "MOB-NO-VIEWPORT-META": T(
        "usability", "mobile", "high",
        "The page has no mobile viewport tag",
        "Without <meta name=\"viewport\"> phones render the page as a ~980px desktop page and shrink it.",
        "Text is tiny and visitors must pinch and pan to use the site.",
        "Add the viewport meta tag.",
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
    ),
    "MOB-HORIZONTAL-SCROLL": T(
        "usability", "mobile", "medium",
        "The page scrolls sideways on a {vw}px screen",
        "The page is {doc_width}px wide, wider than the {vw}px screen.",
        "Sideways scrolling feels broken and hides content.",
        "Find the element wider than the screen (often an image, table or fixed width) and make it flexible.",
        "img, video, table { max-width: 100%; }\nbody { overflow-x: hidden; }   /* last resort */",
    ),
    # ----------------------------------------------------------------- performance
    "PERF-SLOW-LOAD": T(
        "performance", "load", "medium",
        "The page takes {seconds}s to finish loading",
        "The load event fired after {load_ms}ms (first byte after {ttfb_ms}ms).",
        "Long waits make visitors leave before the page is usable.",
        "Compress and lazy-load images, defer non-critical scripts, and use caching or a CDN.",
        '<img src="hero.webp" loading="lazy" width="1200" height="600" alt="...">\n<script src="app.js" defer></script>',
    ),
    "PERF-SLOW-ACTION": T(
        "performance", "response", "medium",
        "\"{name}\" takes {seconds}s to respond",
        "After the action the page needed {ms}ms to react and showed no loading indicator.",
        "Without feedback visitors click again or leave.",
        "Show a loading state immediately and speed up the request.",
        '<button aria-busy="true" disabled>Saving…</button>',
    ),
}


# Severity can depend on the evidence. Return one of SEVERITY_ORDER.
def _sev_load(ev: dict) -> str:
    return "high" if ev.get("load_ms", 0) > 6000 else "medium"


def _sev_below_fold(ev: dict) -> str:
    return "high" if ev.get("vw", 1000) < 500 else "medium"


def _sev_contrast(ev: dict) -> str:
    if ev.get("total", 0) >= 10 or ev.get("worst", 21) < 2.5 or ev.get("in_cta"):
        return "high"
    return "medium"


def _sev_small_target(ev: dict) -> str:
    return "medium" if ev.get("tiny", 0) > 0 else "low"


def _sev_count(low_until: int) -> Callable[[dict], str]:
    return lambda ev: "low" if ev.get("count", 1) <= low_until else "medium"


def _sev_slow_action(ev: dict) -> str:
    return "high" if ev.get("ms", 0) > 6000 else "medium"


def _sev_labels(ev: dict) -> str:
    return "medium" if ev.get("total", 0) >= 5 else "low"


SEVERITY_RULES: dict[str, Callable[[dict], str]] = {
    "PERF-SLOW-LOAD": _sev_load,
    "PERF-SLOW-ACTION": _sev_slow_action,
    "UX-CTA-BELOW-FOLD": _sev_below_fold,
    "A11Y-LOW-CONTRAST": _sev_contrast,
    "A11Y-SMALL-TARGET": _sev_small_target,
    "A11Y-IMG-NO-ALT": _sev_count(2),
    "FUNC-BROKEN-IMAGE": _sev_count(2),
    "FUNC-CONSOLE-ERROR": _sev_count(1),
    "UX-VAGUE-LABELS": _sev_labels,
}

# If a persona could not finish its task, these findings are what stopped it: raise them to critical.
BLOCKER_CODES = {"FUNC-DEAD-CLICK", "FUNC-CLICK-BLOCKED", "FUNC-NO-PRIMARY-CTA", "A11Y-CTA-NOT-KEYBOARD", "A11Y-FOCUS-TRAP"}


def worse(a: str, b: str) -> str:
    return a if SEVERITY_ORDER.index(a) <= SEVERITY_ORDER.index(b) else b


def _samples_txt(ev: dict) -> str:
    samples = ev.get("samples") or []
    parts = []
    for s in samples[:3]:
        parts.append(str(s.get("text") or s.get("sel") or s.get("url") or s) if isinstance(s, dict) else str(s))
    return "; ".join(parts) if parts else "see screenshot"


def build_issue(code: str, findings: Iterable[Finding], persona_labels: dict[str, str], failed: set[str]) -> dict:
    """Merge every Finding with the same code into one issue dict."""
    fs = sorted(findings, key=lambda f: f.step)
    tpl = CATALOG[code]
    # merge evidence: keep the worst/biggest numbers, union the samples
    ev: dict[str, Any] = {}
    samples: list = []
    for f in fs:
        for k, v in f.evidence.items():
            if k == "samples":
                for s in v:
                    if s not in samples:
                        samples.append(s)
            elif isinstance(v, (int, float)) and isinstance(ev.get(k), (int, float)):
                ev[k] = max(ev[k], v) if k not in ("worst",) else min(ev[k], v)
            else:
                ev.setdefault(k, v)
    ev["samples"] = samples[:6]
    ev["samples_txt"] = _samples_txt(ev)
    ev.setdefault("selector", fs[0].selector or "?")
    ev.setdefault("url", fs[0].url)
    ev.setdefault("persona_label", persona_labels.get(fs[0].persona, fs[0].persona))
    if "overlapPx" in ev:
        ev["overlap_txt"] = f" by {ev['overlapPx']}px"
    ev.setdefault("overlap_txt", "")

    severities = [f.severity for f in fs if f.severity]
    sev = SEVERITY_RULES.get(code, lambda _e: tpl.severity)(ev)
    for s in severities:
        sev = worse(sev, s)
    personas = sorted({f.persona for f in fs})
    if code in BLOCKER_CODES and failed & set(personas):
        sev = "critical"

    shot = next((f.screenshot for f in fs if f.screenshot), None)
    return {
        "code": code,
        "severity": sev,
        "category": tpl.category,
        "subcategory": tpl.subcategory,
        "title": tpl.fmt(tpl.title, ev),
        "found_by": personas,
        "found_at_step": min(f.step for f in fs),
        "likely_cause": tpl.fmt(tpl.cause, ev),
        "impact": tpl.fmt(tpl.impact, ev),
        "suggested_fix": tpl.fmt(tpl.fix, ev),
        "fix_code": tpl.fix_code,
        "screenshot_path": shot,
        "pages": sorted({f.url for f in fs}),
        "occurrences": len(fs),
        "evidence": {k: v for k, v in ev.items() if k not in ("samples_txt", "overlap_txt")},
        "detected_by": "browser",
    }
