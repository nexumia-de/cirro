"""The real window for tests, without network, portal and radar frames.
The imports are in the fixtures: test files without GTK run without it."""

import json
import os
import shutil
import tempfile

import pytest

from tests import log_records, offline

# The tests' own user directories. Set here and not in a fixture: GLib
# reads them once, and the modules of cirro build their paths from them on
# import, which happens while pytest collects the tests, before any fixture.
HOME = tempfile.mkdtemp(prefix="cirro-tests-")
for kind in ("CACHE", "CONFIG", "DATA", "STATE"):
    os.environ[f"XDG_{kind}_HOME"] = os.path.join(HOME, kind.lower())

# No test reaches the network; after the directories, as it loads GTK.
offline.block()

# What pytest keeps of a test's log must not hold its dialogs and windows.
log_records.keep_text_only()


def pytest_unconfigure():
    shutil.rmtree(HOME, ignore_errors=True)


@pytest.fixture(scope="session")
def application():
    """(application, its style sheets); D-Bus takes only one per process."""
    from gi.repository import Gio, Gtk

    from cirro import main

    sheets = []
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            Gtk.StyleContext, "add_provider_for_display", lambda *sheet: sheets.append(sheet)
        )
        app = main.Application()
        app.set_flags(Gio.ApplicationFlags.NON_UNIQUE)
        app.register()
        # Its warnings and data saver are made once and stay for all tests:
        # made here, never live, whichever test asks for them first.
        patch.setenv("CIRRO_DEMO_DATA", os.path.join(HOME, "no-radar"))
        app._shared()
    assert sheets
    return app, sheets


@pytest.fixture(scope="module")
def app(application):
    """The application with its style sheet, which is taken off the
    display again: it changes the sizes that other test files measure."""
    from gi.repository import Gtk

    app, sheets = application
    for sheet in sheets:
        Gtk.StyleContext.add_provider_for_display(*sheet)
    yield app
    for display, provider, _ in sheets:
        Gtk.StyleContext.remove_provider_for_display(display, provider)


@pytest.fixture
def make(app, monkeypatch, tmp_path):
    """make(own=…, places=[…]) → (window, toasts)."""
    # Recorded mode without a recording: no radar frames.
    monkeypatch.setenv("CIRRO_DEMO_DATA", str(tmp_path / "no-radar"))
    from cirro import window
    from tests.fake_location import FakeLocation

    monkeypatch.setattr(window, "Location", FakeLocation)
    windows = []

    def build(own=None, places=(), default="own"):
        path = tmp_path / "places.json"
        path.write_text(
            json.dumps({"version": 1, "default": default, "own": own or {}, "places": list(places)})
        )
        monkeypatch.setenv("CIRRO_DEMO_PLACES", str(path))
        built = window.Window(app)
        windows.append(built)
        toasts = []
        monkeypatch.setattr(built._page_toasts, "add_toast", toasts.append)
        return built, toasts

    yield build
    for built in windows:
        built.destroy()


@pytest.fixture
def text_scale():
    """text_scale(factor) sets GNOME's text scaling for one test."""
    from gi.repository import Adw, Gtk

    Adw.init()
    settings = Gtk.Settings.get_default()
    before = settings.props.gtk_xft_dpi

    def scale(factor):
        settings.props.gtk_xft_dpi = int(96 * 1024 * factor)

    yield scale
    settings.props.gtk_xft_dpi = before
