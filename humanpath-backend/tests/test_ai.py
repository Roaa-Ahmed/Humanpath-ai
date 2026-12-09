"""Member 3 AI layer: unit tests with a scripted LLM (no key, no network) + real-browser runs on demo_site."""
import re
from types import SimpleNamespace

import pytest

from app.ai import AIOrchestrator, LLMError, LLMPlanner, MainAnalysisAgent, ScriptedLLM
from app.ai.analyst import ai_code
from app.browser import BrowserRunner, RunnerConfig
from app.browser.config import goal_for, profile_for
from app.browser.planner import PlannerContext
from app.engine import Engine

from tests.conftest import fake_el, fake_obs

pytestmark = pytest.mark.asyncio


def ctx_for(persona="new_user", elements=None, step=1, text="", url="https://t.test/", **raw):
    obs = fake_obs(elements=elements or [], textExcerpt=text, url=url, **raw)
    return PlannerContext(profile=profile_for(persona), goal=goal_for("signup"), obs=obs, history=[], step=step,
                          start_url="https://t.test/", elapsed_s=1.0)


def llm_answer(answer):
    return ScriptedLLM(lambda system, prompt, purpose: answer)


# ------------------------------------------------------------------ planner
async def test_valid_type_action_is_used():
    field = fake_el(id="3", tag="input", type="email", name="Email", text="", isField=True, href="")
    p = LLMPlanner(profile_for("new_user"), goal_for("signup"),
                   llm_answer({"thought": "I'll type my email", "frustration": 2,
                               "action": {"type": "type", "target": "3", "text": "a@example.com"}}))
    a = await p.next_action(ctx_for(elements=[field]))
    assert a.type == "type" and a.target == "3" and a.text == "a@example.com"
    assert p.filled == {"3": "a@example.com"} and p.llm_steps == 1 and p.fallback_steps == 0


async def test_hallucinated_id_falls_back_to_rules():
    p = LLMPlanner(profile_for("new_user"), goal_for("signup"),
                   llm_answer({"action": {"type": "click", "target": "999"}}))
    a = await p.next_action(ctx_for(elements=[fake_el(id="1")]))
    assert a.type != "" and p.fallback_steps == 1 and p.llm_steps == 0


async def test_llm_errors_switch_agent_to_rules_after_three():
    p = LLMPlanner(profile_for("new_user"), goal_for("signup"),
                   ScriptedLLM(lambda s, pr, pu: LLMError("down")))
    for step in range(1, 5):
        await p.next_action(ctx_for(elements=[fake_el(id="1")], step=step))
    assert p.disabled and p.fallback_steps == 4


async def test_success_needs_visible_proof():
    p = LLMPlanner(profile_for("new_user"), goal_for("signup"),
                   llm_answer({"action": {"type": "finish", "success": True, "reason": "done"}}))
    a = await p.next_action(ctx_for(text="Please fill the form"))
    assert a.type == "finish" and a.goal_reached is False
    assert any("confirmation" in n["title"].lower() for n in p.notes)


async def test_keyboard_persona_cannot_use_untabbable_control():
    div = fake_el(id="5", tag="div", name="Go", text="Go", tabbable=False)
    p = LLMPlanner(profile_for("keyboard_lowvision"), goal_for("signup"),
                   llm_answer({"action": {"type": "click", "target": "5"}}))
    prompt_seen = {}
    p.llm = ScriptedLLM(lambda s, pr, pu: prompt_seen.setdefault("p", pr) and {"action": {"type": "click", "target": "5"}})
    await p.next_action(ctx_for("keyboard_lowvision", elements=[div]))
    assert "[5]" not in prompt_seen["p"] and p.fallback_steps == 1


async def test_payment_field_stops_the_agent():
    card = fake_el(id="8", tag="input", type="text", name="Card number", isField=True, payment=True, href="")
    p = LLMPlanner(profile_for("new_user"), goal_for("checkout"),
                   llm_answer({"action": {"type": "type", "target": "8", "text": "4242"}}))
    a = await p.next_action(ctx_for(elements=[card]))
    assert a.type == "finish" and a.goal_reached is True


