"""Writes screenshots and JSON traces for one run under ``data/runs/<run_id>/``."""

from __future__ import annotations

import json
import re
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional

from .models import Finding, StepRecord

# Problems that are about the whole page layout read better in a full-page screenshot.
FULL_PAGE_CODES = {"UX-CTA-BELOW-FOLD", "MOB-HORIZONTAL-SCROLL", "A11Y-REFLOW"}
MAX_FULL_PAGE_PX = 2600


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40] or "shot"


class RunRecorder:
    def __init__(self, run_id: str, runs_dir: Path, jpeg_quality: int = 72) -> None:
        self.run_id = run_id
        self.dir = Path(runs_dir) / run_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.quality = jpeg_quality

    def public_path(self, filename: str) -> str:
        """URL path (served by main.py under /static/runs)."""
        return f"/static/runs/{self.run_id}/{filename}"

    async def shot(self, page, persona: str, step: int, name: str,
                   hp_id: Optional[str] = None, full_page: bool = False) -> Optional[str]:
        """Take a screenshot; outline the offending element when ``hp_id`` is given. Never raises."""
        filename = f"{persona}-{step:02d}-{slug(name)}.jpg"
        path = self.dir / filename
        highlighted, scroll_y = False, 0
        try:
            scroll_y = await page.evaluate("window.scrollY")
            if hp_id:
                highlighted = bool(await page.evaluate(
                    "([id, scroll]) => window.__hp && window.__hp.highlight(id, true, scroll)", [hp_id, not full_page]))
            kwargs: dict[str, Any] = {"path": str(path), "type": "jpeg", "quality": self.quality, "timeout": 8000}
            if full_page:
                height = await page.evaluate("document.documentElement.scrollHeight")
                width = await page.evaluate("document.documentElement.clientWidth")
                kwargs["full_page"] = True
                if height > MAX_FULL_PAGE_PX:  # very long pages: keep the top part only
                    kwargs["clip"] = {"x": 0, "y": 0, "width": width, "height": MAX_FULL_PAGE_PX}
            await page.screenshot(**kwargs)
            return filename
        except Exception:  # a failed screenshot must never break a test run
            return None
        finally:
            try:
                if highlighted:
                    await page.evaluate("(id) => window.__hp.highlight(id, false)", hp_id)
                await page.evaluate("(y) => window.scrollTo(0, y)", scroll_y)
            except Exception:
                pass

    def save_trace(self, persona: str, steps: list[StepRecord], findings: list[Finding],
                   extra: dict[str, Any]) -> None:
        payload = {
            "persona": persona,
            "steps": [asdict(s) for s in steps],
            "findings": [asdict(f) for f in findings],
            **extra,
        }
        (self.dir / f"trace-{persona}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    def save_json(self, name: str, payload: Any) -> None:
        (self.dir / name).write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
