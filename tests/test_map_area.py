"""The zoom buttons and the map's own buttons never overlap, however low
the map is (issue #151)."""

from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
gi.require_version("Shumate", "1.0")

from gi.repository import Adw, Gdk, GLib, Gtk, Shumate  # noqa: E402

from cirro import attribution, map_area  # noqa: E402
from cirro.layers import catalogue  # noqa: E402
from cirro.map_buttons import MapButtons  # noqa: E402
from tests.widgets import descendants  # noqa: E402

CSS = Path(__file__).parent.parent / "cirro" / "style.css"


def settle(ms=300):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


@pytest.fixture
def make():
    """make(height) → (map area, zoom buttons, own buttons) at 360 px."""
    Adw.init()
    css = Gtk.CssProvider()
    css.load_from_path(str(CSS))
    display = Gdk.Display.get_default()
    Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    windows = []

    def build(height):
        simple_map, buttons = Shumate.SimpleMap(), MapButtons()
        # As in the window: the note starts with the map's own two lines.
        registry = Shumate.MapSourceRegistry.new_with_defaults()
        simple_map.set_map_source(registry.get_by_id(Shumate.MAP_SOURCE_OSM_MAPNIK))
        area = map_area.MapArea(simple_map, Adw.Bin(visible=False), buttons)
        # Gives the area exactly this height.
        paned = Gtk.Paned(
            orientation=Gtk.Orientation.VERTICAL,
            start_child=area,
            end_child=Gtk.Box(),
            position=height,
        )
        window = Adw.Window(content=paned, default_width=360, default_height=600)
        windows.append(window)
        window.present()
        settle()
        assert area.get_height() == height
        return area, descendants(simple_map, Gtk.Button), [buttons.search, buttons.locate]

    yield build
    for window in windows:
        window.destroy()
    Gtk.StyleContext.remove_provider_for_display(display, css)


def bounds(widget, area):
    ok, rect = widget.compute_bounds(area)
    assert ok
    return rect


@pytest.mark.parametrize(
    "height, zoom",
    [
        (map_area.ROW_HEIGHT, False),
        (map_area.COLUMN_MIN_HEIGHT, False),
        (map_area.ZOOM_MIN_HEIGHT - 1, False),
        (map_area.ZOOM_MIN_HEIGHT, True),
        (425, True),
    ],
)
def test_nothing_overlaps(make, height, zoom):
    area, zoom_buttons, own = make(height)
    assert len(zoom_buttons) == 2
    assert [b.get_mapped() for b in zoom_buttons] == [zoom, zoom]
    if zoom:
        lowest = bounds(zoom_buttons[-1], area)
        assert lowest.get_y() + lowest.get_height() < min(bounds(b, area).get_y() for b in own)
    assert not bounds(own[0], area).intersection(bounds(own[1], area))[0]
    # The attribution stays readable.
    for button in own:
        rect = bounds(button, area)
        assert rect.get_y() >= 0
        assert rect.get_y() + rect.get_height() <= height - map_area.ATTRIBUTION_HEIGHT
        assert rect.get_width() >= 44 and rect.get_height() >= 44


def longest_note():
    """DMI's radar with every credit a DWD map layer can add."""
    credits = []
    for layer in catalogue.LAYERS:
        credits += [credit for credit in layer.credits if credit not in credits]
    return attribution.text("dmi", True, credits)


@pytest.mark.parametrize(
    "height", [map_area.ROW_HEIGHT, map_area.COLUMN_MIN_HEIGHT, map_area.ZOOM_MIN_HEIGHT, 425]
)
@pytest.mark.parametrize("note", [attribution.DWD, None])
def test_the_source_note_is_never_under_the_buttons(make, height, note):
    """The offset above the map's edge only fits the shortest note."""
    area, _, own = make(height)
    license_ = area.get_child().get_child().get_license()
    license_.set_extra_text(note or longest_note())
    settle()
    if note is None and height == 425:
        assert license_.get_height() > map_area.ATTRIBUTION_HEIGHT
    text = bounds(license_, area)
    assert all(button.get_mapped() for button in own)
    for button in own:
        assert not bounds(button, area).intersection(text)[0]
    assert text.get_x() >= 0 and text.get_width() >= 200


def test_the_source_note_has_the_whole_width_without_buttons(make):
    area, _, own = make(map_area.ROW_HEIGHT - 1)
    assert not any(button.get_mapped() for button in own)
    assert area.get_child().get_child().get_license().get_margin_end() == 0


def test_the_map_takes_touches_beside_the_buttons(make):
    area, _, own = make(425)
    simple_map = area.get_child().get_child()
    lowest = bounds(own[1], area)
    right = lowest.get_x() + lowest.get_width() + 3
    below = lowest.get_y() + lowest.get_height() + 10
    for x, y in ((right, lowest.get_y() + 10), (lowest.get_x() + 10, below)):
        assert area.pick(x, y, Gtk.PickFlags.DEFAULT).is_ancestor(simple_map)


def test_everything_is_back_on_a_higher_map(make):
    area, zoom_buttons, own = make(map_area.MIN_HEIGHT)
    area.get_parent().set_position(425)
    settle()
    assert all(button.get_mapped() for button in zoom_buttons + own)
    assert bounds(own[0], area).get_y() < bounds(own[1], area).get_y()


def test_the_lowest_map_has_no_buttons(make):
    _, zoom_buttons, own = make(map_area.MIN_HEIGHT)
    assert not any(button.get_mapped() for button in zoom_buttons + own)


def test_the_zoom_buttons_are_as_high_as_assumed(make):
    area, zoom_buttons, _ = make(425)
    rect = bounds(zoom_buttons[-1], area)
    assert rect.get_y() + rect.get_height() <= map_area.ZOOM_HEIGHT
