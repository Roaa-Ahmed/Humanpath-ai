import asyncio

from app.browser.config import PROFILES, goal_for
from app.browser.planner import HeuristicPlanner, PlannerContext, fake_value
from tests.conftest import fake_el, fake_obs


def test_fake_data_is_synthetic():
    email = fake_value(fake_el(tag="input", type="email", isField=True), "ab12", "pw")
    assert email.endswith("@example.com")                      # reserved domain: never a real mailbox
    assert fake_value(fake_el(tag="input", type="tel", isField=True), "x", "pw").startswith("+1555")
    assert fake_value(fake_el(tag="input", type="password", isField=True), "x", "Secret!") == "Secret!"


def ctx(obs, profile="new_user", goal="signup", history=None, **kw):
    return PlannerContext(profile=PROFILES[profile], goal=goal_for(goal), obs=obs, history=history or [], step=2,
                          start_url="https://t.test/", elapsed_s=1.0, **kw)


def run(coro):
    return asyncio.run(coro)


def test_picks_primary_button_not_footer_link():
    footer = fake_el(id="1", name="Get started with our terms of service and privacy policy", cls="", rect={"x": 0, "y": 2000, "w": 200, "h": 14}, inView=False)
    cta = fake_el(id="2", name="Sign up", tag="button", cls="btn btn-primary")
    p = HeuristicPlanner(PROFILES["mobile_impatient"], goal_for("signup"))
    p.prelude_done = True
    a = run(p.next_action(ctx(fake_obs([footer, cta]), "mobile_impatient")))
    assert a.type == "click" and a.target == "2" and a.goal_click


def test_gives_up_with_a_reason_when_there_is_no_cta():
    p = HeuristicPlanner(PROFILES["new_user"], goal_for("signup"))
    p.prelude_done, p.cta_scrolls = True, 3
    a = run(p.next_action(ctx(fake_obs([fake_el(name="Pricing", text="Pricing")]))))
    assert a.type == "finish" and a.goal_reached is False and a.meta["no_cta"]


def test_never_fills_card_details():
    form = {"index": 0, "visible": True, "fields": ["3"], "submit": None, "hasPayment": True, "hasPassword": False}
    card = fake_el(id="3", tag="input", type="text", isField=True, formIndex=0, payment=True)
    p = HeuristicPlanner(PROFILES["new_user"], goal_for("checkout"))
    p.prelude_done = True
    a = run(p.next_action(ctx(fake_obs([card], forms=[form]), goal="checkout")))
    assert a.type == "finish" and a.goal_reached and a.meta["stopped_at_payment"]


def test_submission_can_be_disabled():
    form = {"index": 0, "visible": True, "fields": ["3"], "submit": "4", "hasPayment": False, "hasPassword": False}
    name = fake_el(id="3", tag="input", type="text", isField=True, formIndex=0, name="Name")
    sub = fake_el(id="4", tag="button", isSubmit=True, formIndex=0, name="Create")
    p = HeuristicPlanner(PROFILES["new_user"], goal_for("signup"))
    p.prelude_done, p.filled = True, {"3"}
    a = run(p.next_action(ctx(fake_obs([name, sub], forms=[form]), allow_submit=False)))
    assert a.type == "finish" and "disabled" in a.reason
