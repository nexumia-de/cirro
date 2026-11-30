"""Shared time axis of the nowcast chart and the time bar: where a time
is drawn (docs/nowcast.md, Chart). No GTK."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Axis:
    """`start` is drawn at `x0` and `end` at `x1` (px); for the time
    bar these are the slider's centre on its first and last frame."""

    start: datetime
    end: datetime
    x0: float
    x1: float

    def x(self, time):
        span = (self.end - self.start).total_seconds()
        return self.x0 + (time - self.start).total_seconds() / span * (self.x1 - self.x0)

    def slot(self, step_minutes):
        """Width of one step of `step_minutes`."""
        return (self.x1 - self.x0) * step_minutes * 60 / (self.end - self.start).total_seconds()

    def covers(self, time):
        return self.start <= time <= self.end


def track(left, width, slider):
    """(x0, x1) of a slider's centre at its lowest and highest value in
    a trough at `left` of `width` px: GtkRange keeps the slider's
    `slider` px (its measured width, which can be smaller than the
    drawn knob) inside the trough."""
    return left + slider / 2, left + width - slider / 2


def between(start, end, fraction):
    """The time `fraction` (0 … 1) of the way from `start` to `end`."""
    return start + (end - start) * fraction
