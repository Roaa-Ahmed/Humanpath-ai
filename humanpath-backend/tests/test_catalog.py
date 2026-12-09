from app.browser.catalog import BLOCKER_CODES, CATALOG, SEVERITY_ORDER, build_issue
from app.browser.models import Finding


def test_every_template_renders_with_empty_evidence():
    """A detector that forgets an evidence key must never crash a run or leave raw {placeholders}."""
    for code in CATALOG:
        issue = build_issue(code, [Finding(code, "new_user", 2, "https://t.test/")], {"new_user": "New User"}, set())
        assert issue["severity"] in SEVERITY_ORDER
        assert issue["category"] in ("functional", "usability", "accessibility", "performance")
        assert "{" not in issue["title"], code


def test_findings_with_same_code_merge_and_keep_worst_numbers():
    fs = [Finding("A11Y-LOW-CONTRAST", "new_user", 3, "u", {"total": 2, "worst": 3.1, "samples": ["a"]}),
          Finding("A11Y-LOW-CONTRAST", "keyboard_lowvision", 1, "u", {"total": 12, "worst": 2.2, "samples": ["b"]})]
    issue = build_issue("A11Y-LOW-CONTRAST", fs, {}, set())
    assert issue["found_by"] == ["keyboard_lowvision", "new_user"]
    assert issue["found_at_step"] == 1
    assert issue["evidence"]["total"] == 12 and issue["evidence"]["worst"] == 2.2
    assert issue["severity"] == "high"          # >= 10 elements


def test_blocker_becomes_critical_only_when_that_persona_failed():
    f = [Finding("FUNC-DEAD-CLICK", "new_user", 3, "u", {"name": "Buy"})]
    assert build_issue("FUNC-DEAD-CLICK", f, {}, set())["severity"] == "high"
    assert build_issue("FUNC-DEAD-CLICK", f, {}, {"new_user"})["severity"] == "critical"
    assert "FUNC-DEAD-CLICK" in BLOCKER_CODES


def test_no_invented_statistics():
    """Impact text must come from evidence, never from made-up percentages."""
    for code, t in CATALOG.items():
        assert "%" not in t.impact, code
