"""Main Analysis Agent (Member 3), plugged into Kareem's runner as an *enricher*.

Runs after every persona finished and Kareem merged the detector findings into issues. It:
  1. turns what the AI personas *felt* (confusion, unclear wording, frustration) into extra issues,
     coded "AI-xxxxxx" (stable code from page + title, so before/after comparison works),
  2. asks Gemini (stronger model) to rewrite cause / impact / fix / fix_code for every issue, grounded in the
     evidence, to merge persona reports that duplicate a detector issue, and to write a summary + priorities,
  3. protects the numbers: issue codes never change, and the severity of a detector issue can be raised
     but never lowered (critical blockers stay critical).
If Gemini fails, the issues are returned untouched (plus the persona issues) - nothing is lost.
"""
from __future__ import annotations

import difflib
import hashlib
import json
import logging
import re
from typing import Any
from urllib.parse import urlparse

from .config import settings
from .llm import BaseLLM, LLMError
from .prompts import ANALYST_SYSTEM

log = logging.getLogger("humanpath.ai.analyst")

SEVERITIES = ["critical", "high", "medium", "low"]
CATEGORIES = {"usability", "accessibility", "content", "functional", "performance", "mobile"}
TEXT_FIELDS = ("title", "likely_cause", "impact", "suggested_fix", "fix_code")


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def ai_code(url: str, title: str) -> str:
    key = f"{urlparse(url).path or '/'}|{_norm(title)}"
    return "AI-" + hashlib.sha1(key.encode()).hexdigest()[:6].upper()


def _worse(a: str, b: str) -> str:
    a = a if a in SEVERITIES else "medium"
    b = b if b in SEVERITIES else "medium"
    return a if SEVERITIES.index(a) <= SEVERITIES.index(b) else b


def persona_issues(planners: dict[str, Any], outcomes: list) -> list[dict]:
    """Group the notes of every persona into issue dicts shaped like Kareem's build_issue()."""
    shots = {(o.persona, s.index): s.screenshot for o in outcomes for s in getattr(o, "steps", []) if s.screenshot}
    groups: list[dict] = []
    for persona, planner in planners.items():
        for n in planner.notes:
            match = next((g for g in groups if urlparse(g["url"]).path == urlparse(n["url"]).path and
                          difflib.SequenceMatcher(None, _norm(g["title"]), _norm(n["title"])).ratio() > 0.7), None)
            if match is None:
                match = {"title": n["title"], "url": n["url"], "notes": [], "personas": set(), "severity": "low",
                         "category": n["category"] if n["category"] in CATEGORIES else "usability",
                         "step": n["step"], "shot": None, "element": n.get("element", ""),
                         "selector": n.get("selector", "")}
                groups.append(match)
            match["notes"].append({"persona": persona, "said": n["description"], "step": n["step"]})
            match["personas"].add(persona)
            match["severity"] = _worse(match["severity"], n["severity"])
            match["shot"] = match["shot"] or shots.get((persona, n["step"]))
    issues = []
    for g in groups:
        quotes = [f'{q["persona"]} (step {q["step"]}): "{q["said"]}"' for q in g["notes"]][:4]
        sev = g["severity"]
        if len(g["personas"]) >= 3 and sev in ("medium", "low"):
            sev = "high"  # several kinds of users hit it independently
        issues.append({
            "code": ai_code(g["url"], g["title"]),
            "severity": sev,
            "category": g["category"],
            "subcategory": "persona_feedback",
            "title": g["title"],
            "found_by": sorted(g["personas"]),
            "found_at_step": g["step"],
            "likely_cause": "",
            "impact": "Reported by: " + ", ".join(sorted(g["personas"])),
            "suggested_fix": "",
            "fix_code": "",
            "screenshot_path": g["shot"],
            "pages": [g["url"]],
            "occurrences": len(g["notes"]),
            "evidence": {"persona_quotes": quotes, "element": g["element"], "selector": g["selector"],
                         "url": g["url"]},
            "detected_by": "ai_persona",
        })
    return issues


