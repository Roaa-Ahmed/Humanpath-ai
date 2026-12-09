"""Browser profiles (one per persona), goal specs and runner settings."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class PersonaProfile:
    """How one persona's browser looks and behaves.

    The ids match ``data/seed.json`` so the front-end cards line up.
    """

    id: str
    viewport: tuple[int, int] = (1366, 768)
    device: Optional[str] = None          # name from playwright.devices, e.g. "iPhone 13"
    device_scale_factor: float = 1.0
    touch: bool = False
    keyboard_only: bool = False
    explores_first: bool = False          # wanders before doing the task
    think_ms: tuple[int, int] = (250, 600)  # pause between actions (humans are not instant)
    patience_s: float = 90.0              # gives up after this long
    max_steps: int = 14
    reads_hero: bool = True               # scrolls the first screen before acting


PROFILES: dict[str, PersonaProfile] = {
    "new_user": PersonaProfile(id="new_user", think_ms=(350, 800)),
    "confused_user": PersonaProfile(id="confused_user", explores_first=True, think_ms=(500, 1100), max_steps=16),
    "keyboard_lowvision": PersonaProfile(
        # Playwright cannot set browser zoom, so 200% zoom is emulated the way WCAG 1.4.4/1.4.10
        # describe it: half the CSS-pixel viewport at twice the pixel density.
        id="keyboard_lowvision", viewport=(640, 400), device_scale_factor=2.0, keyboard_only=True,
        think_ms=(300, 700), max_steps=18,
    ),
    "mobile_impatient": PersonaProfile(
        id="mobile_impatient", device="iPhone 13", touch=True, think_ms=(120, 300),
        patience_s=45.0, max_steps=12, reads_hero=False,
    ),
}


def profile_for(persona_id: str) -> PersonaProfile:
    return PROFILES.get(persona_id) or PersonaProfile(id=persona_id)


@dataclass(frozen=True)
class GoalSpec:
    """What 'doing the task' means for a goal id from the front-end."""

    id: str
    label: str
    cta: re.Pattern                 # text of the control that moves the user toward the goal
    success_text: re.Pattern        # text that shows the task finished
    success_url: re.Pattern
    expected_steps: int
    kind: str = "form"              # form | search | wizard


def _rx(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.I)


GOALS: dict[str, GoalSpec] = {
    "checkout": GoalSpec(
        "checkout", "Checkout",
        _rx(r"check\s*-?out|buy( now)?|add to (cart|bag|basket)|purchase|place order|pay|proceed|continue to|cart|order"),
        _rx(r"thank you|order (confirmed|placed|received|complete)|payment (successful|received)|confirmation|شكرا|تم الطلب"),
        _rx(r"(thank|confirm|success|complete|receipt)"),
        expected_steps=5,
    ),
    "signup": GoalSpec(
        "signup", "Sign-up",
        _rx(r"sign\s*-?\s*up|register|create (an )?account|join( now| us| free)?|get started|start (free|now|trial)|try (it )?free|اشترك|سجل|إنشاء حساب"),
        _rx(r"welcome|account (created|ready)|thanks? for (signing|joining|registering)|verify your (email|account)|check your (email|inbox)|you'?re (in|all set)|تم (التسجيل|إنشاء)"),
        _rx(r"(welcome|success|verify|confirm|thank|dashboard|onboarding)"),
        expected_steps=4,
    ),
    "onboarding": GoalSpec(
        "onboarding", "Onboarding",
        _rx(r"get started|start|next|continue|begin|let'?s go|ابدأ|التالي|متابعة"),
        _rx(r"you'?re all set|all done|setup complete|welcome aboard|finish(ed)?|dashboard|تم"),
        _rx(r"(done|complete|dashboard|welcome|home)"),
        expected_steps=5, kind="wizard",
    ),
    "search": GoalSpec(
        "search", "Search",
        _rx(r"search|find|بحث"),
        _rx(r"\d+\s+results?|results? for|showing|نتائج"),
        _rx(r"(search|results?|q=|query=|s=)"),
        expected_steps=4, kind="search",
    ),
}


def goal_for(goal_id: str) -> GoalSpec:
    key = (goal_id or "").strip().lower()
    if key in GOALS:
        return GOALS[key]
    for g in GOALS.values():
        if key in (g.label.lower(), g.label.lower().replace("-", "")):
            return g
    return GOALS["signup"]


@dataclass
class RunnerConfig:
    headless: bool = field(default_factory=lambda: _env_bool("HUMANPATH_HEADLESS", True))
    allow_private_hosts: bool = field(default_factory=lambda: _env_bool("HUMANPATH_ALLOW_PRIVATE", False))
    # Forms are filled with synthetic data and submitted unless this is False.
    # Forms that ask for card details are never submitted either way.
    allow_submit: bool = field(default_factory=lambda: _env_bool("HUMANPATH_ALLOW_SUBMIT", True))
    nav_timeout_ms: int = 20_000
    action_timeout_ms: int = 4_000
    agent_timeout_s: float = field(default_factory=lambda: float(os.getenv("HUMANPATH_AGENT_TIMEOUT", "120")))
    max_parallel_browsers: int = field(default_factory=lambda: int(os.getenv("HUMANPATH_MAX_BROWSERS", "4")))
    max_shots_per_agent: int = 12
    jpeg_quality: int = 72
    runs_dir: Path = field(default_factory=lambda: Path(
        os.getenv("HUMANPATH_RUNS_DIR", str(Path(__file__).resolve().parents[2] / "data" / "runs"))))
    # Slows every action down so you can watch it: HUMANPATH_SLOW_MO=300 with HUMANPATH_HEADLESS=0
    slow_mo_ms: int = field(default_factory=lambda: int(os.getenv("HUMANPATH_SLOW_MO", "0")))
    # 1.0 = human-like pauses between actions; 0 = as fast as possible (used by the tests)
    think_scale: float = field(default_factory=lambda: float(os.getenv("HUMANPATH_THINK_SCALE", "1.0")))
