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
# What the column of buttons takes of the map's width. The source note
# ends left of it and wraps there, so the buttons need no offset for the
# note's height: they sit in the corner, however long the note is.
COLUMN_WIDTH = TOUCH_SIZE + 2 * GAP
# The map scale is at most this wide and has a margin: a long note ends
# before it. libshumate's own default, and not less: the bar is a label,
# never shorter than its text, and with a smaller maximum it would state
# less than its length ("100 km" on a bar of 50 px).
SCALE_MAX_WIDTH = 150
SCALE_ROOM = SCALE_MAX_WIDTH + 16
# Up to this width (sp) the map never shows the scale: the window hides it
# up to 860 sp (cirro/window/breakpoints.py), where the map has 645.
# The note's margin follows the map's own width, not the window's: when a
# wide window became narrow in one step, the map was laid out once with
# the margin of the wide window and GTK warned that it did not fit
# (issue #215).
SCALE_MAP_WIDTH = 600
# libshumate's two zoom buttons with their margin; measured with
# libshumate 1.2, tests/test_map_area.py checks it.
ZOOM_HEIGHT = 89
# The map's own buttons with the gap below them.
COLUMN_HEIGHT = 2 * TOUCH_SIZE + 2 * GAP
# Below these heights: no zoom buttons; no Search and Show My Location
# either, for the source note needs the whole width there (the smallest
# window with warnings; Search is in the list's Add Place menu as well).
ZOOM_MIN_HEIGHT = ZOOM_HEIGHT + GAP + COLUMN_HEIGHT
COLUMN_MIN_HEIGHT = COLUMN_HEIGHT + GAP
# The map gives way to the time bar down to this height: the shortest
# source note, also with text size 1.3.
MIN_HEIGHT = 52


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
            margin_bottom=GAP,
        )
        overlay.add_overlay(corner)
        super().__init__(child=overlay, width_request=1, height_request=MIN_HEIGHT)
        note = simple_map.get_license()
        note.set_margin_start(SCALE_ROOM)
        note.set_margin_end(COLUMN_WIDTH)
        no_scale_room = (note, "margin-start", 0)
        no_zoom = (simple_map, "show-zoom-buttons", False)
        no_buttons = (corner, "visible", False)
        whole_width = (note, "margin-end", 0)
        narrow = f"max-width: {SCALE_MAP_WIDTH}sp"
        low = f"max-height: {ZOOM_MIN_HEIGHT - 1}px"
        lowest = f"max-height: {COLUMN_MIN_HEIGHT - 1}px"
        # Only the last matching one applies.
        for condition, setters in (
            (narrow, (no_scale_room,)),
            (low, (no_zoom,)),
            (f"{narrow} and {low}", (no_scale_room, no_zoom)),
            (lowest, (no_zoom, no_buttons, whole_width)),
            (f"{narrow} and {lowest}", (no_scale_room, no_zoom, no_buttons, whole_width)),
        ):
            point = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(condition))
            for widget, name, value in setters:
                point.add_setter(widget, name, value)
            self.add_breakpoint(point)
