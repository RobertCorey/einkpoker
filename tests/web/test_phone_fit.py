"""The home page on a phone: every tile's name is whole, and all six tiles are on the first screen."""

import pytest

pytestmark = pytest.mark.browser


@pytest.fixture
def phone(kindle):
    ctx = kindle.browser.new_context(viewport={"width": 412, "height": 839})
    yield ctx.new_page()
    ctx.close()


def test_home_tiles_are_whole_on_a_phone(server, phone):
    phone.goto(server.url + "/")
    tiles = phone.locator(".tile")
    assert tiles.count() == 6
    cut = phone.evaluate(
        "() => [].filter.call(document.querySelectorAll('.tile b, .tl'), e => e.scrollWidth > e.clientWidth)"
        ".map(e => e.textContent)"
    )
    assert cut == []
    last = tiles.last.bounding_box()
    assert last["y"] + last["height"] <= 839
