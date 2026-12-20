from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.fake_crcon import FakeCrcon
from tests.fake_rcon import FIXTURES, FakeRconServer


@pytest.fixture
def fake_rcon() -> Iterator[FakeRconServer]:
    server = FakeRconServer()
    server.start()
    yield server
    server.stop()


@pytest.fixture
def recordings() -> Path:
    """Folder with sample recordings of the prototype."""
    return FIXTURES / "samples"


@pytest.fixture
def fake_crcon() -> Iterator[FakeCrcon]:
    server = FakeCrcon()
    server.start()
    yield server
    server.stop()
