"""The latest run of a sampling worker counts, and none outlives its owner
(issue #177)."""

import threading
import time

import pytest

pytest.importorskip("gi")
from gi.repository import GLib  # noqa: E402

from cirro.sampling import Sampling  # noqa: E402


class Owner:
    def __init__(self):
        self.results = []
        self.sampling = Sampling("test-sampling", self.done)

    def done(self, result):
        self.results.append((result, threading.current_thread()))


def settle():
    """Until the workers have ended and their answers are in."""
    end = time.monotonic() + 10
    while any(thread.name == "test-sampling" for thread in threading.enumerate()):
        assert time.monotonic() < end, "timed out"
        time.sleep(0.005)
    while GLib.MainContext.default().iteration(False):
        pass


def test_the_result_arrives_on_the_main_thread():
    owner = Owner()
    owner.sampling.start(lambda cancelled: threading.current_thread().name)
    settle()
    assert owner.results == [("test-sampling", threading.main_thread())]


def test_a_newer_run_ends_the_one_before():
    owner = Owner()
    seen = []

    def endless(cancelled):
        while not cancelled():
            time.sleep(0.005)
        seen.append("cancelled")

    owner.sampling.start(endless)
    owner.sampling.start(lambda cancelled: "new")
    settle()
    assert seen == ["cancelled"]
    assert [result for result, _ in owner.results] == ["new"]


def test_a_late_result_is_dropped():
    """The worker had finished when it was stopped, or its owner is gone."""
    stopped, gone = Owner(), Owner()
    results = gone.results
    for owner in (stopped, gone):
        owner.sampling.start(lambda cancelled: "late")
    del owner
    stopped.sampling.stop()
    del gone
    settle()
    assert stopped.results == results == []
