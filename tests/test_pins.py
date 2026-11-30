"""Pins sit above their point (issue #93)."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
pytest.importorskip("gi.repository.Shumate")
from gi.repository import Gtk  # noqa: E402

from cirro.pins import PIN_SIZE, raise_pin  # noqa: E402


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
