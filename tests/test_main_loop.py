"""The helpers that wait on the GLib main loop (tests/main_loop.py)."""

import gc

import pytest

pytest.importorskip("gi")

from gi.repository import GLib  # noqa: E402

from tests.main_loop import collect  # noqa: E402


class Circle:
    """Freed only by Python's cycle collector."""

    def __init__(self, freed):
        self.me = self
        self.freed = freed

    def __del__(self):
        self.freed.append(True)


def test_collect_gets_through_a_busy_main_loop():
    """Arriving map tiles go before the idle callback with which a closed
    window lets go of its split view (issue #207)."""
    events = 2000
    freed = []
    held = [Circle(freed)]

    def event():
        nonlocal events
        events -= 1
        return events > 0

    def let_go():
        held.clear()
        return GLib.SOURCE_REMOVE

    GLib.idle_add(event, priority=GLib.PRIORITY_DEFAULT)
    GLib.idle_add(let_go, priority=GLib.PRIORITY_DEFAULT_IDLE)
    collect(lambda: freed)
    assert freed


def test_collect_collects_while_the_main_loop_never_rests():
    """An animation, say; and it ends."""
    freed = []
    gc.disable()  # only what collect() collects
    source = GLib.idle_add(lambda: GLib.SOURCE_CONTINUE, priority=GLib.PRIORITY_DEFAULT)
    try:
        Circle(freed)
        collect(lambda: freed)
        assert freed
        collect(lambda: False, seconds=0.2)
    finally:
        GLib.source_remove(source)
        gc.enable()
