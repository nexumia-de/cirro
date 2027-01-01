"""The job and the timer every data source polls with (issue #214). The
clock and the GLib timers of Timer are fakes; what this does not show:
when GLib runs a timer after a real sleep of the phone."""

import gc
import threading
import weakref
from datetime import timedelta

import pytest

pytest.importorskip("gi")

from gi.repository import GLib  # noqa: E402

from cirro import polling  # noqa: E402
from tests.main_loop import run_until  # noqa: E402

MINUTE = timedelta(minutes=1)


class Owner:
    def __init__(self):
        self.job = polling.Job("polling-test", self.done)
        self.answers = []

    def done(self, answer):
        self.answers.append((answer, threading.current_thread(), bool(self.job)))


def test_the_answer_comes_on_the_main_thread():
    owner = Owner()
    assert not owner.job
    assert owner.job.start(lambda *args: (args, threading.current_thread().name), 1, 2)
    assert owner.job
    run_until(lambda: owner.answers)
    # Not running any more when it is told, so that it can start again.
    assert owner.answers == [(((1, 2), "polling-test"), threading.main_thread(), False)]


def test_a_job_never_runs_twice_at_once():
    gate = threading.Event()
    owner = Owner()
    assert owner.job.start(gate.wait, 10)
    assert not owner.job.start(lambda: "second")
    gate.set()
    run_until(lambda: not owner.job)
    assert [answer for answer, *_ in owner.answers] == [True]
    assert owner.job.start(lambda: "third")
    run_until(lambda: not owner.job)
    assert owner.answers[-1][0] == "third"


def test_work_that_raises_does_not_block_the_next_run(caplog):
    owner = Owner()
    owner.job.start(lambda: 1 / 0)
    run_until(lambda: not owner.job)
    assert owner.answers[0][0] is None
    assert "polling-test failed" in caplog.text
    assert owner.job.start(lambda: "next")
    run_until(lambda: not owner.job)
    assert owner.answers[-1][0] == "next"


def test_a_running_job_does_not_hold_who_asked():
    gate = threading.Event()
    owner = Owner()
    job = owner.job
    job.start(gate.wait, 10)
    gone = weakref.ref(owner)
    del owner
    gc.collect()
    held = gone() is not None
    gate.set()
    run_until(lambda: not job)
    assert not held


class Phone:
    """A boot clock and the GLib timers started on it."""

    def __init__(self):
        self.seconds = 1000.0
        self.started = []
        self.callbacks = {}
        self.fired = 0
        self.timer = polling.Timer(self.fire, clock=lambda: self.seconds, add=self.add)

    def fire(self):
        self.fired += 1

    def add(self, seconds, callback):
        self.started.append(seconds)
        # A real source, so that the timer has one to remove.
        source = GLib.timeout_add(3_600_000, lambda: GLib.SOURCE_REMOVE)
        self.callbacks[source] = callback
        return source

    @property
    def pending(self):
        context = GLib.MainContext.default()
        return [source for source in self.callbacks if context.find_source_by_id(source)]

    def end(self):
        for source in self.pending:
            GLib.source_remove(source)


@pytest.fixture
def phone():
    phone = Phone()
    yield phone
    phone.end()


def test_a_new_time_replaces_the_old_one(phone):
    phone.timer.start(5 * MINUTE)
    phone.timer.start(2 * MINUTE)
    assert phone.timer and phone.started == [300, 120]
    assert len(phone.pending) == 1


def test_a_timer_fires_once(phone):
    phone.timer.start(MINUTE)
    (source,) = phone.pending
    assert phone.callbacks[source]() == GLib.SOURCE_REMOVE
    assert phone.fired == 1 and not phone.timer and phone.timer.due is None


def test_a_cancelled_timer_does_not_come_back(phone):
    phone.timer.start(MINUTE)
    phone.timer.cancel()
    assert not phone.timer and not phone.pending
    phone.timer.pause()
    phone.timer.resume()
    assert not phone.timer


def test_what_came_due_during_a_sleep_fires_on_resume(phone):
    phone.timer.start(5 * MINUTE)
    phone.timer.pause()
    assert not phone.timer and not phone.pending
    phone.seconds += 3600
    phone.timer.resume()
    assert phone.started == [300, 1]


def test_a_pause_keeps_the_rest_of_the_time(phone):
    phone.timer = polling.Timer(phone.fire, clock=lambda: phone.seconds, add=phone.add, paused=True)
    phone.timer.start(5 * MINUTE)  # an answer while nobody looks
    assert not phone.started
    phone.seconds += 120
    phone.timer.resume()
    phone.timer.resume()
    assert phone.started == [180] and len(phone.pending) == 1


def test_by_default_glib_runs_it():
    class Listener:
        fired = 0

        def fire(self):
            self.fired += 1

    listener = Listener()
    timer = polling.Timer(listener.fire)
    timer.start(timedelta(0))
    run_until(lambda: listener.fired)
    assert not timer
