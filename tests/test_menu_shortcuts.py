"""The main menu shows the shortcuts of its entries. GTK gives a menu
only the shortcuts the application has when the menu is built, so the
window must not set its own afterwards."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")

from gi.repository import Gtk  # noqa: E402

from cirro import main  # noqa: E402
from tests.widgets import descendants  # noqa: E402


def shown(window):
    """{entry: shortcut or None} of the main menu."""
    button = next(b for b in descendants(window, Gtk.MenuButton) if b.get_primary())
    found = {}
    for row in descendants(button.get_popover(), Gtk.Widget):
        if row.get_css_name() != "modelbutton":
            continue
        labels = list(descendants(row, Gtk.Label))
        if labels:
            found[labels[0].get_label()] = labels[1].get_label() if len(labels) > 1 else None
    return found


@pytest.fixture
def fresh(app):
    """The application as before its first window: earlier tests' windows
    must not have left shortcuts behind."""
    for action in main.SHORTCUTS:
        app.set_accels_for_action(action, [])
    yield app
    app.install_shortcuts()


def test_the_main_menu_shows_its_shortcuts(make, fresh):
    fresh.install_shortcuts()
    window, _ = make()
    entries = shown(window)
    assert entries["_Map Layers"] == "Ctrl+L"
    assert entries["_Reload Radar"] == "Ctrl+R"
    assert entries["_Preferences"] == "Ctrl+,"


def test_the_window_sets_no_shortcuts_itself(make, fresh):
    make()
    assert [fresh.get_accels_for_action(action) for action in main.SHORTCUTS] == [[]] * len(
        main.SHORTCUTS
    )


def test_a_new_application_has_the_shortcuts():
    fresh = main.Application()
    for action, keys in main.SHORTCUTS.items():
        assert fresh.get_accels_for_action(action) == keys
