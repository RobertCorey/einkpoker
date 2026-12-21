"""The Feedback link and page on the Kindle stand-in: the link is on every screen (tables included) at the top,
the page fits both Kindles at normal and largest text, and a single tapped chip sends feedback and comes back."""
import pytest

from einkpoker.store import Store
from einkpoker.web.security import COOKIE, hash_token, new_token
from kindle import SIZES, SLACK
import states

pytestmark = pytest.mark.browser
EDGE = 40
ONE_LINE = ("() => { const ys = [...document.querySelector('header.top').children]"
            ".map(e => e.getBoundingClientRect().top); return Math.max(...ys) - Math.min(...ys); }")


@pytest.fixture(scope="module")
def player(server, data_dir):
    """A device token for an account sitting at a six-seat table, facing a raise, with auto-fold 70%."""
    s = Store(f"{data_dir}/einkpoker.sqlite3")
    aid = s.create_account("Feedback Tester")
    tok = new_token()
    s.add_token(aid, hash_token(tok))
    states.install(s, aid, states.your_turn_flop())
    s.save_game(aid, "table_prefs", {"autofold": 70})
    s.close()
    return aid, tok


@pytest.fixture
def k(kindle):
    def fresh(size):
        kindle.ctx.close()
        kindle.errors.clear()
        return kindle.new_context(size)
    kindle.fresh = fresh
    yield kindle
    fresh("pw5")


def login(k, server, tok, size, night="0", zoom="0"):
    k.fresh(size)
    k.ctx.add_cookies([{"name": COOKIE, "value": tok, "url": server.url},
                       {"name": "ep_night", "value": night, "url": server.url},
                       {"name": "ep_size", "value": zoom, "url": server.url}])


def fits(k, label):
    f = k.fit()
    w, h = SIZES[k.size]
    assert f.ok, f"{label}: {f.content_height}px tall, {f.scroll_width}px wide"
    assert not k.errors, f"{label}: {k.errors}"
    pri = k.page.locator(".pri")
    assert pri.count() == 1, f"{label}: {pri.count()} .pri"
    box = pri.bounding_box()
    assert box["x"] + box["width"] >= w - EDGE and box["y"] + box["height"] >= h * 0.75, f"{label}: .pri placement"
    assert k.page.evaluate(ONE_LINE) < 10, f"{label}: the top line wrapped"


def link_ok(k, label, from_path):
    a = k.page.locator("header.top a.fb")
    assert a.count() == 1, f"{label}: no Feedback link"
    assert a.inner_text() == "Feedback" and "pri" not in (a.get_attribute("class") or "")
    assert a.get_attribute("href") == "/feedback?from=" + from_path.replace("?", "%3F").replace("=", "%3D")
    box = a.bounding_box()
    w, _ = SIZES[k.size]
    assert box["y"] + box["height"] < 60 and box["x"] + box["width"] >= w - EDGE, f"{label}: link not top right"


@pytest.mark.parametrize("size", ["pw5", "reader"])
@pytest.mark.parametrize("night,zoom", [("0", "0"), ("0", "3"), ("1", "3")])
def test_link_on_home_and_table(server, player, k, size, night, zoom):
    _, tok = player
    login(k, server, tok, size, night, zoom)
    for p in ["/", "/play", "/play/last", "/settings", "/play?fb=1"]:
        k.goto(server.url + p)
        label = f"{size} night={night} size={zoom} {p}"
        fits(k, label)
        if "fb=1" in p:
            assert k.page.locator("header.top .fb").inner_text() == "Thanks, saved."
        else:
            link_ok(k, label, p)
    k.goto(server.url + "/play")
    assert k.page.locator("[data-hand][data-seq]").count() == 1  # really the table
    k.shot(f"feedback-link-table-{size}-n{night}-z{zoom}")


@pytest.mark.parametrize("size", ["pw5", "reader"])
@pytest.mark.parametrize("night,zoom", [("0", "0"), ("0", "3"), ("1", "0"), ("1", "3")])
def test_feedback_page_fits(server, player, k, size, night, zoom):
    _, tok = player
    login(k, server, tok, size, night, zoom)
    k.goto(server.url + "/feedback?from=/play")
    label = f"{size} night={night} size={zoom} /feedback"
    fits(k, label)
    assert k.page.evaluate("() => document.body.hasAttribute('data-typing-ok')")
    assert k.page.locator("header.top .fb").count() == 0  # no link to itself
    assert k.page.locator("select, details").count() == 0
    k.shot(f"feedback-page-{size}-n{night}-z{zoom}")
    # with every chip on, a full note and the error line it is no taller
    for c in k.page.locator("label.chip").all():
        c.click()
    k.page.fill("textarea", "x " * 1000)
    assert k.fit().ok, label + " all chosen"
    _, h = SIZES[size]
    assert k.page.locator("textarea").bounding_box()["y"] < h - SLACK


def test_tap_a_chip_and_send_from_the_table(server, data_dir, player, k):
    aid, tok = player
    login(k, server, tok, "pw5")
    k.goto(server.url + "/play")
    seq = k.page.locator("[data-seq]").get_attribute("data-seq")
    with k.page.expect_navigation(wait_until="load"):
        k.page.locator("header.top a.fb").click()
    k.page.locator("label.chip", has_text="Bet sizes are wrong").click()
    k.page.wait_for_timeout(300)
    assert k.page.url.endswith("/feedback?from=/play")
    k.page.locator("label.chip", has_text="Bot did something dumb").click()
    with k.page.expect_navigation(wait_until="load"):
        k.page.locator(".pri").click()  # Send
    assert k.page.url == server.url + "/play?fb=1"
    assert k.page.locator("header.top .fb").inner_text() == "Thanks, saved."
    assert k.page.locator("[data-seq]").get_attribute("data-seq") == seq  # the hand didn't move
    fits(k, "table after feedback")
    k.shot("feedback-thanks-table")
    s = Store(f"{data_dir}/einkpoker.sqlite3")
    try:
        row = [r for r in s.feedback() if r["account_id"] == aid][0]
    finally:
        s.close()
    assert row["reasons"] == ["bot", "sizes"] and row["from_path"] == "/play"
    assert row["context"][0]["seq"] == int(seq) and row["user_agent"].endswith("Kindle/3.0+")
    assert row["viewport"] and row["viewport"]["w"] == 618


def test_back_returns_without_saving(server, data_dir, player, k):
    aid, tok = player
    login(k, server, tok, "pw5")
    k.goto(server.url + "/feedback?from=/play/last")
    with k.page.expect_navigation(wait_until="load"):
        k.page.locator("a.btn", has_text="Back").click()
    assert k.page.url == server.url + "/play/last"
