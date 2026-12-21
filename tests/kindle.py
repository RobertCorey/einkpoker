"""Kindle-browser test harness: a headless Chromium that renders like the Kindle (or slightly worse).

Device truth (docs/research/test-kindle.md): the test Kindle (Paperwhite 5) is 618x716 CSS px, rob's reading
Kindle is 636x740, both dpr 2, Chromium 80 underneath, no touch events, taps arrive as mouse/pointer events.
The Kindle's serif is wider than Chromium's default, so pages wrap sooner there. STANDIN_CSS swaps in URW Bookman
with a little letter-spacing so that text here is always a bit *wider* than on the device
(22px alphabet: 323 px here vs 322 on the Kindle; bold 345 vs 331; monospace 389 vs 378).
A page that fits here fits on the Kindle.
"""
from __future__ import annotations

import glob
import os
import shutil
import socket
import threading
import time
from dataclasses import dataclass

import pytest

SIZES = {"pw5": (618, 716), "reader": (636, 740)}
SLACK = 20  # px of headroom kept below the viewport bottom
KINDLE_UA = ("Mozilla/5.0 (X11; U; Linux armv7l like Android; en-us) AppleWebKit/531.2+ "
             "(KHTML, like Gecko) Version/5.0 Safari/533.2+ Kindle/3.0+")
STANDIN_CSS = ('*{font-family:"URW Bookman",serif !important;letter-spacing:.02em !important}'
               'pre,code,kbd,samp,tt,.mono,.mono *{font-family:monospace !important;letter-spacing:.08em !important}')
OUT = os.environ.get("KINDLE_TEST_OUT", os.path.join(os.path.dirname(__file__), "..", "test-output"))


def chromium_path() -> str | None:
    for cand in [os.environ.get("CHROMIUM_PATH"), "/usr/bin/chromium", "/usr/bin/chromium-browser",
                 *sorted(glob.glob("/opt/pw-browsers/chromium*/chrome-linux*/chrome")), "/opt/pw-browsers/chromium"]:
        if cand and os.path.isfile(cand) and os.access(cand, os.X_OK):
            return cand
    return None  # fall back to Playwright's own download, if any


def _require(msg: str):
    if os.environ.get("REQUIRE_BROWSER") == "1":
        pytest.fail(msg)
    pytest.skip(msg)


def font_installed() -> bool:
    if not shutil.which("fc-list"):
        return False
    return "URW Bookman" in os.popen("fc-list : family").read()


@dataclass
class Fit:
    url: str
    width: int
    height: int
    content_height: int
    scroll_width: int

    @property
    def ok(self) -> bool:
        return self.content_height <= self.height - SLACK and self.scroll_width <= self.width


_pw = None  # one Playwright for the process: its sync API can't be started twice in one thread
_pw_users = 0


def _playwright():
    global _pw, _pw_users
    from playwright.sync_api import sync_playwright
    if _pw is None:
        _pw = sync_playwright().start()
    _pw_users += 1
    return _pw


def _release_playwright():
    global _pw, _pw_users
    _pw_users -= 1
    if _pw_users == 0 and _pw is not None:
        _pw.stop()
        _pw = None


class Kindle:
    """One browser for a whole test session; pages are cheap. Several Kindles may be open at once."""

    def __init__(self, size: str = "pw5"):
        if not font_installed():
            _require("URW Bookman font missing: apt-get install fonts-urw-base35")
        self._pw = _playwright()
        try:
            self.browser = self._pw.chromium.launch(executable_path=chromium_path())
        except Exception as e:  # noqa: BLE001
            _release_playwright()
            _require(f"no Chromium for Playwright ({e.__class__.__name__}); set CHROMIUM_PATH")
        self.size = size
        self.errors: list[str] = []
        self.new_context(size)

    def new_context(self, size: str = "pw5"):
        w, h = SIZES[size]
        self.size = size
        self.ctx = self.browser.new_context(viewport={"width": w, "height": h}, user_agent=KINDLE_UA, has_touch=False)
        self.ctx.add_init_script(
            "document.addEventListener('DOMContentLoaded',function(){var s=document.createElement('style');"
            f"s.textContent={STANDIN_CSS!r};document.head.appendChild(s);}});")
        self.page = self.ctx.new_page()
        self.page.on("pageerror", lambda e: self.errors.append(str(e)))
        return self.page

    def goto(self, url: str):
        self.page.goto(url, wait_until="load")

    def fit(self) -> Fit:
        w, h = SIZES[self.size]
        ch, sw = self.page.evaluate(
            "() => { let m = 0; for (const e of document.body.querySelectorAll('*')) {"
            " const r = e.getBoundingClientRect(); if (r.height && r.bottom > m) m = r.bottom; }"
            " return [Math.ceil(m + window.scrollY), document.documentElement.scrollWidth]; }")
        return Fit(self.page.url, w, h, ch, sw)

    def shot(self, name: str):
        os.makedirs(OUT, exist_ok=True)
        self.page.screenshot(path=os.path.join(OUT, f"{name}.png"))

    def close(self):
        self.ctx.close()
        self.browser.close()
        _release_playwright()


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class LiveServer:
    """Runs the real ASGI app with uvicorn in a thread. Set EINKPOKER_DATA to a temp dir first."""

    def __init__(self, app_path: str = "einkpoker.web.app:app"):
        import uvicorn
        self.port = free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.server = uvicorn.Server(uvicorn.Config(app_path, host="127.0.0.1", port=self.port, log_level="warning"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        for _ in range(200):
            if self.server.started:
                return
            time.sleep(0.05)
        raise RuntimeError("server did not start")

    def stop(self):
        self.server.should_exit = True
        self.thread.join(5)
