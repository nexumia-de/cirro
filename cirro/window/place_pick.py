"""Choosing a new place on the map ("Choose on Map", docs/places.md):
the map pans under a fixed pin, and the header offers Cancel and Save
instead of the window's own."""

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro.pins import PIN_SIZE, PLACE_ICON  # noqa: E402


def pin():
    """The fixed pin, at the centre of the map. Styled like the selected
    pin, so it stands out from the saved ones."""
    button = Gtk.Button(
        icon_name=PLACE_ICON,
        can_focus=False,
        css_classes=["circular", "suggested-action", "cirro-pin"],
        halign=Gtk.Align.CENTER,
        valign=Gtk.Align.CENTER,
        # Like the pins: the lower edge is on the point, the map centre.
        margin_bottom=PIN_SIZE,
        can_target=False,
        visible=False,
    )
    button.update_property([Gtk.AccessibleProperty.LABEL], ["New place"])
    return button


class PlacePick:
    def __init__(
        self, viewport, places, namer, selection, pins, crosshair, header, map_buttons, show_map
    ):
        """`crosshair`: the `pin()` on the map; `header` and `map_buttons`
        are hidden while a place is chosen, `self.header`, which the
        window places, is shown then."""
        self._crosshair = crosshair
        self._viewport = viewport
        self._places = places
        self._namer = namer
        self._selection = selection
        self._pins = pins
        self._window_header = header
        self._map_buttons = map_buttons
        self._show_map = show_map
        cancel = Gtk.Button(label="_Cancel", use_underline=True)
        # Weakly: the buttons are in the header this object holds.
        cancel.connect("clicked", weakly(self.end))
        save = Gtk.Button(label="_Save", use_underline=True, css_classes=["suggested-action"])
        save.connect("clicked", weakly(self.finish))
        self.header = Adw.HeaderBar(
            title_widget=Adw.WindowTitle(title="Add Place", subtitle="Pan the map"),
            # "Cancel" is the one way out: no back arrow to the list next
            # to it on the phone.
            show_back_button=False,
            show_start_title_buttons=False,
            show_end_title_buttons=False,
            visible=False,
        )
        self.header.pack_start(cancel)
        self.header.pack_end(save)

    def start(self, _=None):
        self._selection.picking = True
        self._selection.update()
        self._pins.select(None)
        self._show_map()
        self._set_shown(True)

    def finish(self, *_):
        """Save: a place where the pin is."""
        place = self._places.add(self._viewport.get_latitude(), self._viewport.get_longitude())
        self._namer.request(place)
        self.end()
        self._selection.select(place.id)

    def end(self, *_):
        self._selection.picking = False
        self._selection.update()
        self._pins.select(self._selection.selected)
        self._set_shown(False)

    def _set_shown(self, picking):
        self._crosshair.set_visible(picking)
        self.header.set_visible(picking)
        self._window_header.set_visible(not picking)
        self._map_buttons.set_visible(not picking)
