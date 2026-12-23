"""Places list: the rows' menus and the hint of the empty list (issue #93)."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
pytest.importorskip("gi.repository.Shumate")
from gi.repository import Adw, Gio, Gtk  # noqa: E402

from cirro.places import PlaceStore  # noqa: E402
from cirro.places_view import PlacesView  # noqa: E402
from tests.widgets import descendants  # noqa: E402


@pytest.fixture
def store(tmp_path):
    if not Gtk.init_check():
        pytest.skip("no display")
    Adw.init()
    return PlaceStore(tmp_path / "places.json")


def menus(view):
    """Menu labels per row title."""
    result = {}
    for row in view._rows():
        model = descendants(row, Gtk.MenuButton)[0].get_menu_model()
        result[row.get_title()] = [
            model.get_item_attribute_value(i, Gio.MENU_ATTRIBUTE_LABEL, None).unpack()
            for i in range(model.get_n_items())
        ]
    return result


def test_default_place_is_not_offered_as_default(store):
    kassel = store.add(51.31, 9.48, default_name="Kassel")
    view = PlacesView(store)
    assert "Set as _Default" not in menus(view)["My Location"]
    assert "Set as _Default" in menus(view)["Kassel"]
    # The rows follow a new default place.
    store.default = kassel
    assert "Set as _Default" in menus(view)["My Location"]
    assert "Set as _Default" not in menus(view)["Kassel"]


def test_hint_only_while_no_place_is_saved(store):
    view = PlacesView(store)
    assert view._hint.get_visible()
    place = store.add(51.31, 9.48, default_name="Kassel")
    assert not view._hint.get_visible()
    store.remove(place)
    assert view._hint.get_visible()


def test_the_own_row_without_a_position_says_what_a_tap_does(store):
    view = PlacesView(store)
    (own,) = view._rows()
    assert own.get_subtitle() == "Tap to find your location"
    # With a choice of places the default one is marked again.
    store.add(51.31, 9.48, default_name="Kassel")
    own, _ = view._rows()
    assert own.get_subtitle() == "Tap to find your location · Default place"
    store.update_own(50.1, 8.7)
    own, _ = view._rows()
    assert "Tap to find" not in own.get_subtitle()