async def test_patience_ignores_time_spent_waiting_for_the_llm():
    p = LLMPlanner(profile_for("mobile_impatient"), goal_for("signup"), llm_answer({"action": {"type": "scroll"}}))
    p.llm_seconds = 100  # Gemini was slow
    c = ctx_for("mobile_impatient", elements=[fake_el(id="1")])
    c.elapsed_s = 110     # only 10 s of real user time
    a = await p.next_action(c)
    assert a.type == "scroll"


async def test_persona_issues_are_collected():
    btn = fake_el(id="2", name="", text="→")
    p = LLMPlanner(profile_for("confused_user"), goal_for("signup"), llm_answer({
        "action": {"type": "click", "target": "2"},
        "issues": [{"title": "I don't know what the arrow does", "description": "No text", "severity": "high",
                    "category": "content", "target": "2"}]}))
    await p.next_action(ctx_for("confused_user", elements=[btn]))
    assert p.notes[0]["title"].startswith("I don't know") and p.notes[0]["severity"] == "high"


# ------------------------------------------------------------------ analyst
def detector_issue(code="A11Y-INPUT-NO-LABEL", severity="critical"):
    return {"code": code, "severity": severity, "category": "accessibility", "subcategory": "x", "title": "No label",
            "found_by": ["new_user"], "found_at_step": 2, "likely_cause": "old", "impact": "old",
            "suggested_fix": "old", "fix_code": "", "screenshot_path": None, "pages": ["https://t.test/"],
            "occurrences": 1, "evidence": {"selector": "input#n"}, "detected_by": "browser"}


async def test_analyst_rewrites_text_but_never_lowers_detector_severity():
    planner = SimpleNamespace(notes=[{"title": "Arrow button is confusing", "description": "?", "category": "content",
                                      "severity": "medium", "step": 3, "url": "https://t.test/s"}],
                              stats={"avg_frustration": 6})
    code = ai_code("https://t.test/s", "Arrow button is confusing")
    llm = llm_answer({"summary": "Bad signup.", "top_priorities": ["A11Y-INPUT-NO-LABEL: add labels"], "issues": [
        {"code": "A11Y-INPUT-NO-LABEL", "severity": "low", "likely_cause": "No <label>", "suggested_fix": "Add labels"},
        {"code": code, "severity": "high", "suggested_fix": "Write 'Create account' on the button"}]})
    run = {"url": "https://t.test/", "goal": "signup"}
    outcomes = [SimpleNamespace(persona="new_user", goal_reached=False, steps=[], reason="stuck")]
    out = await MainAnalysisAgent(llm).enrich([detector_issue()], outcomes, run, {"confused_user": planner})
    det = next(i for i in out if i["code"] == "A11Y-INPUT-NO-LABEL")
    ai = next(i for i in out if i["code"] == code)
    assert det["severity"] == "critical" and det["likely_cause"] == "No <label>"
    assert ai["severity"] == "high" and ai["detected_by"] == "ai_persona" and ai["found_by"] == ["confused_user"]
    assert run["ai_summary"] == "Bad signup."


async def test_analyst_merges_duplicate_persona_report_and_survives_llm_failure():
    planner = SimpleNamespace(notes=[{"title": "Fields have no names", "description": "screen reader says edit",
                                      "category": "accessibility", "severity": "high", "step": 2,
                                      "url": "https://t.test/"}], stats={})
    code = ai_code("https://t.test/", "Fields have no names")
    merged = await MainAnalysisAgent(llm_answer({"issues": [{"code": code, "duplicate_of": "A11Y-INPUT-NO-LABEL"}]})
                                     ).enrich([detector_issue()], [], {}, {"keyboard_lowvision": planner})
    assert [i["code"] for i in merged] == ["A11Y-INPUT-NO-LABEL"]
    assert "keyboard_lowvision" in merged[0]["found_by"]
    failed = await MainAnalysisAgent(ScriptedLLM(lambda s, p, u: LLMError("quota"))
                                     ).enrich([detector_issue()], [], {}, {"keyboard_lowvision": planner})
    assert {i["code"] for i in failed} == {"A11Y-INPUT-NO-LABEL", code}


