"""Sidebar with the list of places (docs/places.md, sidebar): the list
view of the same store as the map pins, the keyboard and screen reader
route to them, and the place to reorder them."""

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gio, GLib, GObject, Gtk  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro.locating import FINDING  # noqa: E402
from cirro.pins import OWN_ICON, PLACE_ICON, status  # noqa: E402

EMPTY_HINT = "No saved places yet. Add one to see its rain here."
TAP_TO_FIND = "Tap to find your location"


class PlacesView(Gtk.ScrolledWindow):
    """`activated(place id)` when a row is chosen."""

    __gsignals__ = {
        "activated": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }

    def __init__(self, store):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        self._store = store
        self._selected = None
        self._rain = {}  # place id → short rain status (#56)
        self._searching = False  # waiting for the own location (#147)
        self._warnings = {}  # place id → short warning line (#21)
        self._list = Gtk.ListBox(css_classes=["navigation-sidebar"])
        self._list.update_property([Gtk.AccessibleProperty.LABEL], ["Places"])
        self._list.connect("row-activated", weakly(self._on_row_activated))
        # Says how the list fills while only the own location is in it.
        self._hint = Gtk.Label(
            label=EMPTY_HINT,
            xalign=0,
            wrap=True,
            margin_start=18,
            margin_end=18,
            margin_top=6,
            margin_bottom=12,
            css_classes=["dimmed"],
        )
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(self._list)
        box.append(self._hint)
        self.set_child(box)
        store.connect("changed", lambda *_: self._rebuild())
        self._rebuild()

    def set_warnings(self, texts):
        """Short warning line per place id, shown first in each row."""
        if texts == self._warnings:
            return
        self._warnings = dict(texts)
        self._update_subtitles()

    def set_rain(self, texts):
        """Short rain status per place id, shown first in each row. Only
        the subtitles change: rebuilding the rows every 5 min would lose
        the keyboard focus (and crashed gtk4-broadwayd in CI's desktop
        screenshot, see docs/places.md)."""
        if texts == self._rain:
            return
        self._rain = dict(texts)
        self._update_subtitles()

    def set_searching(self, searching):
        """The own location's row says that its position is searched
        for: on the phone the list covers the map's button."""
        if searching == self._searching:
            return
        self._searching = searching
        self._update_subtitles()

    def _update_subtitles(self):
        for row in self._rows():
            place = self._store.get(row.place_id)
            if place is not None:
                row.set_subtitle(GLib.markup_escape_text(self._notes(place)))

    def select(self, place_id):
        self._selected = place_id
        self._update_selection()

    def _rebuild(self):
        self._list.bind_model(self._store.model, weakly(self._row))
        self._hint.set_visible(not self._store.places())
        self._update_selection()

    def _update_selection(self):
        for row in self._rows():
            if row.place_id == self._selected:
                self._list.select_row(row)
                return
        self._list.unselect_all()

    def _rows(self):
        row = self._list.get_first_child()
        while row:
            yield row
            row = row.get_next_sibling()

    def _notes(self, place):
        notes = []
        if self._warnings.get(place.id) and place.has_position:
            notes.append(self._warnings[place.id])
        if place.id in self._rain and place.has_position:
            notes.append(self._rain[place.id])
        state = status(place)
        if state and place.title != "My Location":
            notes.append(state)
        if place.own and self._searching:
            notes.append(FINDING)
        elif not place.has_position:
            # Only the own location can be without one: say what a tap does.
            notes.append(TAP_TO_FIND)
        # Alone and without a position there is nothing to be default of.
        if place is self._store.default and (place.has_position or self._store.places()):
            notes.append("Default place")
        return " · ".join(notes)

    def _row(self, place):
        row = Adw.ActionRow(
            title=GLib.markup_escape_text(place.title),
            subtitle=GLib.markup_escape_text(self._notes(place)),
            activatable=True,
        )
        row.place_id = place.id
        row.add_prefix(
            Gtk.Image(
                icon_name=OWN_ICON if place.own else PLACE_ICON,
                accessible_role=Gtk.AccessibleRole.PRESENTATION,
            )
        )
        menu = Gio.Menu()
        target = GLib.Variant("s", place.id)
        index = self._store.index(place)
        if not place.own:
            if index > 1:
                item = Gio.MenuItem.new("Move _Up", None)
                item.set_action_and_target_value("win.place-up", target)
                menu.append_item(item)
            if index < self._store.model.get_n_items() - 1:
                item = Gio.MenuItem.new("Move _Down", None)
                item.set_action_and_target_value("win.place-down", target)
                menu.append_item(item)
        actions = [("_Rename…", "win.rename-place")]
        # Not for the place that already is the default one.
        if place is not self._store.default:
            actions.append(("Set as _Default", "win.set-default-place"))
        for label, action in actions:
            item = Gio.MenuItem.new(label, None)
            item.set_action_and_target_value(action, target)
            menu.append_item(item)
        if not place.own:
            item = Gio.MenuItem.new("_Delete", None)
            item.set_action_and_target_value("win.delete-place", target)
            menu.append_item(item)
        button = Gtk.MenuButton(
            icon_name="view-more-symbolic",
            menu_model=menu,
            valign=Gtk.Align.CENTER,
            css_classes=["flat", "cirro-touch"],
            tooltip_text="Place Actions",
        )
        button.update_property([Gtk.AccessibleProperty.LABEL], [f"Actions for {place.title}"])
        row.add_suffix(button)
        return row

    def _on_row_activated(self, listbox, row):
        self.emit("activated", row.place_id)
