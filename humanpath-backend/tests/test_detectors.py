from app.browser import detectors
from app.browser.config import PROFILES
from app.browser.models import Action, ActionResult
from tests.conftest import fake_el, fake_obs

MOBILE, KEYB, NEW = PROFILES["mobile_impatient"], PROFILES["keyboard_lowvision"], PROFILES["new_user"]


def codes(findings):
    return {f.code for f in findings}


def test_clean_page_has_no_findings():
    assert detectors.check_page(fake_obs([fake_el()]), NEW, 1) == []


def test_mobile_page_problems():
    obs = fake_obs([fake_el()], viewportMeta=None, docWidth=600, lang="")
    assert {"MOB-NO-VIEWPORT-META", "MOB-HORIZONTAL-SCROLL", "A11Y-NO-LANG"} <= codes(detectors.check_page(obs, MOBILE, 1))


def test_zoom_blocked_and_reflow_for_low_vision():
    obs = fake_obs([fake_el()], viewportMeta="width=device-width, user-scalable=no", docWidth=900, viewport={"w": 640, "h": 400})
    assert {"A11Y-ZOOM-BLOCKED", "A11Y-REFLOW"} <= codes(detectors.check_page(obs, KEYB, 1))


def test_placeholder_only_field_is_unlabelled():
    field = fake_el(tag="input", type="text", isField=True, hasLabel=False, placeholder="Email", name="")
    assert "A11Y-INPUT-NO-LABEL" in codes(detectors.check_page(fake_obs([field]), NEW, 1))


def test_inline_links_are_exempt_from_tap_target_size():
    small = [fake_el(id=str(i), rect={"x": 0, "y": 0, "w": 30, "h": 14}, inline=True) for i in range(4)]
    assert "A11Y-SMALL-TARGET" not in codes(detectors.check_page(fake_obs(small), MOBILE, 1))
    small = [fake_el(id=str(i), rect={"x": 0, "y": 0, "w": 30, "h": 14}) for i in range(4)]
    assert "A11Y-SMALL-TARGET" in codes(detectors.check_page(fake_obs(small), MOBILE, 1))


def test_cta_below_fold_uses_page_coordinates():
    cta = fake_el(rect={"x": 0, "y": 1004, "w": 120, "h": 48})
    obs = fake_obs([cta], scroll={"x": 0, "y": 400, "maxY": 900})   # already scrolled: still below the first screen
    assert detectors.check_cta_position(obs, cta, MOBILE, 2).code == "UX-CTA-BELOW-FOLD"
    assert detectors.check_cta_position(obs, fake_el(rect={"x": 0, "y": 200, "w": 1, "h": 1}), MOBILE, 2) is None


def test_dead_click_needs_no_visible_effect():
    act = Action("click", target="1", goal_click=True)
    dead = ActionResult(effects={"requests": 3})            # an analytics ping is not a visible effect
    assert "FUNC-DEAD-CLICK" in codes(detectors.check_action(act, dead, fake_el(), None, NEW, 3, None))
    alive = ActionResult(effects={"mutated": True})
    assert detectors.check_action(act, alive, fake_el(), None, NEW, 3, None) == []


def test_blocked_click_reports_the_covering_element():
    res = ActionResult(ok=False, error_kind="blocked")
    out = detectors.check_action(Action("click", target="1"), res, fake_el(), {"by": "div.cookie", "byPosition": "fixed", "overlapPx": 40}, NEW, 3, None)
    assert out[0].code == "FUNC-CLICK-BLOCKED" and out[0].evidence["by"] == "div.cookie"


def test_form_feedback_cases():
    res = ActionResult()
    assert detectors.check_form_feedback({"nativeInvalid": 2}, res, NEW, 4, "u") is None   # browser explained it
    f = detectors.check_form_feedback({"errors": [], "added": [{"text": "Fill all", "sel": "#e", "inLive": False}]}, res, NEW, 4, "u")
    assert f.code == "A11Y-ERRORS-NOT-ANNOUNCED"
    ok = {"errors": [], "added": [{"text": "Fill all", "sel": "#e", "inLive": True}]}
    assert detectors.check_form_feedback(ok, res, NEW, 4, "u") is None
    assert detectors.check_form_feedback({"errors": [], "added": []}, res, NEW, 4, "u").code == "FUNC-FORM-SILENT-FAILURE"


def test_keyboard_sweep_findings():
    cta = fake_el(id="9")
    obs = fake_obs([cta] + [fake_el(id=str(i)) for i in range(1, 8)])
    seen = [{"none": False, "id": str(i), "name": f"l{i}", "sel": f"a{i}", "indicator": False, "inDialog": False} for i in range(1, 6)]
    got = codes(detectors.check_keyboard_sweep(seen, obs, cta, KEYB, 2, wrapped=True))
    assert {"A11Y-NO-FOCUS-INDICATOR", "A11Y-CTA-NOT-KEYBOARD"} <= got
    trap = [{"none": False, "id": str(i % 2), "name": "x", "sel": "x", "indicator": True, "inDialog": False} for i in range(22)]
    assert "A11Y-FOCUS-TRAP" in codes(detectors.check_keyboard_sweep(trap, obs, None, KEYB, 2))


def test_empty_search_dead_end_vs_helpful():
    assert detectors.check_empty_search(fake_obs(textExcerpt="No results found"), NEW, 5).code == "UX-SEARCH-EMPTY-DEADEND"
    assert detectors.check_empty_search(fake_obs(textExcerpt="No results. Try browsing popular items"), NEW, 5) is None
