"""Runs the sampling of the radar frames in a worker thread: the latest
run counts, a newer one ends the one before (nowcast, places list).

The worker holds no widget (docs/radar-architecture.md, closed windows).
It would keep a closed window until it ends, and when it lets go last, GTK
destroys the widgets on the worker thread, where it must not be used."""

import threading
import weakref

from gi.repository import GLib
from phosh_toolkit.widgets import weakly


class Sampling:
    def __init__(self, name, done):
        """`done(result)`, a bound method, is called on the main thread
        while its object lives. `name` is the thread's."""
        self._name = name
        self._done = weakly(done)
        self._cancelled = threading.Event()

    def start(self, work):
        """Run `work(cancelled)` in a worker: it returns the result, or None
        once `cancelled()` is true. It must not refer to a widget."""
        self.stop()
        self._cancelled = threading.Event()
        threading.Thread(
            target=_work,
            args=(weakref.ref(self), self._cancelled, work),
            name=self._name,
            daemon=True,
        ).start()

    def stop(self):
        """End the run after the frame it is reading; no answer comes."""
        self._cancelled.set()


def _work(sampling, cancelled, work):
    result = work(cancelled.is_set)
    if result is not None:
        GLib.idle_add(_deliver, sampling, cancelled, result, priority=GLib.PRIORITY_DEFAULT)


def _deliver(sampling, cancelled, result):
    alive = sampling()
    if alive is not None and not cancelled.is_set():
        alive._done(result)
    return GLib.SOURCE_REMOVE
