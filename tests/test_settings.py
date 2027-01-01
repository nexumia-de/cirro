"""Playback speed and style preferences."""

import pytest

pytest.importorskip("h5py")
gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")

from cirro.playback_speed import load_speed, save_speed  # noqa: E402
from cirro.settings_file import load_bool, load_string, save_bool, save_string  # noqa: E402


def test_speed_round_trip(tmp_path):
    path = tmp_path / "cirro" / "settings.ini"
    assert load_speed(path) == 1.0
    save_speed(2.0, path)
    assert load_speed(path) == 2.0


def test_unknown_speed_falls_back(tmp_path):
    path = tmp_path / "settings.ini"
    path.write_text("[playback]\nspeed=7\n")
    assert load_speed(path) == 1.0


def test_string_round_trip_keeps_other_settings(tmp_path):
    path = tmp_path / "cirro" / "settings.ini"
    assert load_string("appearance", "style", "system", path) == "system"
    save_bool("notifications", "enabled", True, path)
    save_string("appearance", "style", "dark", path)
    assert load_string("appearance", "style", "system", path) == "dark"
    assert load_bool("notifications", "enabled", False, path)


def test_style_row_applies_and_keeps_the_choice(tmp_path):
    try:
        gi.require_version("Adw", "1")
    except ValueError:
        pytest.skip("libadwaita typelib missing")
    from gi.repository import Adw, Gio, GLib

    from cirro.places import PlaceStore
    from cirro.preferences import STYLE_KEY, PreferencesDialog

    Adw.init()
    manager = Adw.StyleManager.get_default()
    before = manager.get_color_scheme()
    path = tmp_path / "settings.ini"
    speed = Gio.SimpleAction.new_stateful("speed", GLib.VariantType("d"), GLib.Variant("d", 1.0))
    store = PlaceStore(tmp_path / "places.json")
    try:
        row = PreferencesDialog(store, speed, settings=path).style_row
        assert row.get_selected() == 0  # Follow System
        row.set_selected(2)
        assert manager.get_color_scheme() == Adw.ColorScheme.FORCE_DARK
        assert load_string(*STYLE_KEY, "system", path) == "dark"
        # The next dialog shows the kept choice.
        assert PreferencesDialog(store, speed, settings=path).style_row.get_selected() == 2
    finally:
        manager.set_color_scheme(before)


def test_default_place_shows_its_name_as_subtitle(tmp_path):
    """The place name gets the full row width at 360 px (issue #130)."""
    try:
        gi.require_version("Adw", "1")
    except ValueError:
        pytest.skip("libadwaita typelib missing")
    from gi.repository import Adw, Gio, GLib

    from cirro.places import PlaceStore
    from cirro.preferences import PreferencesDialog

    Adw.init()
    speed = Gio.SimpleAction.new_stateful("speed", GLib.VariantType("d"), GLib.Variant("d", 1.0))
    dialog = PreferencesDialog(
        PlaceStore(tmp_path / "places.json"), speed, settings=tmp_path / "settings.ini"
    )
    assert dialog.place_row.get_use_subtitle()
    assert dialog.place_row.get_subtitle() == "My Location"
