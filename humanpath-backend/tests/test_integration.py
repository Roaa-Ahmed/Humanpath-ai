"""Real Chromium against demo_site/. Skipped automatically if Chromium cannot start."""
import asyncio
from types import SimpleNamespace

import pytest

from app.browser import BrowserRunner, RunnerConfig
from app.engine import Engine

pytestmark = pytest.mark.asyncio

EXPECTED_ON_BAD = {
    "A11Y-CTA-NOT-KEYBOARD", "A11Y-ERRORS-NOT-ANNOUNCED", "A11Y-INPUT-NO-LABEL", "A11Y-LOW-CONTRAST",
    "A11Y-NO-FOCUS-INDICATOR", "A11Y-NO-LANG", "A11Y-IMG-NO-ALT", "A11Y-SMALL-TARGET", "FUNC-BROKEN-IMAGE",
    "FUNC-CONSOLE-ERROR", "FUNC-FAILED-REQUEST", "MOB-NO-VIEWPORT-META", "UX-CTA-BELOW-FOLD", "UX-DEAD-END",
    "UX-PASSWORD-RULES-HIDDEN", "UX-VAGUE-LABELS", "UX-WRONG-INPUT-TYPE", "UX-TASK-ABANDONED",
}


@pytest.fixture
def engine(tmp_path):
    e = Engine.__new__(Engine)
    Engine.__init__(e)
    e.runner = BrowserRunner(RunnerConfig(allow_private_hosts=True, think_scale=0, runs_dir=tmp_path))
    return e


async def run_site(engine, url, goal="signup"):
    run = engine.create_run(SimpleNamespace(url=url, goal=goal, personas=[], scenario_id=None,
                                            confirm_ownership=True, parent_run_id=None))
    run["_base"] = ""
    await engine._run_browser(run)
    return run


async def test_bad_site_findings_good_site_clean_and_compare(engine, demo_url):
    try:
        bad = await run_site(engine, demo_url + "/bad/")
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"browser unavailable: {exc}")
    if bad["engine"] != "browser":
        pytest.skip(bad.get("engine_note", "no browser"))
    found = {i["code"] for i in bad["issues"]}
    assert EXPECTED_ON_BAD <= found, EXPECTED_ON_BAD - found
    keyboard = next(a for a in bad["agents"] if a["persona"] == "keyboard_lowvision")
    assert keyboard["goal_reached"] is False                 # div-button cannot be used with a keyboard
    assert next(i for i in bad["issues"] if i["code"] == "A11Y-CTA-NOT-KEYBOARD")["severity"] == "critical"
    shots = [i for i in bad["issues"] if i["has_screenshot"]]
    assert shots and all((engine.runs_dir / bad["id"] / i["screenshot_url"].rsplit("/", 1)[1]).is_file() for i in shots)
    assert (engine.runs_dir / bad["id"] / "trace-new_user.json").is_file()

    good = await run_site(engine, demo_url + "/good/")
    assert good["issues"] == []                               # no false positives on the fixed site
    assert all(a["goal_reached"] for a in good["agents"])
    cmp = engine.compare(bad, good)
    assert cmp["issues"]["remaining"] == [] and cmp["issues"]["new"] == []
    assert cmp["delta"]["ux_score"] > 50


async def test_unreachable_site_is_reported_not_crashed(engine):
    run = await run_site(engine, "http://127.0.0.1:9/")
    if run["engine"] != "browser":
        pytest.skip("no browser")
    assert [i["code"] for i in run["issues"]] == ["FUNC-SITE-UNREACHABLE"]
    assert run["summary"]["tasks_completed"] == 0
