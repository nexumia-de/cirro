"""Show My Location and Search Places on the map (issue #89).

The two actions a look at the radar starts with sit at the lower end of
the map, where the thumb reaches them on the phone; the header bar keeps
the back button, the place name and the main menu
(docs/places.md, thumb reach).
"""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GObject, Gtk  # noqa: E402

# Clear of the attribution at the lower edge of the map, which wraps to
# three lines at 360 px.
ATTRIBUTION_HEIGHT = 52


class MapButtons(Gtk.Box):
    """A column of buttons for the map's overlay, at its lower end above
    the attribution. Search activates `win.search`.

    Rounded squares like the map's zoom buttons, not `circular`: the
    pins are round, and the own location's pin has the same icon as
    Show My Location."""

    __gsignals__ = {"locate": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self):
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=6,
            halign=Gtk.Align.END,
            valign=Gtk.Align.END,
            margin_end=6,
            margin_bottom=ATTRIBUTION_HEIGHT,
        )
        self.search = self._button("system-search-symbolic", "Search Places")
        self.search.set_action_name("win.search")
        self.locate = self._button("find-location-symbolic", "Show My Location")
        self.locate.connect("clicked", lambda *_: self.emit("locate"))

    def _button(self, icon, label):
        button = Gtk.Button(
            icon_name=icon,
            tooltip_text=label,
            css_classes=["osd", "cirro-touch"],
        )
        button.update_property([Gtk.AccessibleProperty.LABEL], [label])
        self.append(button)
        return button
