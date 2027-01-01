"""Controls within thumb reach and 44 px touch targets (issue #89)."""

from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gtk  # noqa: E402

from cirro.add_place_bar import add_place_bar  # noqa: E402
from cirro.layers.legend import LayerLegend  # noqa: E402
from cirro.layers.overlay_notes import OverlayNotes  # noqa: E402
from cirro.map_buttons import MapButtons  # noqa: E402
from cirro.places import PlaceStore  # noqa: E402
from cirro.places_view import PlacesView  # noqa: E402
from cirro.timebar import TimeBar  # noqa: E402
from cirro.warnings.view import WarningsButton  # noqa: E402
from tests.widgets import descendants  # noqa: E402

CIRRO = Path(__file__).parent.parent / "cirro"


@pytest.fixture(scope="module")
def styled():
    """The app's style sheet on the display, as main.py loads it."""
    Adw.init()
    css = Gtk.CssProvider()
    css.load_from_path(str(CIRRO / "style.css"))
    display = Gdk.Display.get_default()
    Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    yield
    Gtk.StyleContext.remove_provider_for_display(display, css)


def minimum(widget):
    return tuple(
        widget.measure(orientation, -1)[0]
        for orientation in (Gtk.Orientation.HORIZONTAL, Gtk.Orientation.VERTICAL)
    )


def test_map_buttons_are_named_touch_targets(styled):
    buttons = MapButtons()
    assert buttons.get_halign() == Gtk.Align.END
    assert buttons.get_valign() == Gtk.Align.END
    for button, label in (
        (buttons.search, "Search Places"),
        (buttons.locate, "Show My Location"),
    ):
        assert button.get_tooltip_text() == label
        assert button.has_css_class("osd")
        # Round osd buttons are the pins.
        assert not button.has_css_class("circular")
        width, height = minimum(button)
        assert width >= 44 and height >= 44


def test_map_buttons_search_and_locate():
    buttons = MapButtons()
    assert buttons.search.get_action_name() == "win.search"
    located = []
    buttons.connect("locate", lambda *_: located.append(True))
    buttons.locate.emit("clicked")
    assert located == [True]


def test_add_place_menu_opens_upwards(styled):
    button = add_place_bar().get_child()
    assert button.get_direction() == Gtk.ArrowType.UP
    assert minimum(button)[1] >= 44
    menu = button.get_menu_model()
    actions = [
        menu.get_item_attribute_value(i, "action", None).get_string()
        for i in range(menu.get_n_items())
    ]
    assert actions == [
        "win.add-place-search",
        "win.add-current-location",
        "win.add-place-on-map",
    ]


@pytest.mark.parametrize("path", ["timebar.py", "layers/control.py"])
def test_bottom_bar_buttons_use_the_touch_class(path):
    assert 'css_classes=["circular", "flat", "cirro-touch"]' in (CIRRO / path).read_text()


def test_touch_class_is_at_least_44_px(styled):
    def button(*classes):
        return Gtk.Button(icon_name="media-playback-start-symbolic", css_classes=list(classes))

    assert min(minimum(button("circular", "flat"))) < 44
    assert minimum(button("circular", "flat", "cirro-touch")) == (44, 44)


def test_back_to_now_is_a_touch_target_that_moves_nothing(styled):
    """Its row is as high without it, so the map keeps its size."""
    bar = TimeBar()
    hidden = minimum(bar)[1]
    bar._to_now.set_visible(True)
    width, height = minimum(bar._to_now)
    assert width >= 44 and height == 44
    assert minimum(bar)[1] == hidden


def test_buttons_next_to_the_shown_layers_are_touch_targets(styled):
    """Back to the radar, and off the map (issue #150)."""
    legend, notes = LayerLegend(), OverlayNotes()
    legend.set_legend(None, "Pollen · Birch", "DWD pollen index")
    notes.set_overlays([("isobars", "Isobars", "ICON-EU model")])
    for shown in (legend, notes):
        (button,) = descendants(shown, Gtk.Button)
        width, height = minimum(button)
        assert width >= 44 and height == 44


def test_the_warnings_line_is_a_touch_target(styled):
    button = WarningsButton()
    button.set_visible(True)
    assert minimum(button)[1] == 44


def test_a_places_menu_is_a_touch_target(styled, tmp_path):
    view = PlacesView(PlaceStore(tmp_path / "places.json"))
    (menu,) = descendants(view, Gtk.MenuButton)
    assert menu.get_tooltip_text() == "Place Actions"
    assert minimum(menu) == (44, 44)


def test_main_header_has_no_locate_or_search():
    window = (CIRRO / "window" / "widgets.py").read_text()
    assert "MapButtons()" in window
    assert "header.pack_start" not in window.replace("_pick_header.pack_start", "")
