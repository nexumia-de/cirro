"""The way back to "Now" on the time bar (issue #149)."""

from datetime import UTC, datetime, timedelta

import pytest

from cirro.back_to_now import AWAY_SECONDS, Away, now_index, snap

T0 = datetime(2026, 10, 26, 19, 40, tzinfo=UTC)
NOW = 12  # index of T0 in frames()


def minutes(n):
    return T0 + timedelta(minutes=n)


def test_now_index():
    times = [minutes(m) for m in (-5, 0, 5)]
    assert now_index(times, T0) == 1
    assert now_index(times, None) is None
    assert now_index(times, T0, daily=True) is None
    assert now_index([], None) is None


@pytest.mark.parametrize(
    "index, step_px, selected",
    [
        (NOW, 6, NOW),
        # The radar at 360 px: one step.
        (NOW + 1, 6, NOW),
        (NOW - 1, 6, NOW),
        (NOW + 2, 6, NOW + 2),
        # A short slider (next to the map in landscape): two.
        (NOW + 2, 4, NOW),
        # Many narrow steps: never more than two.
        (NOW + 3, 1, NOW + 3),
        # Wide steps are hit on purpose.
        (NOW + 1, 12, NOW + 1),
    ],
)
def test_snap(index, step_px, selected):
    assert snap(index, NOW, step_px) == selected


def test_no_snap_without_now():
    assert snap(1, None, 1) == 1


def test_away():
    time = [0.0]
    away = Away(lambda: time[0])
    assert not away.update(True)  # the first time the window shows
    away.update(False)
    time[0] += AWAY_SECONDS
    assert not away.update(True)
    away.update(False)
    time[0] += AWAY_SECONDS
    away.update(False)  # hidden, then suspended: still the same absence
    time[0] += 1
    assert away.update(True)
    assert not away.update(True)


# The widget


def frames():
    from cirro.frames import Entry

    return [
        Entry("x", T0 if m > 0 else minutes(m), minutes(m), m > 0, b"") for m in range(-60, 121, 5)
    ]


@pytest.fixture
def bar():
    pytest.importorskip("h5py")
    gi = pytest.importorskip("gi")
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk

    if not Gtk.init_check():
        pytest.skip("no display")
    from cirro.timebar import TimeBar

    bar = TimeBar()
    window = Gtk.Window(child=bar, default_width=360, default_height=120)
    window.present()
    yield bar
    bar.set_playing(False)
    window.destroy()


def test_button_selects_now_from_any_step(bar):
    bar.set_frames(frames(), T0)
    assert bar.index == NOW
    assert not bar._to_now.get_visible()
    selected = []
    bar.connect("selected", lambda _, index: selected.append(index))
    for index in range(len(frames())):
        bar.step(index - bar.index)
        assert bar._to_now.get_visible() == (index != NOW)
        bar._to_now.emit("clicked")
        assert bar.index == NOW
        assert bar.selected_time == T0
        assert not bar._to_now.get_visible()
        assert index == NOW or selected[-1] == NOW


@pytest.mark.parametrize("position", [NOW + 0.4, NOW + 0.6, 20.5])
def test_button_pauses_playback(bar, position):
    from gi.repository import GObject

    bar.set_frames(frames(), T0)
    bar.set_playing(True)
    assert bar._to_now.get_visible()  # also while playback passes "Now"
    # As a playback tick moves it.
    bar._position = position
    with GObject.signal_handler_block(bar._adjustment, bar._changed):
        bar._adjustment.set_value(position)
    bar._to_now.emit("clicked")
    assert not bar.playing
    assert bar.selected_time == T0
    assert not bar._to_now.get_visible()


