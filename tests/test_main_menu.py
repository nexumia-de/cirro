"""The window's main menu and header, as the user gets them."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk  # noqa: E402

from cirro.map_buttons import MapButtons  # noqa: E402
from tests.widgets import descendants, menu_entries  # noqa: E402


def main_menu(window):
    (button,) = [b for b in descendants(window, Gtk.MenuButton) if b.get_primary()]
    return button


def test_the_main_menu(make, app):
    window, _ = make()
    entries = menu_entries(main_menu(window).get_menu_model())
    # About last, What's New and Report a Problem next to it.
    assert entries == [
        ("_Map Layers", "win.layers"),
        ("_Reload", "win.reload"),
        ("_Preferences", "app.preferences"),
        ("_Report a Problem…", "app.report-problem"),
        ("_What's New", "app.whats-new"),
        ("_About Weather Radar", "app.about"),
    ]
    # An entry without its action would be greyed out.
    for _, action in entries:
        group, name = action.split(".")
        assert {"app": app, "win": window}[group].lookup_action(name) is not None


def test_search_and_locate_are_on_the_map_not_in_a_header(make):
    """Within thumb reach (issue #89)."""
    window, _ = make()
    (buttons,) = descendants(window, MapButtons)
    assert buttons.get_ancestor(Adw.HeaderBar) is None
    on_map = {buttons.search, buttons.locate}
    names = {button.get_tooltip_text() for button in on_map}
    same = {b for b in descendants(window, Gtk.Button) if b.get_tooltip_text() in names}
    assert same == on_map
