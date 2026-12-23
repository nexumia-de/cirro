"""The way back to "Now" on the time bar (docs/radar-architecture.md,
Back to "Now"): which step it is, when a drag snaps to it, and when a
window that was away returns to it. No GTK."""

import time

# A drag that ends this close to "Now" means "Now": at most SNAP_STEPS
# away and SNAP_PX of the slider's way. At 360 px a radar step is about
# 6 px, so one step snaps; where a step is wide enough to be hit on
# purpose (desktop, layers with few steps) none does.
SNAP_STEPS = 2
SNAP_PX = 9
# Away for longer than this, the chosen time is forgotten.
AWAY_SECONDS = 5 * 60


def now_index(times, analysis_time, daily=False):
    """Index of the "Now" step in `times`. None without one: daily layers
    show "Today", and with `analysis_time` None all steps are ahead."""
    if daily or analysis_time not in times:
        return None
    return times.index(analysis_time)


def snap(index, now, step_px):
    """The index a drag that ended on `index` selects: `now` when that is
    near, on a slider with `step_px` px per step."""
    if now is None:
        return index
    steps = abs(index - now)
    return now if steps <= SNAP_STEPS and steps * step_px <= SNAP_PX else index


def boot_seconds():
    """A clock that nobody sets and that runs on while the phone sleeps
    (the monotonic clock stands still then)."""
    return time.clock_gettime(time.CLOCK_BOOTTIME)


class Away:
    """Tells whether the window was out of sight for long."""

    def __init__(self, clock=boot_seconds):
        self._clock = clock
        self._since = None

    def update(self, active):
        """The window can be seen (`active`) or not. True when it is seen
        again after more than AWAY_SECONDS."""
        if not active:
            if self._since is None:
                self._since = self._clock()
            return False
        since, self._since = self._since, None
        return since is not None and self._clock() - since > AWAY_SECONDS
