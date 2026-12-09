"""Reads the page: injects the helper script and returns Observations."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

from .models import Observation

_JS = (Path(__file__).parent / "js" / "snapshot.js").read_text(encoding="utf-8")


async def install(context) -> None:
    """Make window.__hp available on every page, before the site's own scripts run."""
    await context.add_init_script(_JS)


async def ensure_helper(page) -> None:
    # Pages opened before the init script existed, or error pages, may lack it.
    if not await page.evaluate("!!window.__hp"):
        await page.evaluate(_JS)


async def call(page, expression: str, arg: Any = None, retries: int = 3) -> Any:
    """Run ``window.__hp.<expression>`` and survive a navigation happening mid-call."""
    last: Optional[Exception] = None
    for _ in range(retries):
        try:
            await ensure_helper(page)
            return await page.evaluate(f"(arg) => window.__hp.{expression}", arg)
        except Exception as exc:  # execution context destroyed during navigation
            last = exc
            try:
                await page.wait_for_load_state("domcontentloaded", timeout=5000)
            except Exception:
                pass
            await page.wait_for_timeout(150)
    raise last  # type: ignore[misc]


async def observe(page, max_elements: int = 160) -> Observation:
    raw = await call(page, "snapshot(arg)", max_elements)
    return Observation(raw)
