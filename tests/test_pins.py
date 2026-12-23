"""Pins sit above their point (issue #93)."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
pytest.importorskip("gi.repository.Shumate")
from gi.repository import Gtk, Shumate  # noqa: E402

from cirro.pins import PIN_SIZE, PinLayer, raise_pin  # noqa: E402
from cirro.places import PlaceStore  # noqa: E402


def test_raised_pin_has_its_lower_edge_on_the_point():
    if not Gtk.init_check():
        pytest.skip("no display")
    button = raise_pin(Gtk.Button(icon_name="mark-location-symbolic"))
    button.set_size_request(PIN_SIZE, PIN_SIZE)
    # The marker layer centres the marker, which is as high as the pin
    # plus its margin: the middle of the marker is the pin's lower edge.
    _, height, _, _ = button.measure(Gtk.Orientation.VERTICAL, -1)
    assert button.get_margin_bottom() == PIN_SIZE
    assert height == 2 * PIN_SIZE


def test_the_selected_pin_is_on_top(tmp_path):
    """Neighbouring pins overlap in the region view (issue #153)."""
    if not Gtk.init_check():
        pytest.skip("no display")
    store = PlaceStore(tmp_path / "places.json", read_only=True)
    places = [store.add(48.7 + i / 10, 9.2) for i in range(3)]
    layer = PinLayer(Shumate.Viewport(), store)
    for place in places:
        layer.select(place.id)
        pins = []
        marker = layer.get_first_child()
        while marker:
            if marker.get_visible():
                pins.append((marker.get_latitude(), marker.get_child()))
            marker = marker.get_next_sibling()
        # The last child is drawn last.
        assert len(pins) == 3
        assert pins[-1][0] == pytest.approx(place.latitude)
        assert [pin.has_css_class("suggested-action") for _, pin in pins] == [False, False, True]
