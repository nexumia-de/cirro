"""Add Place at the bottom of the list of places (issue #89).

On the phone the list is a page of its own; its most used action is in
a bottom bar, within thumb reach, instead of the header's start
(docs/places.md, thumb reach).
"""

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk  # noqa: E402


def add_place_bar() -> Gtk.Widget:
    """The bottom bar of the list: a button whose menu opens upwards."""
    menu = Gio.Menu()
    menu.append("_Search…", "win.add-place-search")
    menu.append("_Current Location", "win.add-current-location")
    menu.append("Choose on _Map", "win.add-place-on-map")
    button = Gtk.MenuButton(
        child=Adw.ButtonContent(
            icon_name="list-add-symbolic", label="_Add Place", use_underline=True
        ),
        menu_model=menu,
        direction=Gtk.ArrowType.UP,
        hexpand=True,
        css_classes=["cirro-touch"],
        margin_start=6,
        margin_end=6,
        margin_top=6,
        margin_bottom=6,
    )
    return Adw.Clamp(maximum_size=360, child=button)
