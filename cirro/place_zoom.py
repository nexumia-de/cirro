"""Moves the map to a place and decides how close (docs/places.md, zoom)."""

import math

from phosh_toolkit.widgets import weakly

# The region from which rain can arrive within the 2-hour forecast:
# about 200 km across on a 360 px wide phone screen.
LOCATION_ZOOM = 7.5


class PlaceZoom:
    """Uses `LOCATION_ZOOM` until the user zooms, then the user's zoom,
    but never less than `overview`, the zoom the map starts with."""

    def __init__(self, simple_map, overview):
        self._map = simple_map.get_map()
        self._viewport = simple_map.get_viewport()
        self._overview = overview
        self._zoom = LOCATION_ZOOM
        # Where the map was left by this class; any other zoom is the user's.
        self._left_at = overview
        self._moving = False
        self._map.connect("animation-completed", weakly(self._on_completed))

    def go_to(self, latitude, longitude):
        current = self._viewport.get_zoom_level()
        # On the way to a place the zoom is nobody's choice.
        if not self._moving and not math.isclose(current, self._left_at, abs_tol=0.001):
            self._zoom = max(current, self._overview)
        # Ends an earlier move now, so that its signal is not taken for
        # the end of the new one.
        self._map.stop_go_to()
        self._moving = True
        self._map.go_to_full(latitude, longitude, self._zoom)
        # Without animations the map is there at once, without a signal.
        if math.isclose(self._viewport.get_zoom_level(), self._zoom, abs_tol=0.001):
            self._arrived()

    def _on_completed(self, shumate_map):
        # Also emitted for the zoom buttons, when a drag or a zoom stops
        # the move half way, and when the window is closed during it: then
        # the viewport may be gone.
        if self._moving and shumate_map.get_realized():
            self._arrived()

    def _arrived(self):
        self._moving = False
        self._left_at = self._viewport.get_zoom_level()
