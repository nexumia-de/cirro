"""Pins sit above their point (issue #93)."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
pytest.importorskip("gi.repository.Shumate")
from gi.repository import GLib, Gtk, Shumate  # noqa: E402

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


def test_a_pin_below_the_selected_one_takes_its_taps(tmp_path):
    """The selected pin is on top, its empty lower half over the neighbour."""
    if not Gtk.init_check():
        pytest.skip("no display")
    store = PlaceStore(tmp_path / "places.json", read_only=True)
    munich, south = store.add(48.14, 11.58), store.add(47.94, 11.58)
    simple_map = Shumate.SimpleMap()
    viewport = simple_map.get_viewport()
    registry = Shumate.MapSourceRegistry.new_with_defaults()
    viewport.set_reference_map_source(registry.get_by_id(Shumate.MAP_SOURCE_OSM_MAPNIK))
    layer = PinLayer(viewport, store)
    simple_map.add_overlay_layer(layer)
    simple_map.get_map().center_on(48.14, 11.58)
    viewport.set_zoom_level(7.5)
    layer.select(munich.id)
    window = Gtk.Window(child=simple_map, default_width=360, default_height=500)
    window.present()

    def button(place):
        marker = layer.get_first_child()
        while marker.get_latitude() != pytest.approx(place.latitude):
            marker = marker.get_next_sibling()
        return marker.get_child()

    def tapped(place):
        """The button hit in the middle of the place's pin."""
        _, box = button(place).compute_bounds(simple_map)
        x, y = box.get_x() + box.get_width() / 2, box.get_y() + box.get_height() / 2
        hit = simple_map.pick(x, y, Gtk.PickFlags.DEFAULT)
        return hit if isinstance(hit, Gtk.Button) else hit.get_ancestor(Gtk.Button)

    try:
        end = GLib.get_monotonic_time() + 5_000_000
        while tapped(munich) is None and GLib.get_monotonic_time() < end:
            GLib.MainContext.default().iteration(False)
        assert tapped(munich) is button(munich)
        assert tapped(south) is button(south)
    finally:
        window.destroy()
