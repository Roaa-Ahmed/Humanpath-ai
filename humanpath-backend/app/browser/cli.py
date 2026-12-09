"""Run a test from the terminal, no server needed:

    python -m app.browser.cli --url http://127.0.0.1:8765/bad/ --goal signup --allow-private
    python -m app.browser.cli --url https://example.com --goal signup --personas new_user mobile_impatient

Prints the live events, then the issues. Screenshots + traces land in data/runs/<run_id>/.
Use --compare-with <run_id> to diff against an earlier run of the same engine process
(or run both URLs in one go with --also, see below).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from types import SimpleNamespace


async def run_once(engine, url: str, goal: str, personas: list[str], quiet: bool = False) -> dict:
    run = engine.create_run(SimpleNamespace(url=url, goal=goal, personas=personas, scenario_id=None,
                                            confirm_ownership=True, parent_run_id=None))
    run["_base"] = ""
    queue: asyncio.Queue = asyncio.Queue()
    engine.subscribers.setdefault(run["id"], []).append(queue)
    task = engine.start(run)
    while True:
        event = await queue.get()
        d = event["data"]
        if not quiet:
            if event["type"] == "step":
                flag = "ok " if d.get("ok", True) else "ERR"
                print(f"  [{d['persona']:<18}] step {d['step']:>2} {flag} {d['label']:<44} {d['action']}")
            elif event["type"] == "issue_found":
                i = d["issue"]
                print(f"  >> issue {i['severity']:<8} {i['code']}: {i['title']}")
        if event["type"] == "run_completed":
            break
    await task
    return run


def print_report(run: dict) -> None:
    s = run["summary"]
    print(f"\nRun {run['id']} ({run['engine']}) on {run['url']}")
    print(f"UX score {s['ux_score']} | tasks {s['tasks_completed']}/{s['tasks_total']} | issues {s['issues_total']} "
          f"{s['issues_by_severity']} | avg steps {s['avg_steps']}")
    print("score by persona:", s["score_by_persona"])
    for a in run["agents"]:
        print(f"  {a['persona']:<18} goal_reached={a.get('goal_reached')} {a.get('note', '')}")
    for i in run["issues"]:
        print(f"\n[{i['severity'].upper()}] {i['code']}  ({i['category']}/{i['subcategory']})  found by {', '.join(i['found_by'])}")
        print(f"  {i['title']}\n  cause : {i['likely_cause']}\n  impact: {i['impact']}\n  fix   : {i['suggested_fix']}")
        if i.get("has_screenshot"):
            print(f"  shot  : {i['screenshot_url']}")


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", required=True)
    ap.add_argument("--also", help="second URL to test and compare against (e.g. the fixed version)")
    ap.add_argument("--goal", default="signup", choices=["signup", "checkout", "onboarding", "search"])
    ap.add_argument("--personas", nargs="*", default=[])
    ap.add_argument("--allow-private", action="store_true", help="allow localhost / private IPs (your own dev site)")
    ap.add_argument("--headed", action="store_true", help="show the browser windows")
    ap.add_argument("--fast", action="store_true", help="no human-like pauses between actions")
    ap.add_argument("--json", help="write the finished run(s) to this file")
    args = ap.parse_args()

    if args.allow_private:
        os.environ["HUMANPATH_ALLOW_PRIVATE"] = "1"
    if args.headed:
        os.environ["HUMANPATH_HEADLESS"] = "0"
    if args.fast:
        os.environ["HUMANPATH_THINK_SCALE"] = "0"
    os.environ["HUMANPATH_ENGINE"] = "browser"

    from ..engine import Engine
    engine = Engine()
    try:
        await engine.check_target(args.url)
    except ValueError as exc:
        print(f"Refused: {exc}", file=sys.stderr)
        return 2

    print(f"Testing {args.url} (goal: {args.goal})")
    first = await run_once(engine, args.url, args.goal, args.personas)
    print_report(first)
    runs = [first]
    if args.also:
        print(f"\nTesting {args.also}")
        second = await run_once(engine, args.also, args.goal, args.personas)
        print_report(second)
        cmp = engine.compare(first, second)
        print("\n=== BEFORE -> AFTER ===")
        print("delta:", cmp["delta"])
        print("fixed    :", cmp["issues"]["fixed"])
        print("remaining:", cmp["issues"]["remaining"])
        print("new      :", cmp["issues"]["new"])
        runs.append(second)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as fh:
            json.dump([engine.public_run(r) for r in runs], fh, ensure_ascii=False, indent=2)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
