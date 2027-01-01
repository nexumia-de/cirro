"""The map with what lies on it: the pin for choosing a place and the
column of buttons (docs/radar-architecture.md, "Layout").

How high the map is depends on more than the window: the banner, the
chart, the warnings and a layer's legend take their share. So the bin
decides by the map's own height what has room at its right edge: the
zoom buttons at the top and Search and Show My Location at the bottom
must not lie on top of each other (issue #151). Pinching and scrolling
still zoom.
"""

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402

from cirro.map_buttons import TOUCH_SIZE  # noqa: E402

GAP = 6
# The buttons sit this far above the lower edge of the map: the height of
# the shortest attribution, three lines at 360 px. A longer one (DMI's
# radar, credits of map layers) must not run under them either, so the
# attribution ends left of the buttons and wraps there.
ATTRIBUTION_HEIGHT = 52
# What the buttons take of the map's width: as a column, as a row.
COLUMN_WIDTH = TOUCH_SIZE + 2 * GAP
ROW_WIDTH = 2 * TOUCH_SIZE + 3 * GAP
# libshumate's two zoom buttons with their margin; measured with
# libshumate 1.2, tests/test_map_area.py checks it.
ZOOM_HEIGHT = 89
# The map's own buttons above the attribution: as a column, as a row.
COLUMN_HEIGHT = 2 * TOUCH_SIZE + GAP + ATTRIBUTION_HEIGHT
ROW_HEIGHT = TOUCH_SIZE + ATTRIBUTION_HEIGHT
# Below these heights: no zoom buttons; Search and Show My Location side
# by side; neither of them (the smallest window with warnings; Search is
# in the list's Add Place menu as well).
ZOOM_MIN_HEIGHT = ZOOM_HEIGHT + GAP + COLUMN_HEIGHT
COLUMN_MIN_HEIGHT = COLUMN_HEIGHT + GAP
# The map gives way to the time bar down to this height.
MIN_HEIGHT = ATTRIBUTION_HEIGHT


class MapArea(Adw.BreakpointBin):
    """`simple_map` (Shumate.SimpleMap) below `crosshair` and `buttons`
    (`MapButtons`)."""

    def __init__(self, simple_map, crosshair, buttons):
        overlay = Gtk.Overlay(child=simple_map)
        overlay.add_overlay(crosshair)
        # Hidden through a parent: the window hides the buttons itself
        # while a place is chosen on the map. The margins are the parent's
        # own: around the buttons they would be part of it and keep
        # touches from the map.
        corner = Adw.Bin(
            child=buttons,
            halign=Gtk.Align.END,
            valign=Gtk.Align.END,
            margin_end=GAP,
            margin_bottom=ATTRIBUTION_HEIGHT,
        )
        overlay.add_overlay(corner)
        super().__init__(child=overlay, width_request=1, height_request=MIN_HEIGHT)
        note = simple_map.get_license()
        note.set_margin_end(COLUMN_WIDTH)
        no_zoom = (simple_map, "show-zoom-buttons", False)
        row = (buttons, "orientation", Gtk.Orientation.HORIZONTAL)
        beside_row = (note, "margin-end", ROW_WIDTH)
        no_buttons = (corner, "visible", False)
        whole_width = (note, "margin-end", 0)
        # The last matching one applies.
        for height, setters in (
            (ZOOM_MIN_HEIGHT, (no_zoom,)),
            (COLUMN_MIN_HEIGHT, (no_zoom, row, beside_row)),
            (ROW_HEIGHT, (no_zoom, row, no_buttons, whole_width)),
        ):
            point = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(f"max-height: {height - 1}px"))
            for widget, name, value in setters:
                point.add_setter(widget, name, value)
            self.add_breakpoint(point)
