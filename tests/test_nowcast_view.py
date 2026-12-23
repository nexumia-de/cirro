"""Nowcast row: what it offers without a place, for an unsaved point and
while a place is chosen on the map (issue #93), and when it shows its
chart (issue #148)."""

import math
from datetime import UTC, datetime, timedelta

import pytest

pytest.importorskip("h5py")
gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from cirro import nowcast  # noqa: E402
from cirro.nowcast_view import NO_DATA_YET, NO_PLACE, TOUCH_HEIGHT, NowcastView  # noqa: E402
from tests.widgets import descendants  # noqa: E402

KASSEL = (51.31, 9.48)
T0 = datetime(2026, 12, 23, 6, 0, tzinfo=UTC)


def series(rates=None, otherwise=0.0):
    """The 37 values of a timeline; `rates` maps minutes to mm/h."""
    return [
        nowcast.Value(T0 + timedelta(minutes=m), m, m > 0, (rates or {}).get(m, otherwise))
        for m in range(-60, 121, 5)
    ]


@pytest.fixture
def view():
    if not Gtk.init_check():
        pytest.skip("no display")
    return NowcastView()


def test_without_a_place_it_has_no_buttons(view):
    # The map's own buttons are the way to a place (issue #119).
    assert view._sentence.get_label() == NO_PLACE
    assert descendants(view, Gtk.Button) == [view._add]
    assert not view._add.get_visible()


def test_a_place_leaves_no_buttons(view):
    view.set_place(KASSEL, "My location")
    assert descendants(view, Gtk.Button) == [view._add]
    assert not view._add.get_visible()
    # No frames yet: the hint does not stay.
    assert view._sentence.get_label() == NO_DATA_YET


def test_an_unsaved_point_gets_a_visible_add_button(view):
    view.set_place(KASSEL, "Not saved", unsaved=True)
    assert view._add.get_visible()
    assert view._add.get_action_name() == "win.add-place"
    view.set_place(KASSEL, "", unsaved=False)
    assert not view._add.get_visible()


def test_a_hint_replaces_the_nowcast(view):
    view.set_place(KASSEL, "My location")
    view.set_place(None, hint="Pan the map to the new place")
    assert view._sentence.get_label() == "Pan the map to the new place"
    assert not view._chart_box.get_visible()
    assert not view._add.get_visible()
    # Back at the place, the hint goes.
    view.set_place(KASSEL, "My location")
    assert view._sentence.get_label() == NO_DATA_YET


def test_the_add_button_is_a_touch_target(view):
    # A hidden widget measures 0.
    view._add.set_visible(True)
    _, height, _, _ = view._add.measure(Gtk.Orientation.VERTICAL, -1)
    assert height >= TOUCH_HEIGHT == 44


@pytest.mark.parametrize(
    "values, shown",
    [
        (series(), False),
        (series({35: 0.09}), False),  # below the lowest class: no bar
        (series(otherwise=math.nan), False),
        (series({120: 0.1}), True),
        (series({-60: 0.1}), True),  # only in the past hour
    ],
)
def test_the_chart_is_shown_only_with_rain(view, values, shown):
    view.set_place(KASSEL)
    view._show(view._generation, values)
    assert view._chart_box.get_visible() == shown
    assert view._sentence.get_label() == (nowcast.summary(values) or "No radar data for this place")


def test_only_a_new_series_shows_or_hides_the_chart(view):
    """Scrubbing and playing move the cursor; the map keeps its size."""
    view.set_place(KASSEL)
    for values, shown in ((series({60: 2.0}), True), (series(), False)):
        view._show(view._generation, values)
        for value in values:
            view.chart.set_selected(value.valid_time)
            assert view._chart_box.get_visible() == shown


def test_the_chart_reports_that_it_comes_and_goes(view):
    """The window has the layer images fetched for the new map height."""
    window = Gtk.Window(child=view)
    window.present()
    events = []
    for signal in ("map", "unmap"):
        view.chart.connect(signal, lambda _, name: events.append(name), signal)
    try:
        view.set_place(KASSEL)
        for values in (series({60: 2.0}), series({30: 1.0}), series()):
            view._show(view._generation, values)
        assert events == ["map", "unmap"]
    finally:
        window.destroy()


def test_failed_loading_is_not_waiting(view):
    """The sentence agrees with the banner and the time bar (issue #151)."""
    view.set_place(KASSEL)
    view.set_failed(True)
    assert view._sentence.get_label() == "No radar data"
    view.set_failed(False)
    assert view._sentence.get_label() == NO_DATA_YET
    # Without a place the hint stays.
    view.set_place(None)
    view.set_failed(True)
    assert view._sentence.get_label() == NO_PLACE


def test_a_source_without_frames_ends_the_old_sentence(view):
    view.set_place(KASSEL)
    view._show(view._generation, series({60: 2.0}))
    view.set_frames([], None)
    assert view._sentence.get_label() == NO_DATA_YET
    assert not view._chart_box.get_visible()
