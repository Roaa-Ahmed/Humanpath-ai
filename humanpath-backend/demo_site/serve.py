"""Tiny static server for the two demo sites:  python demo_site/serve.py  ->  http://127.0.0.1:8765/bad/ and /good/

/bad  has deliberate UX problems, /good  is the same site with them fixed. Use them to try the
before/after comparison without touching a real website.
"""
import functools
import http.server
import pathlib
import sys

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
root = pathlib.Path(__file__).parent
handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(root))
http.server.ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()
