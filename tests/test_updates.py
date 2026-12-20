import sys
from typing import Any, ClassVar

import pytest
import velopack

from lamacast.app import updates


class FakeManager:
    """Stands in for velopack.UpdateManager; `found` is the update a check finds."""

    found: Any = None
    portable = False
    applied: ClassVar[list[tuple[Any, bool, bool]]] = []

    def __init__(self, source: Any) -> None:
        self.downloaded: Any = None

    def get_is_portable(self) -> bool:
        return self.portable

    def check_for_updates(self) -> Any:
        return self.found

    def download_updates(self, update: Any) -> None:
        self.downloaded = update

    def wait_exit_then_apply_updates(self, update: Any, silent: bool, restart: bool) -> None:
        self.applied.append((update, silent, restart))


class Update:
    class TargetFullRelease:
        Version = "0.2.0"


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> type[FakeManager]:
    FakeManager.found, FakeManager.portable, FakeManager.applied = None, False, []
    monkeypatch.setattr(velopack, "UpdateManager", FakeManager)
    monkeypatch.setattr(velopack, "GithubSource", lambda url: url)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    return FakeManager


def run_check() -> updates.Updater:
    updater = updates.Updater()
    updater.start()
    updater._thread.join(5)
    return updater


def test_from_source_nothing_is_installed_or_updated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delattr(sys, "frozen", raising=False)
    monkeypatch.setattr(velopack, "App", lambda: pytest.fail("touched Velopack"))
    updates.handle_setup()
    updater = updates.Updater()
    updater.start()
    assert not updater._thread.is_alive()
    updater.apply_on_exit()


def test_an_update_is_downloaded_and_applied_after_exit(fake: type[FakeManager]) -> None:
    fake.found = Update()
    updater = run_check()
    updater.apply_on_exit()
    assert fake.applied == [(fake.found, True, False)]


def test_with_nothing_newer_nothing_is_applied(fake: type[FakeManager]) -> None:
    run_check().apply_on_exit()
    assert fake.applied == []


def test_the_portable_zip_is_left_alone(fake: type[FakeManager]) -> None:
    fake.found, fake.portable = Update(), True
    run_check().apply_on_exit()
    assert fake.applied == []


def test_a_failed_check_is_only_logged(
    fake: type[FakeManager], monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def offline(self: FakeManager) -> Any:
        raise OSError("offline")

    monkeypatch.setattr(FakeManager, "check_for_updates", offline)
    caplog.set_level("INFO")
    run_check().apply_on_exit()
    assert "offline" in caplog.text
    assert fake.applied == []
