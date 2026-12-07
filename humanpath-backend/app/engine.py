"""Simulation engine for the HumanPath AI demo backend.

No database and no real browser: one in-memory dict of runs, a JSON seed file,
and an asyncio task per run that walks four personas through a scripted session
and publishes events that the SSE endpoint streams to the front-end.
"""

import asyncio
import copy
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

SEED_PATH = Path(__file__).resolve().parent.parent / "data" / "seed.json"

TICK_SECONDS = 0.85          # one simulation beat
TOTAL_TICKS = 24             # 24 * 0.85 ~= 20s of streaming per run

SEVERITY_WEIGHT = {"critical": 14, "high": 8, "medium": 4, "low": 1}
SEVERITY_ORDER = ["critical", "high", "medium", "low"]


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def load_seed() -> dict:
    with SEED_PATH.open(encoding="utf-8") as fh:
        return json.load(fh)


def resolve_goal(seed: dict, goal: str) -> dict:
    """Map whatever the front-end sends ('Checkout', 'sign-up', ...) to a goal."""
    wanted = (goal or "").strip().lower()
    goals = seed["goals"]
    if wanted in goals:
        return goals[wanted]
    for g in goals.values():
        if wanted == g["label"].lower() or wanted in [a.lower() for a in g.get("aliases", [])]:
            return g
    return goals["checkout"]


