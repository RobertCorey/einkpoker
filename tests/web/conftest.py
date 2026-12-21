import pytest


@pytest.fixture(autouse=True)
def fresh_beacon_limits():
    """The beacon's per-minute limits are process-wide, and the live server shares this process: tapping through a
    sit-and-go earlier in the run would otherwise use up 127.0.0.1's quota for the beacon tests."""
    from einkpoker.web import pages
    with pages._beacon_lock:
        pages._beacon_minute = -1
        pages._beacon_counts.clear()
    yield
