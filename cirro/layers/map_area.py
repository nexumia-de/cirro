"""The area the map shows, reported once the map has settled."""

from gi.repository import GLib
from phosh_toolkit.widgets import weakly

from cirro.layers import geometry

# Map moves settle for this long before new images are requested.
DEBOUNCE_MS = 300


class MapArea:
    def __init__(self, simple_map, settled):
        """`settled(view)`: the area (geometry.view) after a move."""
        self._map = simple_map.get_map()
        self._viewport = simple_map.get_viewport()
        self._settled = settled
        self._debounce = 0
        self._closed = False
        for prop in ("latitude", "longitude", "zoom-level", "rotation"):
            self._viewport.connect(f"notify::{prop}", weakly(self.moved))

    def close(self):
        self._closed = True
        if self._debounce:
            GLib.source_remove(self._debounce)
            self._debounce = 0

    def current(self):
        """None while the map has no size."""
        width, height = self._map.get_width(), self._map.get_height()
        if width <= 1 or height <= 1:
            return None
        return geometry.view(
            self._viewport.get_latitude(),
            self._viewport.get_longitude(),
            self._viewport.get_zoom_level(),
            width,
            height,
            self._map.get_scale_factor(),
            self._viewport.get_rotation(),
        )

    def moved(self, *_):
        """Also for a new size: GTK widgets don't notify their own."""
        if self._closed:
            return
        if self._debounce:
            GLib.source_remove(self._debounce)
        self._debounce = GLib.timeout_add(DEBOUNCE_MS, self.report)

    def report(self):
        self._debounce = 0
        view = self.current()
        if view:
            self._settled(view)
        return GLib.SOURCE_REMOVE
