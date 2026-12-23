"""Frees a closed window at once and on the main thread
(docs/radar-architecture.md, closed windows).

What is left of an emptied window are Python objects that refer to each
other. Only Python's cycle collector frees them, whenever it runs next and
in whatever thread makes it run. That may be a worker, and GTK allows its
widgets to be destroyed on the main thread only."""

import gc

from gi.repository import GLib

# A worker (radar, nowcast) may hold the window until its request ends:
# look again after so many seconds, so many times.
AGAIN_SECONDS = 5
TRIES = 12


def collect(window):
    """Call when `window` is closed and emptied."""
    alive = window.weak_ref()
    left = TRIES

    def again():
        nonlocal left
        gc.collect()
        left -= 1
        return left > 0 and alive() is not None

    def first():
        if again():
            GLib.timeout_add_seconds(AGAIN_SECONDS, again)
        return GLib.SOURCE_REMOVE

    # Not at once: the caller still refers to the window.
    GLib.idle_add(first, priority=GLib.PRIORITY_DEFAULT)
