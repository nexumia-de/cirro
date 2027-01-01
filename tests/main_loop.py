"""Runs the GLib main loop in tests: the one place that waits. GLib is
imported on use: test files without GTK run without it."""

import gc
import time


def run_until(condition, seconds=10):
    """Run the main loop until `condition()` is true; fails after `seconds`."""
    from gi.repository import GLib

    context = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, f"timed out after {seconds} s"
        if not context.iteration(False):
            time.sleep(0.002)


def run_for(seconds):
    """Run the main loop for a fixed time: for an animation or a layout
    that has no state to wait for, or to show that nothing happens."""
    end = time.monotonic() + seconds
    run_until(lambda: time.monotonic() >= end, seconds + 10)


def run_pending():
    """Run what is ready now, without waiting."""
    from gi.repository import GLib

    while GLib.MainContext.default().iteration(False):
        pass


def collect(condition, seconds=5):
    """Run the main loop and Python's cycle collector until `condition()`,
    that something is freed, is true or `seconds` are over; the caller
    asserts it.

    Everything that is ready runs before each collection, which takes
    longer than most events: with one event each, arriving map tiles left
    an idle callback that holds a closed window no turn (issue #207). At
    most 0.1 s, as an animation always has something ready."""
    from gi.repository import GLib

    context = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        turn = time.monotonic() + 0.1
        while context.iteration(False) and time.monotonic() < turn:
            pass
        gc.collect()
        time.sleep(0.005)
