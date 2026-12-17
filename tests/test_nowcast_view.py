"""Nowcast row: what it offers without a place, for an unsaved point and
while a place is chosen on the map (issue #93)."""

import pytest

pytest.importorskip("h5py")
gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from cirro.nowcast_view import NO_DATA_YET, NO_PLACE, TOUCH_HEIGHT, NowcastView  # noqa: E402
from tests.widgets import descendants  # noqa: E402

KASSEL = (51.31, 9.48)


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
