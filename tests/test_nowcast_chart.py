"""Nowcast chart: what it draws on the time bar's axis and on its own."""

from datetime import UTC, datetime, timedelta

import pytest

pytest.importorskip("h5py")
gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402

from cirro import nowcast  # noqa: E402
from cirro.nowcast_view import NowcastChart  # noqa: E402
from cirro.time_axis import Axis  # noqa: E402

T0 = datetime(2026, 10, 26, 19, 40, tzinfo=UTC)
VALUES = [
    nowcast.Value(T0 + timedelta(minutes=m), m, m > 0, 2.0 if m == 60 else 0.0)
    for m in range(-60, 121, 5)
]
AXIS = Axis(VALUES[0].valid_time, VALUES[-1].valid_time, 60.0, 240.0)


@pytest.fixture
def chart():
    if not Gtk.init_check():
        pytest.skip("no display")
    chart = NowcastChart()
    window = Gtk.Window(child=chart, default_width=336, default_height=72)
    window.present()
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + 200_000
    while GLib.get_monotonic_time() < deadline:
        context.iteration(False)
    yield chart
    window.destroy()


def rects(chart):
    """(x, width, height) of every colour rectangle the chart draws."""
    snapshot = Gtk.Snapshot()
    NowcastChart.do_snapshot(chart, snapshot)
    node = snapshot.to_node()
    found = []

    def walk(node):
        if node is None:
            return
        name = type(node).__name__
        if name == "ColorNode":
            bounds = node.get_bounds()
            found.append((bounds.get_x(), bounds.get_width(), bounds.get_height()))
        elif name == "ContainerNode":
            for i in range(node.get_n_children()):
                walk(node.get_child(i))

    walk(node)
    return found


def test_draws_nothing_without_values(chart):
    assert rects(chart) == []


def test_bar_is_above_its_time_on_the_shared_axis(chart):
    chart.set_values(VALUES)
    chart.set_axis(lambda: AXIS)
    slot = AXIS.slot(5)
    bars = [(x, w) for x, w, h in rects(chart) if w == pytest.approx(slot * 0.7)]
    assert len(bars) == 1
    x, w = bars[0]
    assert x + w / 2 == pytest.approx(AXIS.x(T0 + timedelta(minutes=60)))


def test_cursor_follows_the_selected_time(chart):
    chart.set_values(VALUES)
    chart.set_axis(lambda: AXIS)
    without = rects(chart)
    chart.set_selected(T0 + timedelta(minutes=30))
    added = [r for r in rects(chart) if r not in without]
    assert [(x, w) for x, w, _ in added] == [(round(AXIS.x(T0 + timedelta(minutes=30))) - 1, 2)]
    # Outside the axis and without the time bar's axis: no cursor.
    chart.set_selected(T0 + timedelta(days=2))
    assert rects(chart) == without
    chart.set_selected(T0)
    chart.set_axis(lambda: None)
    assert all(w != 2 or h < 10 for _, w, h in rects(chart))


def test_own_axis_spans_the_widget(chart):
    chart.set_values(VALUES)
    width = chart.get_width()
    xs = [x + w for x, w, _ in rects(chart)]
    assert max(xs) == pytest.approx(width, abs=1)


def test_every_hour_has_its_tick(chart):
    # The first full hour is too close to "Now" for its label, not for its tick.
    chart.set_values(VALUES)
    chart.set_axis(lambda: AXIS)
    hours = [v for v in VALUES if v.minutes and v.valid_time.astimezone().minute == 0]
    ticks = [r for r in rects(chart) if r[1] == 1 and r[2] == 3]
    assert len(ticks) == len(hours)
