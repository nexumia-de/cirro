"""What every data source polls with: a `Job`, work in a worker thread
whose answer comes back on the main thread, and a `Timer` for the next
run. The sources keep what differs: when the next poll is due and what
an error means (docs/radar-architecture.md, Polling).

Both are true while something is under way: `if self._loading` asks
whether the job runs, `if self._timer` whether the next run is set."""

import logging
import threading
from weakref import WeakMethod

from gi.repository import GLib

from cirro.back_to_now import boot_seconds

log = logging.getLogger(__name__)


class Job:
    """Runs in a thread, never twice at once."""

    def __init__(self, name, done):
        """`done(answer)`, a bound method, is called on the main thread
        after each run while its object lives: the thread does not hold
        it. `name` is the thread's."""
        self._name = name
        self._done = WeakMethod(done)
        self._running = False

    def __bool__(self):
        return self._running

    def start(self, work, *args):
        """Run `work(*args)` in a thread; `done` gets what it returns, or
        None when it raises, which is logged as an error: work handles the
        errors it expects itself. False, and nothing is started, while an
        earlier run is not answered yet."""
        if self._running:
            return False
        self._running = True
        threading.Thread(target=self._work, args=(work, args), name=self._name, daemon=True).start()
        return True

    def _work(self, work, args):
        answer = None
        try:
            answer = work(*args)
        except Exception:  # or the job would count as running for ever
            log.exception("%s failed", self._name)
        # `work` comes along: its object, when nobody else holds it any
        # more, is let go of on the main thread.
        GLib.idle_add(self._answered, answer, work, priority=GLib.PRIORITY_DEFAULT)

    def _answered(self, answer, _work):
        self._running = False
        if done := self._done():
            done(answer)
        return GLib.SOURCE_REMOVE


class Timer:
    """Calls `fired()` once, at a time on the boot clock, which runs on
    while the phone sleeps. GLib's timers stand still then, so resume()
    fires at once what came due meanwhile."""

    def __init__(self, fired, clock=boot_seconds, add=None, paused=False):
        """`fired()`, a bound method, is called while its object lives.
        `add(seconds, callback)` starts the GLib timer, by default
        GLib.timeout_add_seconds. `paused`: as after pause()."""
        self._fired = WeakMethod(fired)
        self._clock = clock
        self._add = add
        self._source = 0
        self._paused = paused
        self.due = None  # on the clock, also while paused; None: not set

    def __bool__(self):
        return self._source != 0

    def start(self, delay):
        """Fire after `delay` (a timedelta) instead of when it was set to."""
        self.start_at(self._clock() + delay.total_seconds())

    def start_at(self, due):
        """Fire when the clock shows `due`."""
        self.cancel()
        self.due = due
        if not self._paused:
            self._arm()

    def cancel(self):
        self._disarm()
        self.due = None

    def pause(self):
        """Do not fire until resume(), which keeps the time set."""
        self._paused = True
        self._disarm()

    def resume(self):
        self._paused = False
        if self.due is not None and not self._source:
            self._arm()

    def _arm(self):
        seconds = max(1, round(self.due - self._clock()))
        add = self._add or GLib.timeout_add_seconds
        self._source = add(seconds, self._on_timer)

    def _disarm(self):
        if self._source:
            GLib.source_remove(self._source)
            self._source = 0

    def _on_timer(self):
        self._source = 0
        self.due = None
        if fired := self._fired():
            fired()
        return GLib.SOURCE_REMOVE
