"""Which failed images of a map layer are asked for again: after a short
pause and a bounded number of times, so that playback neither waits for
ever for a step whose request failed once, nor asks a server that is
away again and again (issue #198)."""

from datetime import timedelta

from gi.repository import GLib

# From a failed request to the next one for the same image.
DELAY = timedelta(seconds=3)
# How often an image is asked for again before it is given up.
RETRIES = 2


class Retries:
    def __init__(self, ask):
        """`ask()` requests what is still missing and not `given_up()`."""
        self._ask = ask
        self._failures = {}  # url → how often in a row
        self._timer = 0

    @property
    def waiting(self):
        """Whether `ask()` is going to be called."""
        return self._timer != 0

    def failed(self, url):
        """A request failed: ask again later, unless it is given up."""
        self._failures[url] = self._failures.get(url, 0) + 1
        if not self.given_up(url) and not self._timer:
            # Milliseconds: whole seconds are rounded to a shared tick.
            self._timer = GLib.timeout_add(DELAY // timedelta(milliseconds=1), self._on_timer)

    def given_up(self, url):
        return self._failures.get(url, 0) > RETRIES

    def loaded(self, url):
        self._failures.pop(url, None)

    def reset(self):
        """Forget the failures: the user asks anew, or nobody looks."""
        self._failures.clear()
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0

    def _on_timer(self):
        self._timer = 0
        self._ask()
        return GLib.SOURCE_REMOVE
