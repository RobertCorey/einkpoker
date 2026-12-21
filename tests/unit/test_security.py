"""Unit tests for web/security.py and the beacon limiter (review fixes 3, 4, 6)."""
import os
import subprocess
import sys

import pytest

from einkpoker.web import pages
from einkpoker.web.security import ip_bucket, load_secret


@pytest.mark.parametrize("ip,bucket", [
    ("192.0.2.7", "192.0.2.7"),
    ("2001:db8:1:2:3:4:5:6", "2001:db8:1:2::/64"),
    ("2001:DB8:1:2::1", "2001:db8:1:2::/64"),
    ("::ffff:192.0.2.7", "192.0.2.7"),
    ("testclient", "testclient"),
])
def test_ip_bucket(ip, bucket):
    assert ip_bucket(ip) == bucket


# --- load_secret (fix 6) -----------------------------------------------------------------------------------------
LOAD = "import sys; from einkpoker.web.security import load_secret; print(load_secret(sys.argv[1]).hex())"


def test_load_secret_concurrent_first_start(tmp_path):
    for round_ in range(3):
        d = tmp_path / f"r{round_}"
        d.mkdir()
        ps = [subprocess.Popen([sys.executable, "-c", LOAD, str(d)], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                               text=True) for _ in range(8)]
        outs = [p.communicate(timeout=60) for p in ps]
        assert all(p.returncode == 0 for p in ps), [e for _, e in outs]
        keys = {o.strip() for o, _ in outs}
        assert len(keys) == 1 and len(bytes.fromhex(keys.pop())) == 32
        assert os.listdir(d) == ["secret.key"]  # no temp files left behind


def test_load_secret_loser_of_the_race_reads_the_winners_key(tmp_path, monkeypatch):
    winner = b"w" * 32
    real_link = os.link

    def racing_link(src, dst):
        with open(dst, "wb") as f:
            f.write(winner)
        return real_link(src, dst)  # raises FileExistsError, as when another process won
    monkeypatch.setattr(os, "link", racing_link)
    assert load_secret(str(tmp_path)) == winner
    assert os.listdir(tmp_path) == ["secret.key"]


@pytest.mark.parametrize("content", [b"", b"short"])
def test_load_secret_short_file_is_a_clear_error(tmp_path, content):
    (tmp_path / "secret.key").write_bytes(content)
    with pytest.raises(RuntimeError, match="damaged"):
        load_secret(str(tmp_path))
    assert (tmp_path / "secret.key").read_bytes() == content  # never silently replaced


# --- beacon limiter (fix 3) --------------------------------------------------------------------------------------
@pytest.fixture
def limiter(monkeypatch):
    monkeypatch.setattr(pages, "_beacon_minute", -1)
    monkeypatch.setattr(pages, "_beacon_total", 0)
    monkeypatch.setattr(pages, "_beacon_counts", {})
    return pages._beacon_allowed


T = 1_700_000_040.0  # the start of a minute


def test_beacon_limit_per_ipv6_64(limiter):
    assert all(limiter(f"2001:db8::{i:x}", T) for i in range(pages.BEACON_PER_MINUTE))
    assert not limiter("2001:db8::ffff", T)
    assert limiter("2001:db8:0:1::1", T)
    assert limiter("2001:db8::1", T + 60)  # next minute


def test_beacon_global_cap(limiter, monkeypatch):
    monkeypatch.setattr(pages, "BEACON_GLOBAL_PER_MINUTE", 5)
    assert [limiter(f"192.0.2.{i}", T) for i in range(7)] == [True] * 5 + [False] * 2
    assert limiter("192.0.2.99", T + 60)


def test_beacon_many_networks_dont_reset_everyone(limiter, monkeypatch):
    monkeypatch.setattr(pages, "BEACON_PER_MINUTE", 3)
    monkeypatch.setattr(pages, "BEACON_TRACKED", 4)
    assert all(limiter("192.0.2.1", T) for _ in range(3))
    for i in range(100):  # a flood of new addresses used to clear every counter
        limiter(f"198.51.100.{i}", T)
    assert not limiter("192.0.2.1", T)
    assert len(pages._beacon_counts) <= 4
