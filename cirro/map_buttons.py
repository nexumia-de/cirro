"""Show My Location and Search Places on the map (issue #89).

The two actions a look at the radar starts with sit at the lower end of
the map, where the thumb reaches them on the phone; the header bar keeps
the back button, the place name and the main menu
(docs/places.md, thumb reach).
"""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GObject, Gtk  # noqa: E402
from phosh_toolkit import widgets  # noqa: E402

from cirro.locating import FINDING  # noqa: E402

# Clear of the attribution at the lower edge of the map, which wraps to
# three lines at 360 px.
ATTRIBUTION_HEIGHT = 52
# Height and width of a button (`.cirro-touch` in style.css).
TOUCH_SIZE = 44
LOCATE_ICON = "find-location-symbolic"
LOCATE_LABEL = "Show My Location"
# The spinner takes the place of the button's icon.
ICON_SIZE = 16


class MapButtons(Gtk.Box):
    """A column of buttons for the map's overlay, at its lower end above
    the attribution; a row on a low map (cirro/map_area.py). Search
    activates `win.search`.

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
        self.locate = self._button(LOCATE_ICON, LOCATE_LABEL)
        self._searching = False
        self.locate.connect("clicked", lambda *_: self.emit("locate"))

    def _button(self, icon, label):
        button = Gtk.Button(icon_name=icon, css_classes=["osd", "cirro-touch"])
        self._name(button, label)
        self.append(button)
        return button

    def _name(self, button, label):
        button.set_tooltip_text(label)
        button.update_property([Gtk.AccessibleProperty.LABEL], [label])

    def set_searching(self, searching):
        """A spinner in Show My Location until the first fix or a
        failure (issue #147). The button stays usable: with a last known
        position a tap still goes there."""
        if searching == self._searching:
            return
        self._searching = searching
        if searching:
            spinner = widgets.spinner()
            spinner.set_size_request(ICON_SIZE, ICON_SIZE)
            spinner.set_halign(Gtk.Align.CENTER)
            spinner.set_valign(Gtk.Align.CENTER)
            self.locate.set_child(spinner)
        else:
            self.locate.set_icon_name(LOCATE_ICON)
        self._name(self.locate, FINDING if searching else LOCATE_LABEL)
