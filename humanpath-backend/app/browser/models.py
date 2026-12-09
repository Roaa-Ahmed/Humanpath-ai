"""Plain data types shared by the browser engine, the planner (Member 3) and QA (Member 5)."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Optional

# Every action type the session knows how to execute.
ACTION_TYPES = (
    "navigate", "click", "type", "select", "check", "scroll", "press", "hover", "back", "wait",
    "probe_keyboard",   # press Tab N times and record where focus goes
    "probe_form",       # submit the form empty to see how errors are shown
    "finish",           # the planner says: done (goal_reached tells whether the task succeeded)
)


@dataclass
class Action:
    """One thing an agent wants to do. ``target`` is the ``data-hp-id`` from the last Observation."""

    type: str
    label: str = ""                 # human sentence for the UI, e.g. "Clicking the main call to action"
    target: Optional[str] = None
    text: Optional[str] = None      # for type / select
    key: Optional[str] = None       # for press
    dy: int = 0                     # for scroll
    url: Optional[str] = None       # for navigate
    reason: str = ""                # why the agent chose this (shown in the report timeline)
    goal_click: bool = False        # this is the main call-to-action: a click that does nothing is a finding
    goal_reached: Optional[bool] = None   # only for type == "finish"
    meta: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.type not in ACTION_TYPES:
            raise ValueError(f"Unknown action type '{self.type}'")


@dataclass
class ActionResult:
    ok: bool = True
    error: Optional[str] = None
    error_kind: Optional[str] = None        # blocked | hidden | disabled | timeout | not_found | nav_failed
    url_before: str = ""
    url_after: str = ""
    duration_ms: int = 0
    effects: dict[str, Any] = field(default_factory=dict)   # url_changed, mutated, requests, popup, ...
    data: dict[str, Any] = field(default_factory=dict)      # probe output (keyboard sweep, form feedback)

    @property
    def had_effect(self) -> bool:
        """Something a visitor can see happened (a network request alone does not count)."""
        return any(bool(self.effects.get(k)) for k in
                   ("url_changed", "mutated", "popup", "download", "scrolled", "focus_changed"))


@dataclass
class Finding:
    """One piece of evidence that something is wrong. Many findings merge into one Issue."""

    code: str
    persona: str
    step: int
    url: str
    evidence: dict[str, Any] = field(default_factory=dict)
    selector: str = ""
    hp_id: Optional[str] = None
    severity: Optional[str] = None          # None -> the catalog decides
    screenshot: Optional[str] = None        # path relative to the run folder
    message: str = ""


@dataclass
class StepRecord:
    index: int
    persona: str
    label: str
    action: str
    type: str
    ok: bool
    url: str
    duration_ms: int
    ts: str
    error: Optional[str] = None
    screenshot: Optional[str] = None
    effects: dict[str, Any] = field(default_factory=dict)
    reason: str = ""


class Observation:
    """A snapshot of the page, with the lookups a planner needs."""

    def __init__(self, raw: dict[str, Any]) -> None:
        self.raw = raw
        self.url: str = raw.get("url", "")
        self.title: str = raw.get("title", "")
        self.elements: list[dict] = raw.get("elements", [])
        self.forms: list[dict] = raw.get("forms", [])
        self.viewport: dict = raw.get("viewport", {"w": 0, "h": 0})
        self._by_id = {e["id"]: e for e in self.elements}

    def __getitem__(self, key: str) -> Any:
        return self.raw[key]

    def get(self, key: str, default: Any = None) -> Any:
        return self.raw.get(key, default)

    def el(self, hp_id: Optional[str]) -> Optional[dict]:
        return self._by_id.get(hp_id) if hp_id else None

    @property
    def text(self) -> str:
        return self.raw.get("textExcerpt", "")

    def clickables(self) -> list[dict]:
        out = []
        for e in self.elements:
            if e["disabled"] or e["isField"]:
                continue
            out.append(e)
        return out

    def find_by_pattern(self, pattern: re.Pattern, exclude: Optional[set[str]] = None) -> list[dict]:
        exclude = exclude or set()
        hits = []
        for e in self.clickables():
            label = e["name"] or e["text"]
            if label and pattern.search(label) and e["id"] not in exclude and label.lower() not in exclude:
                hits.append(e)
        return hits

    def form_fields(self, form_index: int) -> list[dict]:
        return [e for e in self.elements if e["formIndex"] == form_index and e["isField"]]

    def fillable_fields(self) -> list[dict]:
        return [e for e in self.elements if e["isField"] and not e["disabled"] and e["type"] not in ("hidden", "file")]

    def summary(self, limit: int = 40) -> dict:
        """Compact view for an LLM planner (Member 3): small, no coordinates, stable ids."""
        return {
            "url": self.url, "title": self.title, "text": self.text[:500],
            "viewport": self.viewport, "scroll": self.raw.get("scroll"),
            "elements": [
                {"id": e["id"], "tag": e["tag"], "type": e["type"], "name": e["name"][:60],
                 "href": e["href"][:80], "required": e["required"], "in_view": e["inView"], "disabled": e["disabled"]}
                for e in self.elements[:limit]
            ],
        }
