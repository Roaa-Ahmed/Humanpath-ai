import functools
import http.server
import pathlib
import threading

import pytest

DEMO = pathlib.Path(__file__).resolve().parents[1] / "demo_site"


@pytest.fixture(scope="session")
def demo_url():
    """Serve demo_site/ on a free port: <url>/bad/ has UX problems, <url>/good/ is the fixed version."""
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(DEMO))
    handler.log_message = lambda *a, **k: None  # type: ignore[attr-defined]
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def fake_obs(elements=None, **raw):
    """Build an Observation from a few fields, for detector unit tests."""
    from app.browser.models import Observation
    base = {"url": "https://t.test/", "title": "t", "elements": elements or [], "forms": [],
            "viewport": {"w": 390, "h": 664}, "scroll": {"x": 0, "y": 0, "maxY": 0}, "textExcerpt": "",
            "lang": "en", "h1Count": 1, "docWidth": 390, "clientWidth": 390, "viewportMeta": "width=device-width",
            "images": {"total": 0, "broken": 0, "noAlt": 0}, "genericLinks": [], "load": None}
    base.update(raw)
    return Observation(base)


def fake_el(**kw):
    e = {"id": "1", "tag": "a", "type": None, "role": "", "name": "Sign up", "text": "Sign up", "href": "/s", "target": "",
         "placeholder": "", "fname": "", "fid": "", "autocomplete": "", "required": False, "disabled": False,
         "isField": False, "hasLabel": True, "ariaInvalid": False, "minlength": "", "pattern": "", "describedBy": False,
         "tabbable": True, "rect": {"x": 0, "y": 100, "w": 120, "h": 48}, "inView": True, "formIndex": -1,
         "inline": False, "cls": "btn", "sel": "a.btn", "isSubmit": False, "payment": False}
    e.update(kw)
    return e
