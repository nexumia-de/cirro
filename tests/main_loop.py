"""Runs the GLib main loop in tests: the one place that waits. GLib is
imported on use: test files without GTK run without it."""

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
