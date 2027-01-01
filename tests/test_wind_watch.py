"""The wind is fetched off the widget: the worker holds nobody, a stopped
watch drops the answer, and a failed fetch is not repeated with every
radar frame (architecture audit, finding 7.3)."""

import gc
import threading
import time
import weakref
from datetime import UTC, datetime, timedelta

import pytest

pytest.importorskip("gi")
from gi.repository import GLib  # noqa: E402

from cirro.wind_watch import REFRESH, RETRY, WindWatch  # noqa: E402

MEASURED = datetime(2026, 12, 1, 12, tzinfo=UTC)


class Owner:
    def __init__(self, fetch):
        self.changes = []
        self.watch = WindWatch(self.changed, fetch=fetch)

    def changed(self):
        self.changes.append(threading.current_thread())


def settle():
    end = time.monotonic() + 10
    while any(thread.name == "wind" for thread in threading.enumerate()):
        assert time.monotonic() < end, "timed out"
        time.sleep(0.005)
    while GLib.MainContext.default().iteration(False):
        pass


def test_the_measurements_arrive_on_the_main_thread():
    owner = Owner(lambda: (["station"], MEASURED))
    owner.watch.want()
    settle()
    assert owner.watch.wind[:2] == (["station"], MEASURED)
    assert owner.changes == [threading.main_thread()]


def test_the_worker_does_not_hold_its_owner():
    """A closed window's line would stay until the request ends, and be
    destroyed on the worker thread."""
    gate = threading.Event()

    def fetch():
        gate.wait(10)
        return [], MEASURED

    owner = Owner(fetch)
    owner.watch.want()
    gone = weakref.ref(owner)
    del owner
    gc.collect()
    held = gone() is not None
    gate.set()
    settle()
    assert not held


def test_a_stopped_watch_drops_the_answer():
    gate = threading.Event()

    def fetch():
        gate.wait(10)
        return [], MEASURED

    owner = Owner(fetch)
    owner.watch.want()
    owner.watch.stop()
    gate.set()
    settle()
    assert owner.watch.wind is None and not owner.changes
    owner.watch.want()
    settle()
    assert owner.watch.wind is None


def test_a_failure_keeps_the_measurements_and_waits_before_the_next_try():
    fetches = []

    def fetch():
        fetches.append(1)
        raise OSError("offline")

    owner = Owner(fetch)
    now = datetime.now(UTC)
    owner.watch.wind = ([], MEASURED, now)
    owner.watch.want(often=True)
    settle()
    assert not fetches  # still fresh
    owner.watch.wind = ([], MEASURED, now - REFRESH - timedelta(minutes=1))
    owner.watch.want(often=True)
    settle()
    owner.watch.want(often=True)  # the next radar frame, after the failure
    settle()
    assert len(fetches) == 1 and owner.watch.wind[1] == MEASURED
    owner.watch._tried = now - RETRY - timedelta(minutes=1)
    owner.watch.want(often=True)
    settle()
    assert len(fetches) == 2
    owner.watch.want()  # another place: at once
    settle()
    assert len(fetches) == 3


def test_recorded_data_fetches_nothing():
    fetches = []
    watch = WindWatch(Owner(None).changed, live=False, fetch=lambda: fetches.append(1))
    watch.want()
    settle()
    assert not fetches