class Engine:
    def __init__(self) -> None:
        self.seed = load_seed()
        self.runs: dict[str, dict] = {}
        self.order: list[str] = []
        self.subscribers: dict[str, list[asyncio.Queue]] = {}
        self._counter = 0

    # ------------------------------------------------------------------ setup

    def persona(self, persona_id: str) -> dict:
        for p in self.seed["personas"]:
            if p["id"] == persona_id:
                return p
        return self.seed["personas"][0]

    def create_run(self, payload: Any) -> dict:
        goal = resolve_goal(self.seed, getattr(payload, "goal", "") or "")
        requested = [p for p in (getattr(payload, "personas", None) or []) if p]
        known = {p["id"] for p in self.seed["personas"]}
        personas = [p for p in requested if p in known] or list(known)
        # keep a stable order so the UI cards do not jump around
        personas = [p["id"] for p in self.seed["personas"] if p["id"] in personas]

        self._counter += 1
        run_id = "run_" + uuid.uuid4().hex[:8]
        parent_id = getattr(payload, "parent_run_id", None)
        parent = self.runs.get(parent_id) if parent_id else None

        issues = self._select_issues(goal, personas, parent)
        run = {
            "id": run_id,
            "run_number": self._counter,
            "status": "running",
            "url": (getattr(payload, "url", "") or "https://example.com").strip(),
            "goal": goal["id"],
            "goal_label": goal["label"],
            "scenario_id": getattr(payload, "scenario_id", None) or f"scn_{goal['id']}",
            "personas": personas,
            "confirm_ownership": bool(getattr(payload, "confirm_ownership", False)),
            "created_at": now_iso(),
            "completed_at": None,
            "parent_run_id": parent["id"] if parent else None,
            "summary": None,
            "issues": issues,
            "agents": [
                {
                    "id": f"agent_{p}",
                    "persona": p,
                    "status": "queued",
                    "current_step": 0,
                    "current_action": "Waiting to start",
                    "progress": 0,
                }
                for p in personas
            ],
            "events": [],
        }
        self.runs[run_id] = run
        self.order.append(run_id)
        return run

    def _select_issues(self, goal: dict, personas: list[str], parent: Optional[dict]) -> list[dict]:
        picked: list[dict] = []
        if parent is None:
            picked = [copy.deepcopy(i) for i in goal["issues"] if set(i["found_by"]) & set(personas)]
            if len(picked) < 2:
                picked = [copy.deepcopy(i) for i in goal["issues"][:3]]
        else:
            # a retest: the critical and high issues from the previous run were fixed,
            # the smaller ones are still there, and one new regression shows up.
            fixed = {i["code"] for i in parent["issues"] if i["severity"] in ("critical", "high")}
            picked = [copy.deepcopy(i) for i in parent["issues"] if i["code"] not in fixed]
            regression = goal.get("regression")
            if regression:
                picked.append(copy.deepcopy(regression))
        for issue in picked:
            issue["screenshot_url"] = f"/static/shots/{issue['code']}.svg"
        return picked

    # ------------------------------------------------------------- publishing

    def publish(self, run: dict, event_type: str, data: dict) -> None:
        event = {
            "id": len(run["events"]) + 1,
            "type": event_type,
            "ts": now_iso(),
            "data": data,
        }
        run["events"].append(event)
        for queue in list(self.subscribers.get(run["id"], [])):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:  # pragma: no cover - subscriber too slow
                pass

    # -------------------------------------------------------------- simulation

    def start(self, run: dict) -> asyncio.Task:
        return asyncio.create_task(self._simulate(run))

    async def _simulate(self, run: dict) -> None:
        agents = run["agents"]
        total_steps = max(len(self.persona(a["persona"])["steps"]) for a in agents)

        self.publish(run, "run_status", {
            "run_id": run["id"],
            "run_number": run["run_number"],
            "status": "running",
            "url": run["url"],
            "goal": run["goal"],
            "personas": run["personas"],
            "started_at": run["created_at"],
        })

        # each issue is "found" at a tick inside the run, spread out so the feed moves
        issue_slots = self._issue_schedule(run)

        for tick in range(TOTAL_TICKS):
            for index, agent in enumerate(agents):
                offset = index  # agents start one beat apart
                local = max(0, tick - offset)
                span = max(1, TOTAL_TICKS - offset - 2)
                step_index = min(total_steps - 1, int(local * total_steps / span))
                steps = self.persona(agent["persona"])["steps"]
                step = steps[step_index]

                if agent["status"] == "queued":
                    agent["status"] = "running"

                if agent["current_step"] != step_index + 1:
                    agent["current_step"] = step_index + 1
                    agent["current_action"] = step["action"]
                    self.publish(run, "step", {
                        "run_id": run["id"],
                        "agent_id": agent["id"],
                        "persona": agent["persona"],
                        "step": step_index + 1,
                        "total_steps": total_steps,
                        "label": step["label"],
                        "action": step["action"],
                    })

                agent["progress"] = min(99, int((local + 1) * 100 / span))
                self.publish(run, "agent_update", dict(agent))

            for slot_tick, issue in issue_slots:
                if slot_tick == tick:
                    self.publish(run, "issue_found", {
                        "run_id": run["id"],
                        "issue": self.public_issue(issue, base=run.get("_base", "")),
                    })

            await asyncio.sleep(TICK_SECONDS)

        # ---------------- finish
        failed = {p for issue in run["issues"] if issue["severity"] == "critical" for p in issue["found_by"]}
        tasks_total = len(agents)
        tasks_completed = max(1, tasks_total - len([p for p in run["personas"] if p in failed]))

        for agent in agents:
            agent["status"] = "completed"
            agent["progress"] = 100
            agent["current_step"] = total_steps
            agent["current_action"] = "Session finished"
            self.publish(run, "agent_update", dict(agent))

        run["status"] = "completed"
        run["completed_at"] = now_iso()
        run["summary"] = self.build_summary(run, tasks_completed, tasks_total, total_steps)

        self.publish(run, "run_status", {
            "run_id": run["id"],
            "status": "completed",
            "completed_at": run["completed_at"],
        })
        self.publish(run, "run_completed", {
            "run_id": run["id"],
            "summary": run["summary"],
        })

    def _issue_schedule(self, run: dict) -> list[tuple[int, dict]]:
        issues = run["issues"]
        if not issues:
            return []
        slots = []
        start, end = 5, TOTAL_TICKS - 4
        span = max(1, end - start)
        for n, issue in enumerate(issues):
            tick = start + int(n * span / max(1, len(issues)))
            slots.append((min(end, tick), issue))
        return slots

    # ----------------------------------------------------------------- summary

    def build_summary(self, run: dict, tasks_completed: int, tasks_total: int, total_steps: int) -> dict:
        issues = run["issues"]
        score = max(25, min(97, 100 - sum(SEVERITY_WEIGHT[i["severity"]] for i in issues)))

        previous = self._previous_completed(run)
        delta = score - previous["summary"]["ux_score"] if previous and previous.get("summary") else 0

        by_severity = {s: 0 for s in SEVERITY_ORDER}
        for issue in issues:
            by_severity[issue["severity"]] += 1

        score_by_persona = {}
        for persona in run["personas"]:
            own = [i for i in issues if persona in i["found_by"]]
            score_by_persona[persona] = max(30, min(98, 100 - sum(SEVERITY_WEIGHT[i["severity"]] for i in own)))

        expected = resolve_goal(self.seed, run["goal"])["expected_steps"]
        avg_steps = round(expected + 0.4 * len(issues), 1)

        return {
            "ux_score": score,
            "ux_score_delta": delta,
            "tasks_completed": tasks_completed,
            "tasks_total": tasks_total,
            "issues_total": len(issues),
            "issues_critical": by_severity["critical"],
            "avg_steps": avg_steps,
            "expected_steps": expected,
            "score_by_persona": score_by_persona,
            "issues_by_severity": by_severity,
        }

    def _previous_completed(self, run: dict) -> Optional[dict]:
        earlier = [
            self.runs[rid]
            for rid in self.order
            if self.runs[rid]["run_number"] < run["run_number"]
            and self.runs[rid]["status"] == "completed"
            and self.runs[rid].get("summary")
        ]
        return earlier[-1] if earlier else None

    # ------------------------------------------------------------------ views

    @staticmethod
    def public_issue(issue: dict, base: str) -> dict:
        out = copy.deepcopy(issue)
        if base and out.get("screenshot_url", "").startswith("/"):
            out["screenshot_url"] = base.rstrip("/") + out["screenshot_url"]
        return out

    def public_run(self, run: dict, base: str = "") -> dict:
        out = {k: v for k, v in run.items() if k != "events" and not k.startswith("_")}
        out["run_id"] = run["id"]
        out["issues"] = [self.public_issue(i, base) for i in run["issues"]]
        out["agents"] = copy.deepcopy(run["agents"])
        return out

    def public_report(self, run: dict, base: str = "") -> dict:
        report = self.public_run(run, base)
        report["timeline"] = [e for e in run["events"] if e["type"] in ("step", "issue_found")]
        report["next_steps"] = [
            f"Fix {i['code']} ({i['severity']}): {i['suggested_fix']}"
            for i in sorted(run["issues"], key=lambda x: SEVERITY_ORDER.index(x["severity"]))[:3]
        ]
        return report

    def compare(self, base_run: dict, target_run: dict, base_url: str = "") -> dict:
        base_codes = {i["code"] for i in base_run["issues"]}
        target_codes = {i["code"] for i in target_run["issues"]}
        b = base_run.get("summary") or {}
        t = target_run.get("summary") or {}
        persona_delta = {}
        for persona in target_run["personas"]:
            persona_delta[persona] = (t.get("score_by_persona", {}).get(persona, 0)
                                      - b.get("score_by_persona", {}).get(persona, 0))
        return {
            "base": self.public_run(base_run, base_url),
            "target": self.public_run(target_run, base_url),
            "delta": {
                "ux_score": t.get("ux_score", 0) - b.get("ux_score", 0),
                "issues_total": t.get("issues_total", 0) - b.get("issues_total", 0),
                "tasks_completed": t.get("tasks_completed", 0) - b.get("tasks_completed", 0),
                "avg_steps": round(t.get("avg_steps", 0) - b.get("avg_steps", 0), 1),
            },
            "issues": {
                "fixed": sorted(base_codes - target_codes),
                "remaining": sorted(base_codes & target_codes),
                "new": sorted(target_codes - base_codes),
            },
            "persona_delta": persona_delta,
        }
