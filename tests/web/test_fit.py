"""Every screen fits the Kindle at both sizes, by day and by night, at normal and at the largest text size.

Uses the shared live server and the Kindle stand-in browser from tests/kindle.py. The bottom button bar is pinned to
the bottom of the screen, so a fitting page always measures about screen-28 px; we also measure each page's
natural height (bar unpinned) and keep it under the limit, so text added later can't hide behind the pinning.
"""
import pytest

from einkpoker.store import Store
from einkpoker.web.accounts import longest_name
from einkpoker.web.security import COOKIE, hash_token, new_token
from kindle import SIZES, SLACK

pytestmark = pytest.mark.browser
PAGES = ["/", "/profile", "/settings", "/about", "/rules", "/rules/hands", "/play", "/no-such-page"]
EDGE = 40
NATURAL = ("() => { const b = document.body; const old = b.style.minHeight; b.style.minHeight = '0'; let m = 0;"
           " for (const e of b.querySelectorAll('*')) { const r = e.getBoundingClientRect();"
           " if (r.height && r.bottom > m) m = r.bottom; } b.style.minHeight = old; return Math.ceil(m); }")


@pytest.fixture(scope="module")
def long_named(server, data_dir):
    """A device token for an account with the widest possible name and a 7-digit bankroll."""
    s = Store(f"{data_dir}/einkpoker.sqlite3")
    aid = s.create_account(longest_name())
    s.add_chips(aid, 9_997_500, "bonus")
    tok = new_token()
    s.add_token(aid, hash_token(tok))
    s.close()
    return tok


@pytest.fixture
def k(kindle):
    """The session's Kindle browser in a fresh context; put back to a clean pw5 context afterwards."""
    def fresh(size):
        kindle.ctx.close()
        kindle.errors.clear()
        return kindle.new_context(size)
    kindle.fresh = fresh
    yield kindle
    fresh("pw5")


def check(k, label):
    f = k.fit()
    w, h = SIZES[k.size]
    assert f.ok, f"{label}: {f.content_height}px tall, {f.scroll_width}px wide"
    nat = k.page.evaluate(NATURAL)
    assert nat <= h - SLACK, f"{label}: natural height {nat}"
    assert not k.errors, f"{label}: {k.errors}"
    assert k.page.locator("select, details, textarea, input[type=text], input:not([type])").count() == 0, label
    pri = k.page.locator(".pri")
    assert pri.count() == 1, f"{label}: {pri.count()} .pri"
    box = pri.bounding_box()
    assert box["x"] + box["width"] >= w - EDGE, f"{label}: .pri not at the right edge"
    assert box["y"] + box["height"] >= h * 0.75, f"{label}: .pri not at the bottom"
    return nat


@pytest.mark.parametrize("size", ["pw5", "reader"])
@pytest.mark.parametrize("night,zoom", [("0", "0"), ("1", "0"), ("0", "3"), ("1", "3")])
def test_every_page_fits(server, long_named, k, size, night, zoom):
    k.fresh(size)
    k.ctx.add_cookies([{"name": COOKIE, "value": long_named, "url": server.url},
                       {"name": "ep_night", "value": night, "url": server.url},
                       {"name": "ep_size", "value": zoom, "url": server.url}])
    for p in PAGES:
        k.goto(server.url + p)
        label = f"{size} night={night} size={zoom} {p}"
        nat = check(k, label)
        print(f"{label}: natural height {nat}")
        bg = k.page.evaluate("() => getComputedStyle(document.body).backgroundColor")
        assert bg == ("rgb(0, 0, 0)" if night == "1" else "rgb(255, 255, 255)"), label
        k.shot(f"fit-{size}-n{night}-z{zoom}-{p.strip('/').replace('/', '-') or 'home'}")
    k.goto(server.url + "/")
    assert longest_name() in k.page.inner_text("body") and "10,000,000 chips" in k.page.inner_text("body")


def test_settings_by_tapping_and_beacon(server, data_dir, k):
    """Tap the Night chip and the Largest chip (auto-submits; no typing), and check the beacon reported."""
    k.fresh("pw5")
    k.goto(server.url + "/settings")
    with k.page.expect_navigation(wait_until="load"):
        k.page.locator("label.chip", has_text="Night").click()
    assert k.page.evaluate("() => getComputedStyle(document.body).backgroundColor") == "rgb(0, 0, 0)"
    with k.page.expect_navigation(wait_until="load"):
        k.page.locator("label.chip", has_text="Largest").click()
    assert k.page.locator(".pg.z3").count() == 1
    check(k, "settings after taps")
    k.page.wait_for_timeout(300)
    assert not k.errors
    s = Store(f"{data_dir}/einkpoker.sqlite3")
    try:
        loads = [e for e in s.events("load") if e["path"] == "/settings"]
        taps = [e for e in s.events("tap") if e["path"] == "/settings"]
        assert loads and loads[0]["data"]["w"] == 618 and loads[0]["data"]["dpr"] == 1
        assert taps and taps[-1]["data"]["tag"] in ("span", "label", "input")
    finally:
        s.close()
