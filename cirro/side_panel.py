"""The bottom bar moves next to the map on a short window (issue #107).

On a phone in landscape (720×360) a bar under the map leaves the map a
strip of 150 px. Below `LANDSCAPE_MAX_HEIGHT` the nowcast, time bar and
legend sit to the right of the map instead. The bar is not a bottom bar
of the page's AdwToolbarView: that gives a bottom bar the height it needs
at its natural width, so at 360 px a legend or label that wraps was cut
off at the window's edge (issue #148). A breakpoint setter cannot
move a widget to another parent, so the breakpoint's `apply` and
`unapply` signals call `to_side` and `to_bar` (docs/radar-architecture.md,
"Layout").
"""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

# Below this height the bottom bar goes next to the map.
LANDSCAPE_MAX_HEIGHT = 400
# Width of the panel next to the map: the time bar and the legend still
# fit, and the map keeps 420 px at 720 px.
SIDE_WIDTH = 300


class SidePanel(Gtk.Box):
    """The map's page content: the map with the bar below it or, in
    landscape, in the panel."""

    def __init__(self, bar: Gtk.Widget, map_area: Gtk.Widget):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self._bar = bar
        self._column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        map_area.set_vexpand(True)
        self._column.append(map_area)
        self._column.append(bar)
        self.append(self._column)
        # Not expanding: the map gets the rest of the width.
        self._panel = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, hexpand=False, visible=False)
        self._panel.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        # A fixed width: a long nowcast sentence would otherwise widen the
        # panel and make the map jump when the text changes.
        self._clamp = Adw.Clamp(
            maximum_size=SIDE_WIDTH, tightening_threshold=SIDE_WIDTH, width_request=SIDE_WIDTH
        )
        self._panel.append(self._clamp)
        self.append(self._panel)

    @property
    def beside(self) -> bool:
        return self._bar.get_parent() is self._clamp

    def to_side(self, *_):
        """Move the bar from below the map to its right."""
        if self.beside:
            return
        self._column.remove(self._bar)
        self._bar.set_valign(Gtk.Align.CENTER)
        self._clamp.set_child(self._bar)
        self._panel.set_visible(True)

    def to_bar(self, *_):
        """Back under the map."""
        if not self.beside:
            return
        self._clamp.set_child(None)
        self._panel.set_visible(False)
        self._bar.set_valign(Gtk.Align.FILL)
        self._column.append(self._bar)
