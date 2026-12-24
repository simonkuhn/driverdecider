"""Serve the site for the browser tests, built the way the Pages deploy builds it, without touching the checkout.

Copies site/ to a temporary folder, makes index.html (and sw.js) there from web/page.html with
tools/build_page.py, and serves that folder on the port given (default 4173):

    python3 tests/serve.py 4173
"""
import functools, http.server, os, runpy, shutil, sys, tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
port = int(sys.argv[1]) if len(sys.argv) > 1 else 4173

tmp = tempfile.mkdtemp(prefix="dd-site-")
shutil.copytree(os.path.join(ROOT, "site"), os.path.join(tmp, "site"))
shutil.copytree(os.path.join(ROOT, "web"), os.path.join(tmp, "web"))
shutil.copytree(os.path.join(ROOT, "tools"), os.path.join(tmp, "tools"), ignore=shutil.ignore_patterns("__pycache__"))
os.chdir(tmp)
runpy.run_path("tools/build_page.py")


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


handler = functools.partial(Quiet, directory=os.path.join(tmp, "site"))
print(f"Serving the built site on http://127.0.0.1:{port}", flush=True)
try:
    http.server.ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()
finally:
    shutil.rmtree(tmp, ignore_errors=True)
