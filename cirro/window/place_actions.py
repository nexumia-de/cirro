"""What the user does with places: add one (at a point, from the search,
where they are), rename, delete with Undo, make it the default, move it
in the list (docs/places.md)."""

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402
from phosh_toolkit.place_search import SearchDialog  # noqa: E402

from cirro.nominatim import GEOCODER  # noqa: E402
from cirro.toasts import CHARS_WITH_BUTTON, set_text  # noqa: E402


class PlaceActions:
    def __init__(self, parent, places, namer, selection, page_toasts):
        """`parent`: the window the dialogs open on."""
        self._parent = parent
        self._places = places
        self._namer = namer
        self._selection = selection
        self._page_toasts = page_toasts

    # Adding

    def add_point(self, _=None):
        """Save the unsaved point that is shown."""
        if not self._selection.point:
            return
        name, latitude, longitude = self._selection.point
        place = self._places.add(latitude, longitude, default_name=name)
        if not name:
            self._namer.request(place)
        self._selection.select(place.id)

    def add_at(self, latitude, longitude):
        place = self._places.add(latitude, longitude)
        self._namer.request(place)
        self._selection.select(place.id)

    def add_here(self):
        """A saved place at the own location."""
        own = self._places.own
        place = self._places.add(own.latitude, own.longitude, default_name=own.default_name)
        if not place.default_name:
            self._namer.request(place)
        self._selection.select(place.id, centre=True)

    def search(self, _=None, title="Search Places", chosen=None):
        dialog = SearchDialog(
            GEOCODER,
            title=title,
            placeholder="City or town",
            hint="Enter a city or town and press Enter",
        )
        dialog.connect(
            "chosen",
            chosen
            or (lambda _, name, lat, lon: self._selection.show_point(name, lat, lon, centre=True)),
        )
        dialog.present(self._parent)

    def add_from_search(self, _=None):
        def chosen(dialog, name, latitude, longitude):
            place = self._places.add(latitude, longitude, default_name=name)
            self._selection.select(place.id, centre=True)

        self.search(title="Add Place", chosen=chosen)

    # Changing

    def rename(self, place_id):
        place = self._selection.place(place_id)
        if place is None:
            return
        entry = Adw.EntryRow(
            title="Name", text=place.custom_name or place.title, activates_default=True
        )
        names = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
        names.append(entry)
        dialog = Adw.AlertDialog(
            heading="Rename Place",
            extra_child=names,
            default_response="rename",
            close_response="cancel",
        )
        dialog.add_response("cancel", "_Cancel")
        if place.custom_name:
            dialog.add_response("reset", "_Use Default Name")
        dialog.add_response("rename", "_Rename")
        dialog.set_response_appearance("rename", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", lambda _, response: self._renamed(place, response, entry))
        dialog.present(self._parent)
        entry.grab_focus()

    def _renamed(self, place, response, entry):
        if response == "rename":
            name = " ".join(entry.get_text().split())
            # The default name itself is no custom name.
            place.custom_name = "" if name == place.default_name else name
        elif response == "reset":
            place.custom_name = ""

    def delete(self, place_id):
        place = self._selection.place(place_id)
        if place is None or place.own:
            return
        title = place.title
        position = self._places.remove(place)
        toast = Adw.Toast(button_label="_Undo")
        set_text(toast, f"“{title}” deleted", chars=CHARS_WITH_BUTTON)
        places = self._places
        toast.connect("button-clicked", lambda *_: places.restore(place, position))
        self._page_toasts.add_toast(toast)

    def set_default(self, place_id):
        place = self._selection.place(place_id)
        if place:
            self._places.default = place

    def reorder(self, place_id, step):
        place = self._selection.place(place_id)
        if place:
            self._places.reorder(place, self._places.index(place) + step)
