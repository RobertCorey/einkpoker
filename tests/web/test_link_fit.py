"""Linking in real browsers: a phone joins the Kindle's account by typing the code, a new Kindle gets a played account
without a keypress, and every linking screen fits both Kindles with the widest names and a long address."""
import os
import re

import pytest

from einkpoker.store import Store
from einkpoker.web.accounts import longest_name
from einkpoker.web.link import new_code
from einkpoker.web.security import COOKIE, hash_token, new_token
from kindle import OUT, SIZES
from test_fit import check
from test_feedback_fit import fits

pytestmark = pytest.mark.browser
# *.localhost always resolves to this machine in Chromium: as long as the private address the Pi is likely to have.
LONG_HOST = "raspberrypi-kitchen.tail1234ab.ts.net.localhost"


@pytest.fixture
def k(kindle):
    def fresh(size):
        kindle.ctx.close()
        kindle.errors.clear()
        return kindle.new_context(size)
    kindle.fresh = fresh
    yield kindle
    fresh("pw5")


@pytest.fixture
def make(server, data_dir):
    """make(name, chips) -> a device token for a new account; make.store for looking things up."""
    s = Store(f"{data_dir}/einkpoker.sqlite3")
    s.conn.execute("DELETE FROM pairing_misses")

    def f(name, chips=0):
        aid = s.create_account(name)
        if chips:
            s.add_chips(aid, chips, "bonus")
        tok = new_token()
        s.add_token(aid, hash_token(tok))
        return tok
    f.store = s
    yield f
    s.close()


def tap(page, selector):
    with page.expect_navigation(wait_until="load"):
        page.locator(selector).click()


def cookies(url, tok, night="0", zoom="0"):
    return [{"name": n, "value": v, "url": url} for n, v in ((COOKIE, tok), ("ep_night", night), ("ep_size", zoom))]


@pytest.fixture
def phone(k):
    ctx = k.browser.new_context(viewport={"width": 390, "height": 664})
    yield ctx.new_page()
    ctx.close()


def test_a_phone_joins_by_typing_the_code(server, k, make, phone):
    k.fresh("pw5")
    k.ctx.add_cookies(cookies(server.url, make("Gray Heron 41", 1000)))
    k.goto(server.url + "/settings")
    tap(k.page, "a[href='/link']")
    tap(k.page, ".pri")
    code = k.page.locator("[data-code]").inner_text()
    assert re.fullmatch(r"\w{3} \w{3}", code)

    phone.goto(server.url + "/join")
    phone.locator("input[name=c]").fill(code.lower())
    tap(phone, ".pri")
    assert "Gray Heron 41" in phone.inner_text("body")
    assert phone.evaluate("() => document.documentElement.scrollWidth <= innerWidth")
    phone.screenshot(path=os.path.join(OUT, "link-phone-choose.png"))
    tap(phone, ".pri")
    assert "Both devices now play as Gray Heron 41" in phone.inner_text("body")
    phone.goto(server.url + "/")
    assert "3,500 chips" in phone.inner_text("body")
    tap(k.page, ".pri")  # Done
    assert k.page.locator("[data-linked]").count() == 1
    assert not k.errors


def test_a_new_kindle_gets_the_phones_account_without_typing(server, k, make, phone):
    k.fresh("pw5")
    k.goto(server.url + "/link")
    tap(k.page, ".pri")
    code = k.page.locator("[data-code]").inner_text().replace(" ", "")
    phone.context.add_cookies(cookies(server.url, make("Quiet Otter 7", 1000)))
    phone.goto(f"{server.url}/join?c={code}")  # what the QR code opens
    tap(phone, ".pri")
    k.goto(server.url + "/")
    assert "Quiet Otter 7" in k.page.inner_text("body") and "3,500 chips" in k.page.inner_text("body")


@pytest.mark.parametrize("size", ["pw5", "reader"])
@pytest.mark.parametrize("night,zoom", [("0", "0"), ("1", "0"), ("0", "3"), ("1", "3")])
def test_linking_screens_fit(server, k, make, size, night, zoom):
    base = server.url.replace("127.0.0.1", LONG_HOST)
    tag = f"{size}-n{night}-z{zoom}"
    here, there = make(longest_name(), 9_997_500), make(longest_name(), 9_997_500)
    k.fresh(size)
    k.ctx.add_cookies(cookies(base, here, night, zoom))

    def seen(name, typing=False):
        (fits if typing else check)(k, f"{tag} {name}")
        k.shot(f"link-{tag}-{name}")
    k.goto(base + "/link")
    seen("start")
    tap(k.page, ".pri")
    assert k.page.locator("[data-code]").count() == 1
    k.goto(base + "/link?checked=1")
    seen("code")
    q = k.page.locator("svg.qr").bounding_box()
    c = k.page.locator("[data-code]").bounding_box()
    assert abs(q["width"] - q["height"]) < 1 and q["width"] >= 200 and c["x"] >= q["x"] + q["width"]
    assert c["x"] + c["width"] <= SIZES[size][0]

    k.goto(base + "/join")
    seen("enter", typing=True)
    k.page.locator("input[name=c]").fill("222222")
    tap(k.page, ".pri")
    assert k.page.locator(".err").count() == 1
    seen("enter-wrong", typing=True)

    s = make.store  # the choice between two played accounts, the most text there is
    th = hash_token(there)
    k.goto(f"{base}/join?c={s.start_pairing(th, s.device(th).account_id, new_code, 600)}")
    assert k.page.locator("[data-warning]").count() == 1
    seen("choose")
    spare = make(longest_name())  # a played account linking an unplayed one: the caution instead
    ts = hash_token(spare)
    k.goto(f"{base}/join?c={s.start_pairing(ts, s.device(ts).account_id, new_code, 600)}")
    assert "only link a device that's yours" in k.page.inner_text("body")
    seen("choose-mine")
    tap(k.page, ".pri")
    seen("linked")
