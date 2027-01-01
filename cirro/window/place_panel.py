"""What the bar below the map says about the selected place: the nowcast
with the place's actions, sun and wind, and the official warnings there
(docs/nowcast.md, docs/warnings.md)."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, GLib, Gtk  # noqa: E402

from cirro import provider  # noqa: E402
from cirro.nowcast_view import NowcastView  # noqa: E402
from cirro.place_details import PlaceDetails  # noqa: E402
from cirro.warnings import cap  # noqa: E402
from cirro.warnings import text as warning_text  # noqa: E402
from cirro.warnings.view import UnknownLine, WarningsButton  # noqa: E402


class PlacePanel:
    def __init__(self, places, live):
        """`live`: fetch the wind (not with recorded data). The window
        places `self.nowcast`, which holds the others."""
        self._places = places
        self._position: tuple[float, float] | None = None
        self._menu = Gio.Menu()
        self._actions = Gtk.MenuButton(
            icon_name="view-more-symbolic",
            menu_model=self._menu,
            css_classes=["flat", "cirro-touch"],
            tooltip_text="Place Actions",
        )
        self._actions.update_property([Gtk.AccessibleProperty.LABEL], ["Place Actions"])
        self.nowcast = NowcastView(self._actions)
        # Sunrise, sunset and wind at the place (issues #54, #59).
        self.details = PlaceDetails(live=live)
        self.nowcast.append(self.details)
        self.warning_line = WarningsButton()
        self.nowcast.append(self.warning_line)
        self.unknown_line = UnknownLine()
        self.nowcast.append(self.unknown_line)

    def show(self, shown):
        """`shown`: the selection's `Shown`."""
        self._menu.remove_all()
        place = shown.place
        if place:
            target = GLib.Variant("s", place.id)
            items = [("_Rename…", "win.rename-place")]
            if place is not self._places.default:
                items.append(("Set as _Default", "win.set-default-place"))
            if not place.own:
                items.append(("_Delete", "win.delete-place"))
            for text, action in items:
                item = Gio.MenuItem.new(text, None)
                item.set_action_and_target_value(action, target)
                self._menu.append_item(item)
        self._actions.set_visible(self._menu.get_n_items() > 0 and not shown.picking)
        self.nowcast.set_place(shown.position, shown.label, unsaved=shown.unsaved, hint=shown.hint)
        self.details.set_place(shown.position)
        self._position = shown.position

    def show_warnings(self, source, sidebar):
        """`source`: the WarningSource; its warnings at the selected
        position here, those of every place in the list `sidebar`."""
        now = warning_text.now()
        found = cap.at_point(source.warnings, *self._position, now) if self._position else []
        as_of = unknown = ""
        if source.outdated:
            if source.checked:
                as_of = warning_text.as_of(source.checked, now)
            # DWD warns for Germany: nothing is missing in Denmark.
            if self._position and not found and provider.for_point(*self._position) == "dwd":
                lat, lon = self._position
                checked = source.checked
                expired = bool(checked and cap.at_point(source.warnings, lat, lon, checked))
                unknown = warning_text.none_known(checked, now, expired)
        self.warning_line.set_warnings(found, self._position, as_of)
        self.unknown_line.set_text_or_hide(unknown)
        sidebar.set_warnings(cap.per_place(source.warnings, self._places, now))
