"""The tap tool for the test Kindle: a tracking ID outside 0-15 crashes the Kindle's X server later on
(docs/research/test-kindle.md, "What broke it")."""
import os
import runpy
import struct
from pathlib import Path

import pytest

KTAP = Path(__file__).resolve().parents[2] / "tools/ktap"


@pytest.fixture
def ktap(monkeypatch):
    monkeypatch.setitem(os.environ, "KINDLE_HOST", "nowhere.invalid")
    return runpy.run_path(str(KTAP))


def test_a_tap_never_leaves_the_drivers_sixteen_fingers(ktap):
    for x, y in ((0, 0), (1235, 1647)):
        down, up = ktap["frames"](x, y)
        ids = [v for _, _, t, c, v in struct.iter_unpack("<llHHi", down + up) if (t, c) == (3, 0x39)]
        assert len(ids) == 2 and 0 <= ids[0] <= 15 and ids[1] == -1