# ------------------------------------------------------------------ real browser + LangGraph
def smart_fake_llm():
    """Behaves like a sensible user: fills suggested values, ticks boxes, presses the main button."""
    def fn(system, prompt, purpose):
        if purpose == "analyst":
            codes = re.findall(r'"code": "([^"]+)"', prompt)
            return {"summary": "Scripted analysis.", "top_priorities": codes[:2],
                    "issues": [{"code": c, "suggested_fix": "Scripted fix."} for c in codes]}
        if re.search(r"welcome|thank|account (is )?(ready|created)", prompt.split("TEXT YOU SEE:")[-1], re.I):
            return {"action": {"type": "finish", "success": True, "reason": "I see the confirmation"}}
        controls = prompt.split("CONTROLS YOU CAN USE")[-1]
        m = re.search(r"\[(\w+)\] [^\n]*SUGGESTED=\"([^\"]*)\"", controls)
        if m:
            return {"action": {"type": "type", "target": m.group(1), "text": m.group(2)}, "frustration": 2}
        m = re.search(r"\[(\w+)\] input\[checkbox\](?![^\n]*\(filled\))", controls)
        done = re.findall(r"Ticking", prompt)
        if m and not done:
            return {"action": {"type": "check", "target": m.group(1)}}
        m = re.search(r"\[(\w+)\][^\n]*(sign ?up|create|register|join|submit|continue|get started)", controls, re.I)
        if m:
            return {"action": {"type": "click", "target": m.group(1)}, "frustration": 4,
                    "issues": [{"title": "Not sure the form was sent", "description": "Nothing told me what happened",
                                "severity": "medium", "category": "content"}]}
        return {"action": {"type": "finish", "success": False, "reason": "I can't find how to continue"},
                "frustration": 8}
    return ScriptedLLM(fn)


@pytest.fixture
def ai_engine(tmp_path):
    e = Engine.__new__(Engine)
    Engine.__init__(e)
    e.runner = BrowserRunner(RunnerConfig(allow_private_hosts=True, think_scale=0, runs_dir=tmp_path))
    e.ai = AIOrchestrator(llm=smart_fake_llm())
    return e


async def run_site(engine, url):
    run = engine.create_run(SimpleNamespace(url=url, goal="signup", personas=[], scenario_id=None,
                                            confirm_ownership=True, parent_run_id=None))
    run["_base"] = ""
    await engine._run_browser(run)
    return run


async def test_ai_agents_in_real_browser_bad_vs_good(ai_engine, demo_url):
    try:
        bad = await run_site(ai_engine, demo_url + "/bad/")
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"browser unavailable: {exc}")
    good = await run_site(ai_engine, demo_url + "/good/")
    for run in (bad, good):
        assert run["status"] == "completed"
        assert run["ai"]["orchestrator"] == "langgraph"
        assert run["ai"]["graph_path"][:3] == ["decide_mode:ai", "run_agents:ai", "quality_gate:ok"]
        assert sum(a["llm_steps"] for a in run["ai"]["agents"].values()) > 0
    assert bad["ai_summary"] == "Scripted analysis."
    assert any(i.get("ai_enriched") for i in bad["issues"])
    assert good["summary"]["ux_score"] > bad["summary"]["ux_score"]
    assert good["summary"]["tasks_completed"] >= bad["summary"]["tasks_completed"]


async def test_without_key_the_graph_runs_rule_based_agents(tmp_path, demo_url):
    e = Engine.__new__(Engine)
    Engine.__init__(e)
    e.runner = BrowserRunner(RunnerConfig(allow_private_hosts=True, think_scale=0, runs_dir=tmp_path))
    e.ai = AIOrchestrator(llm=None)
    try:
        run = await run_site(e, demo_url + "/good/")
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"browser unavailable: {exc}")
    assert run["ai"]["mode"] == "rules" and run["status"] == "completed"
