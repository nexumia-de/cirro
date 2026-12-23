"""Places as pins on the map (docs/places.md, pins): one button per
place, a different icon for the own location, the selected pin
highlighted, and an unsaved point for a search result."""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Shumate", "1.0")
from gi.repository import GObject, Gtk, Shumate  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro import locating  # noqa: E402

OWN_ICON = "find-location-symbolic"
PLACE_ICON = "mark-location-symbolic"
# Height of a pin (`.cirro-pin` in style.css).
PIN_SIZE = 44


def raise_pin(button):
    """Put a pin above its point, the lower edge on it, so it does not
    cover the map's label of the town it marks (issue #93). The marker
    layer centres a marker on its point; an empty margin as high as the
    pin below it moves the pin up by half of the marker."""
    button.set_valign(Gtk.Align.START)
    button.set_margin_bottom(PIN_SIZE)
    return button


def status(place):
    """ "My location" for the own location, else None."""
    return "My location" if place.own else None


class PinMarker(Shumate.Marker):
    """Takes taps only where its pin is, not in the empty half below it
    (`raise_pin`): that half can lie over the pin of a neighbour."""

    __gtype_name__ = "CirroPinMarker"

    def do_contains(self, x, y):
        return False


class PinLayer(Shumate.MarkerLayer):
    """`activated(place id)` when a pin is tapped or activated with the
    keyboard."""

    __gsignals__ = {
        "activated": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self, viewport, store):
        super().__init__(viewport=viewport)
        self._store = store
        self._selected = None
        self._live = False
        # The unsaved point is always the selected one, so it looks like
        # a selected pin; the nowcast row says "Not saved".
        self._point = Shumate.Marker(visible=False, can_target=False)
        self._point.set_child(
            raise_pin(
                Gtk.Button(
                    icon_name=PLACE_ICON,
                    can_focus=False,
                    css_classes=["circular", "suggested-action", "cirro-pin"],
                )
            )
        )
        self._point.get_child().update_property(
            [Gtk.AccessibleProperty.LABEL], ["Selected point, not saved"]
        )
        store.connect("changed", lambda *_: self._rebuild())
        self._rebuild()

    def select(self, place_id):
        self._selected = place_id
        self._rebuild()

    def set_live(self, live):
        """Whether the own location has a fix from this session; until
        then its pin shows the last known position."""
        self._live = live
        self._rebuild()

    def show_point(self, position):
        """An unsaved point, or none."""
        if position:
            self._point.set_location(*position)
        self._point.set_visible(position is not None)

    def _rebuild(self):
        self.remove_all()
        # The last one is on top: the selected pin is not covered by the
        # pins of neighbouring places.
        for place in sorted(self._store.model, key=lambda place: place.id == self._selected):
            if place.has_position:
                self.add_marker(self._marker(place))
        self.add_marker(self._point)

    def _marker(self, place):
        selected = place.id == self._selected
        classes = ["circular", "osd", "cirro-pin"]
        if selected:
            classes.append("suggested-action")
        name = place.title
        if place.own:
            state = locating.label(place, self._live)
            label = f"{name}, {state}" if name != "My Location" else state
        else:
            label = name
        if selected:
            label = f"{label}, selected"
        button = Gtk.Button(
            icon_name=OWN_ICON if place.own else PLACE_ICON, css_classes=classes, tooltip_text=label
        )
        button.update_property([Gtk.AccessibleProperty.LABEL], [label])
        button.connect("clicked", weakly(self._on_clicked), place.id)
        marker = PinMarker(child=raise_pin(button))
        marker.set_location(place.latitude, place.longitude)
        return marker

    def _on_clicked(self, _button, place_id):
        self.emit("activated", place_id)
