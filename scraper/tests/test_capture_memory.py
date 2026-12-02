"""The capture costs the Playwright driver nothing per response - a real
browser on a local page that polls a local feed fast, no real traffic.

Until 2 Dec 2026 the capture listened through `page.on("response")` and read
each body with `resp.text()`: Playwright's driver keeps the newest 10,000
Response objects alive, each with the body it was asked for, so the driver
grew by about one body per response (live: ~5 GB at Paddy's ~0.5 MB polls).
Here 1,500 responses of 200 KB grew it by ~300 MB that way; through the CDP
session it stays flat.

Needs Playwright and a Chromium. Set SCRAPER_CHROME_PATH if Playwright's own
browser isn't installed.
"""
import http.server
import os
import threading

import pytest

pytest.importorskip("playwright")

from scraper import config, status  # noqa: E402
from scraper.capture import Capture, DiskBudget  # noqa: E402

BODY = 200 * 1024
POLLS = 1500                      # 300 MB of bodies: what the old capture kept
WARM = 300                        # the driver's own start-up growth is over by then
GROWTH_MB = 80                    # flat is ~0-20 MB; the old capture grew ~250 MB here

PAGE = b"""<html><body><div id=n>0</div><script>
let n = 0;
(async () => {
  while (true) {
    try { const r = await fetch('/feed?n=' + n); await r.text(); n++; } catch (e) {}
    document.getElementById('n').textContent = n;
    await new Promise(r => setTimeout(r, 2));
  }
})();
</script></body></html>"""


class Feed(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith("/feed"):
            head = ('{"poll": "%s", "pad": "' % self.path).encode()
            body, ctype = head + b"x" * (BODY - len(head) - 2) + b'"}', "application/json"
        else:
            body, ctype = PAGE, "text/html"
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def feed():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Feed)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}/"
    srv.shutdown()


def _polled(page) -> int:
    return int(page.evaluate("document.getElementById('n').textContent"))


def _run_to(page, n):
    for _ in range(600):                              # at most ~5 min
        if _polled(page) >= n:
            return
        page.wait_for_timeout(500)
    raise AssertionError(f"the page polled {_polled(page)} times, not {n}")


def test_driver_memory_stays_flat_while_a_page_polls(tmp_path, feed):
    from playwright.sync_api import sync_playwright
    from scraper import browser
    s = config.Settings(data_dir=tmp_path, profile_dir=tmp_path / "profile", channel=None,
                        alert_webhook=None, healthcheck_url=None, capture_mb=20, targets=[])
    with sync_playwright() as p:
        ctx = browser.launch(p, s, headless=True)
        page = ctx.new_page()
        cap = Capture(page, tmp_path / "cap", DiskBudget(20))
        page.goto(feed)
        mem = status.memory(os.getpid())
        assert mem is not None and mem["driver_mb"] > 0 and mem["chrome_procs"] >= 1
        _run_to(page, WARM)
        before = status.memory(os.getpid())["driver_mb"]
        _run_to(page, POLLS)
        page.wait_for_timeout(1000)
        after = status.memory(os.getpid())["driver_mb"]
        # what the parsers read is all there: the newest polls, whole
        newest = cap.recent[-1]
        assert newest[1] == "http" and '"poll": "/feed?n=' in newest[3]
        assert len(newest[3]) == BODY
        assert len(cap.recent) >= 50                  # the ring is full (12 MB of 200 KB polls)
        ctx.close()
    assert after - before < GROWTH_MB, f"driver grew {after - before} MB over {POLLS - WARM} polls"
