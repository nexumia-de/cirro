"""Brings the answer of a request in a worker thread to the main thread."""

from gi.repository import GLib
from phosh_toolkit.widgets import weakly


def when_done(future, method, *args):
    """Calls `method(*args, future)` on the main thread. A request that
    still runs does not hold the object of `method` once that is closed;
    it does hold `args`, so these must not lead to the map."""
    call = weakly(method)
    future.add_done_callback(
        lambda f: GLib.idle_add(call, *args, f, priority=GLib.PRIORITY_DEFAULT)
    )