def _compact(issue: dict) -> dict:
    ev = {k: v for k, v in (issue.get("evidence") or {}).items() if k not in ("samples",)}
    return {"code": issue["code"], "severity": issue["severity"], "category": issue.get("category"),
            "title": issue.get("title"), "found_by": issue.get("found_by"), "detected_by": issue.get("detected_by"),
            "current_cause": (issue.get("likely_cause") or "")[:200],
            "current_fix": (issue.get("suggested_fix") or "")[:200],
            "evidence": json.loads(json.dumps(ev, default=str))}


class MainAnalysisAgent:
    def __init__(self, llm: BaseLLM | None) -> None:
        self.llm = llm
        self.last: dict[str, Any] = {}

    async def enrich(self, issues: list[dict], outcomes: list, run: dict, planners: dict[str, Any]) -> list[dict]:
        issues = list(issues) + persona_issues(planners, outcomes)
        self.last = {"used_llm": False}
        if self.llm is None or not settings.analyst_enabled or not issues:
            return issues

        outcome_lines = [f"- {o.persona}: {'REACHED THE GOAL' if o.goal_reached else 'DID NOT FINISH'} in "
                         f"{len(o.steps)} steps. {o.reason or ''}".strip() for o in outcomes]
        feelings = {p: pl.stats for p, pl in planners.items()}
        by_code = {i["code"]: i for i in issues}
        summary, priorities, answered = "", [], {}
        batch = 18
        for start in range(0, len(issues), batch):
            chunk = [_compact(i) for i in issues[start:start + batch]]
            prompt = (f"WEBSITE: {run.get('url')}\nGOAL: {run.get('goal_label') or run.get('goal')}\n"
                      f"HOW EACH PERSONA DID:\n" + "\n".join(outcome_lines) +
                      f"\nPERSONA FRUSTRATION STATS: {json.dumps(feelings)}\n\nISSUES:\n" +
                      json.dumps(chunk, ensure_ascii=False, indent=1))
            try:
                res = await self.llm.json(ANALYST_SYSTEM, prompt, model=settings.analyst_model, purpose="analyst")
            except LLMError as e:
                log.warning("analyst unavailable: %s", e)
                self.last["error"] = str(e)[:200]
                break
            if not isinstance(res, dict):
                continue
            summary = summary or str(res.get("summary") or "")
            priorities += [str(p) for p in (res.get("top_priorities") or [])][:5]
            for it in res.get("issues") or []:
                if isinstance(it, dict) and it.get("code") in by_code:
                    answered[it["code"]] = it

        if answered:
            self.last["used_llm"] = True
        dropped: set[str] = set()
        for code, it in answered.items():
            issue = by_code[code]
            dup = str(it.get("duplicate_of") or "")
            if code.startswith("AI-") and dup in by_code and not dup.startswith("AI-"):
                target = by_code[dup]   # persona report of a problem the detectors already found
                target["found_by"] = sorted(set(target.get("found_by") or []) | set(issue["found_by"]))
                quotes = issue["evidence"].get("persona_quotes", [])
                target.setdefault("evidence", {}).setdefault("persona_quotes", []).extend(quotes)
                dropped.add(code)
                continue
            for f in TEXT_FIELDS:
                val = it.get(f)
                if isinstance(val, str) and val.strip():
                    issue[f] = val.strip()
            sev = str(it.get("severity", "")).lower()
            if sev in SEVERITIES:
                # detector issues: only raise. persona issues: the analyst decides.
                issue["severity"] = sev if code.startswith("AI-") else _worse(issue["severity"], sev)
            issue["ai_enriched"] = True
        issues = [i for i in issues if i["code"] not in dropped]
        if summary:
            run["ai_summary"] = summary
        if priorities:
            run["ai_priorities"] = priorities
        self.last.update(enriched=len(answered), merged_persona_reports=len(dropped))
        return issues