def test_only_the_end_of_a_drag_snaps(bar):
    """Not a real pointer: the handler with a given event type."""
    from types import SimpleNamespace

    from gi.repository import Gdk, GLib

    def event(kind):
        current = SimpleNamespace(get_event_type=lambda: kind)
        bar._on_scale_event(SimpleNamespace(get_current_event=lambda: current), None)

    bar.set_frames(frames(), T0)
    deadline = GLib.get_monotonic_time() + 2_000_000
    while not bar._scale.get_width() and GLib.get_monotonic_time() < deadline:
        GLib.MainContext.default().iteration(False)
    for released in (Gdk.EventType.BUTTON_RELEASE, Gdk.EventType.TOUCH_END):
        bar.step(1)
        event(Gdk.EventType.MOTION_NOTIFY)
        assert bar.index == NOW + 1
        event(released)
        assert bar.index == NOW
    bar.step(4)
    event(Gdk.EventType.TOUCH_END)
    assert bar.index == NOW + 4


def test_no_button_without_a_now_step(bar):
    bar.set_empty()
    assert not bar._to_now.get_visible()
    bar.set_frames(frames(), T0)
    bar.step(5)
    assert bar._to_now.get_visible()
    bar.set_timeless("Climate")
    assert not bar._to_now.get_visible()
    # Daily maps, and layers with only future steps.
    for t0, daily in ((T0, True), (None, False)):
        bar.set_frames(frames(), t0, daily=daily, now=T0)
        bar.step(5)
        index = bar.index
        assert not bar._to_now.get_visible()
        bar.show_now()
        assert bar.index == index


def test_new_frames_update_the_button(bar):
    bar.set_frames(frames(), T0)
    bar.step(1)
    # The next analysis is the chosen time: that is "Now".
    bar.set_frames(frames(), minutes(5))
    assert not bar._to_now.get_visible()


def test_no_button_when_the_frames_go_away(bar):
    """A place whose radar has no frames yet: `set_frames` without any."""
    bar.set_frames(frames(), T0)
    bar.step(5)
    bar.set_frames([], None)
    assert not bar._to_now.get_visible()


def test_a_layer_returns_to_the_step_of_the_clock(bar):
    """`LayerControl.catch_up` with a real time bar: hourly steps read at
    T0, seen again three hours later."""
    from types import SimpleNamespace

    from gi.repository import Gtk

    from cirro.layers.control import LayerControl
    from cirro.layers.manager import Step

    clock = [0]
    asked = []

    def steps():
        hours = [Step(minutes(60 * h), h > clock[0]) for h in range(-3, 13)]
        return hours, minutes(60 * clock[0])

    control = LayerControl.__new__(LayerControl)
    control.manager = SimpleNamespace(
        radar=False, daily=False, steps=steps, refresh_soon=lambda: asked.append(True)
    )
    control._timebar = bar
    control._radar_legend = Gtk.Box()
    control._on_changed(control.manager)
    bar.step(5)
    clock[0] = 3
    control.catch_up()
    assert bar.selected_time == minutes(5 * 60)  # only `show_now` moves it
    bar.show_now()
    assert bar.selected_time == minutes(3 * 60)
    assert asked == [True]


def test_window_returns_to_now_after_a_long_absence(bar):
    """`Window._update_active` with a real time bar and a set clock."""
    from types import SimpleNamespace

    pytest.importorskip("phosh_toolkit")
    from cirro.window import Window

    time = [0.0]
    seen = [True]
    refreshed = []
    layers_active = []
    window = SimpleNamespace(
        timebar=bar,
        layers=SimpleNamespace(catch_up=lambda: None, set_active=layers_active.append),
        _away=Away(lambda: time[0]),
        get_mapped=lambda: True,
        get_property=lambda name: not seen[0],
        source=SimpleNamespace(set_active=lambda active: None),
        warnings=SimpleNamespace(hold=lambda who, active: None),
        own_location=SimpleNamespace(set_active=lambda active: None),
        details=SimpleNamespace(refresh=lambda: refreshed.append(1)),
    )

    def look_away(seconds):
        for visible in (False, True):
            seen[0] = visible
            Window._update_active(window)
            time[0] += seconds

    bar.set_frames(frames(), T0)
    bar.step(8)
    look_away(60)
    assert bar.index == NOW + 8
    look_away(AWAY_SECONDS + 1)
    assert bar.index == NOW
    assert len(refreshed) == 2  # the wind, each time the window is back
    # The map layers let go of their images out of sight (issue #187).
    assert layers_active == [False, True] * 2
