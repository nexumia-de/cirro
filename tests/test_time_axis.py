"""Shared time axis of the nowcast chart and the time bar: the pure
mapping, and the time bar's axis against where GTK draws the slider."""

from datetime import UTC, datetime, timedelta

import pytest

from cirro.time_axis import Axis, between, track

T0 = datetime(2026, 10, 26, 19, 40, tzinfo=UTC)


def minutes(n):
    return T0 + timedelta(minutes=n)


def test_axis_maps_times_linearly():
    axis = Axis(minutes(-60), minutes(120), 50.0, 230.0)
    assert axis.x(minutes(-60)) == 50
    assert axis.x(T0) == 110
    assert axis.x(minutes(120)) == 230
    assert axis.x(minutes(2.5)) == pytest.approx(112.5)
    assert axis.slot(5) == pytest.approx(5.0)
    assert axis.covers(T0) and axis.covers(minutes(120))
    assert not axis.covers(minutes(125)) and not axis.covers(minutes(-65))


def test_track_keeps_the_slider_inside_the_trough():
    assert track(10, 300, 4) == (12, 308)
    assert track(0, 300, 0) == (0, 300)


def test_between():
    assert between(T0, minutes(5), 0.5) == minutes(2.5)
    assert between(T0, minutes(5), 0) == T0


def frames(step=5):
    from cirro.frames import Entry

    return [
        Entry("x", T0 if m > 0 else minutes(m), minutes(m), m > 0, b"")
        for m in range(-60, 121, step)
    ]


@pytest.fixture
def widgets():
    """A time bar below a chart-like widget with other margins, laid
    out in a window."""
    pytest.importorskip("h5py")
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk

    if not Gtk.init_check():
        pytest.skip("no display")
    from cirro.timebar import TimeBar

    timebar = TimeBar()
    above = Gtk.Box(margin_start=12, margin_end=12, height_request=10)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.append(above)
    box.append(timebar)
    window = Gtk.Window(child=box, default_width=360, default_height=120)
    window.present()

    def settle():
        context = GLib.MainContext.default()
        deadline = GLib.get_monotonic_time() + 200_000
        while GLib.get_monotonic_time() < deadline:
            context.iteration(False)

    yield timebar, above, settle
    window.destroy()


def slider_centre(timebar, widget):
    from gi.repository import Graphene

    start, end = timebar._scale.get_slider_range()
    ok, point = timebar._scale.compute_point(widget, Graphene.Point().init((start + end) / 2, 0))
    assert ok
    return point.x


def test_timebar_axis_is_where_the_slider_is(widgets):
    timebar, above, settle = widgets
    assert timebar.axis(above) is None and timebar.selected_time is None
    entries = frames()
    timebar.set_frames(entries, T0)
    settle()
    axis = timebar.axis(above)
    assert (axis.start, axis.end) == (minutes(-60), minutes(120))
    assert 12 < axis.x0 < axis.x1 < above.get_width()
    for index in (0, 12, 20, len(entries) - 1):
        timebar.step(index - timebar.index)
        settle()
        assert timebar.selected_time == entries[index].valid_time
        assert axis.x(timebar.selected_time) == pytest.approx(slider_centre(timebar, above), abs=1)


def test_timebar_selected_time_between_frames(widgets):
    timebar, _, settle = widgets
    timebar.set_frames(frames(), T0)
    timebar._position = 12.5
    assert timebar.selected_time == minutes(2.5)
    # Holding the last frame at the end of playback.
    timebar._position = 38.0
    assert timebar.selected_time == minutes(120)


def test_timebar_has_no_axis_for_daily_and_timeless_layers(widgets):
    timebar, above, settle = widgets
    timebar.set_frames(frames(60), T0, daily=True)
    settle()
    assert timebar.axis(above) is None
    timebar.set_frames(frames(), T0)
    settle()
    assert timebar.axis(above) is not None
    timebar.set_timeless("No time steps")
    assert timebar.axis(above) is None and timebar.selected_time is None
