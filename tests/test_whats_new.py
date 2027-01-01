"""What's New after an update (phosh-toolkit docs/shared-connection.md):
the toast on the first start of a newer version, the menu entry and the
notes in the About dialog. The rules for the notes themselves are tested
in phosh-toolkit."""

import json
from pathlib import Path
from unittest import mock

import pytest

pytest.importorskip("h5py")
gi = pytest.importorskip("gi")
try:
    gi.require_version("Gtk", "4.0")
    gi.require_version("Adw", "1")
    gi.require_version("Shumate", "1.0")
    gi.require_version("Soup", "3.0")
except ValueError:
    pytest.skip("GTK, libadwaita, libshumate or libsoup typelibs missing", allow_module_level=True)

from cirro import APP_ID  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def seen(monkeypatch, tmp_path):
    """The file that keeps the last version, of a user who had 0.6.0."""
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    path = tmp_path / APP_ID / "whats-new.json"
    path.parent.mkdir()
    path.write_text(json.dumps({"version": 1, "account": {"version": "0.6.0", "entries": []}}))
    return path


def last_version(path):
    return json.loads(path.read_text())["account"]["version"]


@pytest.fixture
def start(app, seen, monkeypatch):
    """start(): the app as after a new start; the window and the D-Bus
    name stay, only one application per process can have them."""
    from cirro import main

    def new_start(background=False):
        monkeypatch.setattr(app, "whats_new", main.Application().whats_new)
        monkeypatch.setattr(app, "_background_start", background)
        app.do_activate()

    return new_start


def test_one_toast_after_an_update_and_none_on_the_next_start(make, start, seen):
    _, toasts = make()
    start()
    assert [toast.get_action_name() for toast in toasts] == ["app.whats-new"]
    assert last_version(seen) != "0.6.0"
    start()
    assert len(toasts) == 1


def test_a_second_activation_shows_no_second_toast(app, make, start):
    _, toasts = make()
    start()
    app.do_activate()
    assert len(toasts) == 1


def test_a_login_start_keeps_the_toast_for_the_window(app, make, start, seen, monkeypatch):
    _, toasts = make()
    monkeypatch.setattr(app, "_held", True)
    start(background=True)
    assert not toasts
    assert last_version(seen) == "0.6.0"
    app.do_activate()  # the user opens the app
    assert len(toasts) == 1


def test_main_menu_has_whats_new_above_about():
    source = (ROOT / "cirro" / "window" / "widgets.py").read_text()
    entry = '"_What\'s New", "app.whats-new"'
    assert entry in source
    assert source.index(entry) < source.index('"app.about"')


def test_the_source_tree_has_notes(seen):
    from cirro import main

    app = main.Application()
    assert app.lookup_action("whats-new").get_enabled()
    with mock.patch.object(main.Adw, "AboutDialog") as dialog:
        app._on_about()
    dialog.return_value.set_release_notes_version.assert_called_once()
    assert dialog.return_value.set_release_notes.call_args.args[0].startswith("<")
