import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(__file__))


@pytest.fixture(scope="session")
def data_dir():
    d = tempfile.mkdtemp(prefix="einkpoker-test-")
    os.environ["EINKPOKER_DATA"] = d  # the app keeps its SQLite db and secrets here
    return d


@pytest.fixture(scope="session")
def server(data_dir):
    from kindle import LiveServer
    s = LiveServer()
    yield s
    s.stop()


@pytest.fixture(scope="session")
def kindle():
    from kindle import Kindle
    k = Kindle("pw5")
    yield k
    k.close()
