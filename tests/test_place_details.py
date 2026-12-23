"""The sun and wind line under the nowcast: one line whatever it says,
the details in its popover, and a 44 px target (issue #148)."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GLib, Gtk  # noqa: E402

from cirro.layers import wfs  # noqa: E402
from cirro.place_details import PlaceDetails  # noqa: E402

ROOT = Path(__file__).parent.parent
FRANKFURT = (50.11, 8.68)
STATIONS = wfs.parse(json.loads((ROOT / "tests/data/wms/wfs-RBSN_FF.json").read_text()), "SPEED")
MEASURED = datetime(2026, 11, 7, 12, tzinfo=UTC)


@pytest.fixture
def shown():
    """(details, the sentence above, the button below) in a window as wide
    as the phone, with the app's style sheet."""
    if not Gtk.init_check():
        pytest.skip("no display")
    Adw.init()
    css = Gtk.CssProvider()
    css.load_from_path(str(ROOT / "cirro" / "style.css"))
    display = Gdk.Display.get_default()
    Gtk.StyleContext.add_provider_for_display(display, css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    details = PlaceDetails(live=False)
    above = Gtk.Label(label="No rain expected", height_request=44)
    below = Gtk.Button(label="1 warning")
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_start=12, margin_end=12)
    for widget in (above, details, below):
        box.append(widget)
    window = Gtk.Window(child=box, default_width=360, default_height=300)
    details.set_place(FRANKFURT)
    window.present()
    settle()
    yield details, above, below
    window.destroy()
    Gtk.StyleContext.remove_provider_for_display(display, css)


def settle():
    context = GLib.MainContext.default()
    deadline = GLib.get_monotonic_time() + 200_000
    while GLib.get_monotonic_time() < deadline:
        context.iteration(False)


def test_the_wind_keeps_it_one_line_and_its_details_in_the_popover(shown):
    details, _, _ = shown
    height = details.get_height()
    assert "Wind" not in details._line.get_label()
    details._loaded((STATIONS, MEASURED, datetime.now(UTC)))
    settle()
    line, words = details._line.get_label(), details._words.get_label()
    assert line.startswith("Sun ↑ ") and " · Wind " in line and "\n" not in line
    assert "km" not in line
    assert not details._line.get_layout().is_ellipsized()
    assert words.startswith("Sunrise ") and "Measured at " in words and " km away" in words
    assert details.get_height() == height <= 24


def test_a_long_line_does_not_wrap(shown):
    details, _, _ = shown
    height = details.get_height()
    details._line.set_label("Sun and wind " * 20)
    settle()
    assert details.get_height() == height


def test_the_target_is_44_px_and_leaves_the_button_below_alone(shown):
    details, above, below = shown
    root = details.get_root()

    def hit(x, y):
        widget = root.pick(x, y, Gtk.PickFlags.DEFAULT)
        return next((w for w in (details, below) if widget == w or widget.is_ancestor(w)), None)

    _, bounds = details._line.compute_bounds(root)
    x = bounds.get_x() + 10
    rows = [y for y in range(root.get_height()) if hit(x, y + 0.5) is details]
    assert len(rows) >= 44
    _, button = below.compute_bounds(root)
    assert max(rows) < button.get_y()
    assert hit(x, button.get_y() + 0.5) is below


def test_without_a_place_it_is_hidden(shown):
    details, _, _ = shown
    details.set_place(None)
    assert not details.get_visible()
