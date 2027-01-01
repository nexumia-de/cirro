"""The window's actions (`win.…`), which menus, buttons and shortcuts
name, and who carries each out."""

from gi.repository import Gio, GLib


def install(window):
    def add(name, callback, parameter="s"):
        action = Gio.SimpleAction.new(name, GLib.VariantType(parameter) if parameter else None)
        action.connect(
            "activate", lambda _, value: callback(value.unpack() if value is not None else None)
        )
        window.add_action(action)

    places = window.place_actions
    source = window.source
    add("select-place", window.open_place)
    add("rename-place", places.rename)
    add("delete-place", places.delete)
    add("set-default-place", places.set_default)
    add("place-up", lambda place_id: places.reorder(place_id, -1))
    add("place-down", lambda place_id: places.reorder(place_id, 1))
    add("add-place", places.add_point, None)
    add("search", places.search, None)
    add("layers", lambda _: window.show_layer_picker(), None)
    add("add-place-search", places.add_from_search, None)
    add("add-current-location", window.own_location.add_current, None)
    add("add-place-on-map", window.pick.start, None)
    add("reload", lambda _: source.refresh(), None)
    app = window.get_application()
    app.set_accels_for_action("win.search", ["<Control>f"])
    app.set_accels_for_action("win.layers", ["<Control>l"])
    app.set_accels_for_action("win.reload", ["<Control>r", "F5"])
