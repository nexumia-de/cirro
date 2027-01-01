"""Labels and playback timing of the time bar."""

from datetime import timedelta

import pytest

pytest.importorskip("h5py")
gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402
from test_frames import T0  # noqa: E402

from cirro.frames import Entry  # noqa: E402
from cirro.playback import (  # noqa: E402
    END_PAUSE_FRAMES,
    MAX_TICK_SECONDS,
    STEP_SECONDS,
    advance,
    blend,
    due,
    step_frames,
)
from cirro.time_text import describe  # noqa: E402


def entry(minutes, forecast):
    valid = T0 + timedelta(minutes=minutes)
    return Entry("x", T0 if forecast else valid, valid, forecast, b"")


@pytest.mark.parametrize(
    "minutes, forecast, text",
    [
        (-35, False, "35 min ago"),
        (0, False, "Now"),
        (40, True, "Forecast +40 min"),
        (60, True, "Forecast +1 h"),
        (-120, False, "2 h ago"),
        (90, True, "Forecast +90 min"),
    ],
)
def test_describe(minutes, forecast, text):
    assert describe(entry(minutes, forecast), T0) == text


def all_ready(index):
    return True


def test_advance_moves_fractionally():
    assert advance(2.0, 0.25, 10, all_ready) == pytest.approx(2.25)
    assert advance(2.9, 0.25, 10, all_ready) == pytest.approx(3.15)


def test_advance_waits_for_next_frame():
    # Fading 4 → 5 needs frame 5: wait on frame 4 itself.
    ready = lambda i: i != 5  # noqa: E731
    assert advance(3.8, 0.5, 10, ready) == 4.0
    assert advance(4.0, 0.5, 10, ready) == 4.0
    # A large step does not skip a missing frame either.
    assert advance(1.0, 6.0, 10, ready) == 4.0


def test_advance_never_moves_back():
    # Frame 3 got evicted while fading 2 → 3: hold the position.
    assert advance(2.5, 0.1, 10, lambda i: i != 3) == 2.5


def test_advance_holds_the_last_frame_then_loops():
    last = 9
    held = advance(last + 0.0, 1.0, 10, lambda i: i <= last)
    assert last < held < last + END_PAUSE_FRAMES
    assert blend(held, 10) == (last, 0.0)
    assert advance(last + END_PAUSE_FRAMES - 0.1, 0.2, 10, all_ready) == 0.0


@pytest.mark.parametrize(
    "position, index, fraction",
    [
        (0.0, 0, 0.0),
        (3.25, 3, 0.25),
        (8.5, 8, 0.5),
        (9.0, 9, 0.0),
        (10.5, 9, 0.0),
    ],
)
def test_blend(position, index, fraction):
    got = blend(position, 10)
    assert got[0] == index
    assert got[1] == pytest.approx(fraction)


def test_step_frames():
    # At 60 Hz and normal speed one step takes STEP_SECONDS * 60 ticks.
    assert step_frames(1 / 60, 1.0) * 60 * STEP_SECONDS == pytest.approx(1.0)
    assert step_frames(1 / 60, 2.0) == pytest.approx(2 * step_frames(1 / 60, 1.0))
    # A stall does not jump ahead.
    assert step_frames(5.0, 1.0) == step_frames(MAX_TICK_SECONDS, 1.0)


@pytest.mark.parametrize("hz, every", [(60, 2), (120, 4), (30, 1)])
def test_due_caps_updates_at_30_per_second(hz, every):
    tick_us = 1e6 / hz
    assert not due(tick_us * (every - 1)) or every == 1
    assert due(tick_us * every)


@pytest.mark.parametrize(
    "minutes, forecast, text",
    [
        (300, True, "Forecast +5 h"),
        (-600, False, "10 h ago"),
        (4 * 1440, True, "Forecast +4 days"),
    ],
)
def test_describe_long_ranges(minutes, forecast, text):
    assert describe(entry(minutes, forecast), T0) == text


@pytest.mark.parametrize(
    "days, forecast, text",
    [
        (0, False, "Today"),
        (1, True, "Forecast, tomorrow"),
        (2, True, "Forecast, in 2 days"),
        (-1, False, "Yesterday"),
        (-3, False, "3 days ago"),
    ],
)
def test_describe_daily(days, forecast, text):
    assert describe(entry(days * 1440, forecast), T0, daily=True) == text


def test_when_shows_the_weekday_on_other_days():
    from cirro.time_text import clock, day, when

    assert when(T0, T0) == clock(T0)
    later = T0 + timedelta(days=2)
    assert when(later, T0) != clock(later) and when(later, T0).endswith(clock(later))
    assert when(later, T0, daily=True) == day(later)


def test_when_adds_the_day_of_the_month_a_week_away():
    from cirro.time_text import clock, local_time, when

    week = T0 + timedelta(days=7)
    assert when(week, T0) == f"{local_time(week).format('%a %-d')} {clock(week)}"
    near = T0 + timedelta(days=5)
    assert when(near, T0) == f"{local_time(near).format('%a')} {clock(near)}"


def _labels(bar):
    return bar._time.get_label(), bar._kind.get_label()


def test_layer_steps_are_labelled_from_the_clock():
    """A layer's analysis step is not "today": a step on another day
    gets its weekday, measured from the clock (2026-12-17)."""
    from cirro.time_text import clock, local_time
    from cirro.timebar import TimeBar

    if not Gtk.init_check():
        pytest.skip("no display")
    bar = TimeBar()
    now = T0 + timedelta(days=1)
    steps = [Entry("x", T0, T0 + timedelta(hours=h), h > 0, b"") for h in (0, 1)]
    bar.set_frames(steps, T0, now=now)
    assert _labels(bar) == (f"{local_time(T0).format('%a')} {clock(T0)}", "Now")


def test_only_future_steps_start_at_their_distance_from_now():
    """No "Forecast +0 min" when every step is in the future."""
    from cirro.timebar import TimeBar

    if not Gtk.init_check():
        pytest.skip("no display")
    bar = TimeBar()
    first = T0 + timedelta(hours=5)
    steps = [Entry("x", T0, first + timedelta(hours=6 * h), True, b"") for h in (0, 1)]
    bar.set_frames(steps, None, now=T0 - timedelta(minutes=5))
    assert bar.index == 0
    assert bar._scale.get_fill_level() == 0
    assert _labels(bar)[1] == "Forecast +5 h"


def test_updated_has_the_weekday_when_not_today():
    from cirro.time_text import clock, day, local_time, updated

    assert updated(T0, T0) == f"Updated {clock(T0)}"
    earlier = T0 - timedelta(days=2)
    assert updated(earlier, T0) == f"Updated {local_time(earlier).format('%a')} {clock(earlier)}"
    assert updated(earlier, T0, daily=True) == f"Updated {day(earlier)}"


def test_marks():
    from cirro.time_text import mark

    hourly = [entry(60 * h, True) for h in range(30)]
    marked = [i for i, e in enumerate(hourly) if mark(e, hourly[i - 1] if i else None, 60)]
    assert len(marked) in (1, 2)  # local midnight within 30 h
    assert not mark(entry(0, False), None, 1440)


def test_fps_override():
    from cirro.playback import fps_override

    assert fps_override({}) is None
    assert fps_override({"CIRRO_FPS": "20"}) == 20
    assert fps_override({"CIRRO_FPS": "0"}) is None
    assert fps_override({"CIRRO_FPS": "fast"}) is None
