"""Cash tables against bots (rob is a cash player, 2026-12-20). Turns on when `einkpoker.web.cash` exists.

Conventions (see CLAUDE.md): `/cash` is the cash lobby, whose `.pri` sits you at the default stake; the cash table
carries `data-hand`, `data-seq`, `data-stack` (your chips behind, not counting chips already in the pot) and
`data-buyin` (total chips you brought to this table, rebuys included); it has a "leave table" button with class
`leave`; the home page carries `data-bankroll` (chips not at a table).
"""
import pytest

from acceptance.test_kindle_flow import check_page

pytestmark = pytest.mark.browser


def attr(k, sel, name):
    loc = k.page.locator(sel)
    return int(loc.first.get_attribute(name)) if loc.count() else None


def tap_pri(k):
    with k.page.expect_navigation(wait_until="load"):
        k.page.locator(".pri").click()


def test_cash_session_by_tapping_then_leave(server, kindle):
    pytest.importorskip("einkpoker.web.cash")
    k = kindle
    k.new_context("pw5")  # a fresh guest
    k.goto(server.url + "/")
    start = attr(k, "[data-bankroll]", "data-bankroll")
    assert start and start > 0
    k.goto(server.url + "/cash")
    check_page(k, "cash lobby")
    tap_pri(k)
    hands, taps = set(), 0
    while taps < 600:
        check_page(k, f"cash tap {taps}")
        h = k.page.locator("[data-hand]")
        if h.count():
            hands.add(h.first.get_attribute("data-hand"))
            if len(hands) > 30 and k.page.locator(".leave").count():
                break
        tap_pri(k)
        taps += 1
    assert len(hands) > 30, f"only {len(hands)} hands in {taps} taps"
    stack, buyin = attr(k, "[data-stack]", "data-stack"), attr(k, "[data-buyin]", "data-buyin")
    assert stack is not None and buyin and buyin > 0
    with k.page.expect_navigation(wait_until="load"):
        k.page.locator(".leave").first.click()
    k.goto(server.url + "/")
    after = attr(k, "[data-bankroll]", "data-bankroll")
    assert after == start - buyin + stack, "chips went missing or appeared when leaving the table"
    k.goto(server.url + "/cash")  # can sit again
    check_page(k, "cash lobby after leaving")
    assert k.page.locator(".pri").count() == 1


def test_cash_table_survives_walking_away(server, kindle):
    pytest.importorskip("einkpoker.web.cash")
    k = kindle
    k.new_context("pw5")
    k.goto(server.url + "/cash")
    tap_pri(k)
    seq = k.page.locator("[data-seq]").first.get_attribute("data-seq")
    k.goto(server.url + "/")  # wander off, come back
    k.goto(server.url + "/cash")
    assert k.page.locator("[data-seq]").count(), "returning to /cash should show the table you're seated at"
    assert k.page.locator("[data-seq]").first.get_attribute("data-seq") == seq
