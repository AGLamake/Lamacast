"""Installing and updating the built app with Velopack, from GitHub Releases.

An update is downloaded quietly while the app runs and put in place once it is closed, so
nothing restarts under a match being watched or recorded.
"""

import logging
import os
import sys
import threading

import velopack

log = logging.getLogger(__name__)
REPOSITORY = "https://github.com/AGLamake/Lamacast"
SOURCE_VARIABLE = (
    "LAMACAST_UPDATES"  # a folder or address of releases, to try one before publishing
)


def installed() -> bool:
    """Only the built program is installed by Velopack; a run from source is not."""
    return bool(getattr(sys, "frozen", False))


def handle_setup() -> None:
    """Let Velopack do its part of installing, updating and removing; it may exit the process here.

    It has to run first thing, before any window or thread.
    """
    if installed():
        velopack.App().run()


class Updater:
    """Looks for a newer release on a thread of its own and applies it when the app exits."""

    def __init__(self) -> None:
        self._manager: velopack.UpdateManager | None = None
        self._ready: velopack.UpdateInfo | None = None
        self._thread = threading.Thread(target=self._fetch, name="lamacast-updates", daemon=True)

    def start(self) -> None:
        if installed():
            self._thread.start()

    def apply_on_exit(self) -> None:
        """If an update was downloaded, have Velopack put it in place after this process ends."""
        if self._ready is None or self._manager is None:
            return
        log.info("the update will be applied after exit")
        self._manager.wait_exit_then_apply_updates(self._ready, silent=True, restart=False)

    def _fetch(self) -> None:
        try:
            manager = velopack.UpdateManager(source())
            if manager.get_is_portable():
                return  # the zip: a folder Velopack does not own, so it is left alone
            update = manager.check_for_updates()
            if update is None:
                return
            log.info("downloading update %s", update.TargetFullRelease.Version)
            manager.download_updates(update)
        except Exception as error:  # offline, rate limited, or a release without Velopack files
            log.info("no update: %s", error)
            return
        self._manager, self._ready = manager, update
        log.info("update %s is ready and will be applied on exit", update.TargetFullRelease.Version)


def source() -> velopack.GithubSource | str:
    return os.environ.get(SOURCE_VARIABLE) or velopack.GithubSource(REPOSITORY)
