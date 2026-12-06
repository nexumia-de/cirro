"""The bottom bar moves next to the map on a short window (issue #107).

On a phone in landscape (720×360) a bar under the map leaves the map a
strip of 150 px. Below `LANDSCAPE_MAX_HEIGHT` the nowcast, time bar and
legend sit to the right of the map instead. A breakpoint setter cannot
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
    """The map's page content: the map and, in landscape, the panel."""

    def __init__(self, view: Adw.ToolbarView, bar: Gtk.Widget, map_area: Gtk.Widget):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL)
        self._view = view
        self._bar = bar
        map_area.set_hexpand(True)
        self.append(map_area)
        self._panel = Gtk.Box(
            orientation=Gtk.Orientation.HORIZONTAL, width_request=SIDE_WIDTH, visible=False
        )
        self._panel.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self.append(self._panel)
        view.add_bottom_bar(bar)

    @property
    def beside(self) -> bool:
        return self._bar.get_parent() is self._panel

    def to_side(self, *_):
        """Move the bar from the toolbar view's bottom to the right of the map."""
        if self.beside:
            return
        self._view.remove(self._bar)
        self._bar.set_valign(Gtk.Align.CENTER)
        self._panel.append(self._bar)
        self._panel.set_visible(True)

    def to_bar(self, *_):
        """Back under the map."""
        if not self.beside:
            return
        self._panel.remove(self._bar)
        self._panel.set_visible(False)
        self._bar.set_valign(Gtk.Align.FILL)
        self._view.add_bottom_bar(self._bar)
