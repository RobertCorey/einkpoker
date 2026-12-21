"""M1 acceptance: a whole sit-and-go is playable on a Kindle by tapping, with no typing, no scrolling, no dropdowns.

UI conventions these tests rely on (see CLAUDE.md):
- every page with an obvious next step has exactly one element with class `pri` (a button or link): the default
  action, placed bottom-right for the right thumb;
- table pages carry `data-hand` (hand number) and `data-seq` (action number) on some element;
- the page that ends a sit-and-go carries `data-sng-over`;
- pages that allow typing (only account pages, later) carry `data-typing-ok` on <body>.
"""
import pytest

from kindle import SIZES, SLACK

pytestmark = pytest.mark.browser
EDGE = 40  # the primary button's right edge must be within this many px of the screen edge


def check_page(k, label):
    f = k.fit()
    assert f.ok, (f"{label}: {k.page.url} is {f.content_height}px tall (limit {f.height - SLACK}) "
                  f"and {f.scroll_width}px wide (limit {f.width})")
    assert not k.errors, f"{label}: script errors {k.errors}"
    assert k.page.locator("select").count() == 0, f"{label}: <select> never opens on the Kindle"
    if not k.page.evaluate("() => document.body.hasAttribute('data-typing-ok')"):
        n = k.page.locator("textarea, input:not([type]), input[type=text], input[type=number], "
                           "input[type=email], input[type=search]").count()
        assert n == 0, f"{label}: typing is not allowed here"
    pri = k.page.locator(".pri")
    assert pri.count() <= 1, f"{label}: more than one .pri"
    if pri.count():
        box = pri.bounding_box()
        assert box and box["x"] + box["width"] >= f.width - EDGE, f"{label}: .pri not at the right edge"


def test_home_fits(server, kindle):
    kindle.goto(server.url + "/")
    check_page(kindle, "home")
    kindle.shot("home")


def tap_through(k, server, max_taps, stop_after_hands=None):
    """Tap the primary button until the sit-and-go ends (or enough hands are played). Returns pages seen."""
    k.goto(server.url + "/")
    hands, taps = set(), 0
    tallest = (0, "")
    while taps < max_taps:
        check_page(k, f"tap {taps}")
        f = k.fit()
        if f.content_height > tallest[0]:
            tallest = (f.content_height, k.page.url)
            k.shot("tallest")
        if k.page.locator("[data-sng-over]").count():
            return taps, hands, tallest
        h = k.page.locator("[data-hand]")
        if h.count():
            hands.add(h.first.get_attribute("data-hand"))
            if stop_after_hands and len(hands) > stop_after_hands:
                return taps, hands, tallest
        pri = k.page.locator(".pri")
        assert pri.count() == 1, f"stuck: no .pri on {k.page.url}"
        with k.page.expect_navigation(wait_until="load"):
            pri.click()
        taps += 1
    pytest.fail(f"sit-and-go did not end within {max_taps} taps ({len(hands)} hands)")


def test_play_twenty_hands_by_tapping(server, kindle):
    pytest.importorskip("einkpoker.web.game")
    taps, hands, tallest = tap_through(kindle, server, max_taps=400, stop_after_hands=20)
    assert len(hands) >= 20 or kindle.page.locator("[data-sng-over]").count()
    print(f"\n{taps} taps, {len(hands)} hands, tallest page {tallest[0]}px at {tallest[1]}")


@pytest.mark.slow
def test_play_a_whole_sit_and_go_by_tapping(server, kindle):
    pytest.importorskip("einkpoker.web.game")
    tap_through(kindle, server, max_taps=5000)


def test_table_fits_the_reading_kindle_too(server):
    pytest.importorskip("einkpoker.web.game")
    from kindle import Kindle
    k = Kindle("reader")
    try:
        tap_through(k, server, max_taps=60, stop_after_hands=3)
    finally:
        k.close()
    assert SIZES["reader"] == (636, 740)


def seq(k):
    loc = k.page.locator("[data-seq]")
    return loc.first.get_attribute("data-seq") if loc.count() else None


def test_stale_form_does_nothing(server, kindle):
    pytest.importorskip("einkpoker.web.game")
    k = kindle
    k.goto(server.url + "/")
    for _ in range(50):  # find a table page whose primary action is a form
        if k.page.locator("form .pri").count() and k.page.locator("[data-seq]").count():
            break
        with k.page.expect_navigation(wait_until="load"):
            k.page.locator(".pri").click()
    form = k.page.evaluate("""() => { const b = document.querySelector('.pri'); const f = b && b.form;
        if (!f) return null; const d = {}; for (const e of f.elements) if (e.name) d[e.name] = e.value;
        if (b.name) d[b.name] = b.value; return {action: f.action, data: d}; }""")
    assert form, "the table's primary action should be a form POST"
    with k.page.expect_navigation(wait_until="load"):
        k.page.locator(".pri").click()
    here = k.page.url
    k.goto(here)
    before = seq(k)
    resp = k.page.request.post(form["action"], form=form["data"], max_redirects=5)
    assert resp.status < 500
    k.goto(here)
    after = seq(k)
    assert before == after, "replaying an old form changed the game"
