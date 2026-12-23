"""Show My Location while it waits, when it failed and before the first
fix (issue #147), in the real window with a stand-in for the portal."""

import json

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Adw", "1")
gi.require_version("Shumate", "1.0")
gi.require_version("Xdp", "1.0")

from gi.repository import Adw, Gio, GLib, GObject, Gtk  # noqa: E402
from widgets import descendants  # noqa: E402

from cirro import locating  # noqa: E402

SPINNER = getattr(Adw, "Spinner", Gtk.Spinner)
BERLIN = {"id": "berlin", "latitude": 52.52, "longitude": 13.4, "name": "Berlin"}
OWN = {"latitude": 50.1, "longitude": 8.7, "default_name": "Frankfurt am Main"}
# What libportal 0.7.1 reports; the last one without any portal.
DENIED = "StartLocation canceled"
SWITCHED_OFF = "StartLocation failed"
NO_PORTAL = (
    "GDBus.Error:org.freedesktop.DBus.Error.ServiceUnknown: "
    "The name org.freedesktop.portal.Desktop was not provided by any .service files"
)


class FakeLocation(GObject.Object):
    """Stands in for phosh_toolkit's Location; `error` fails at once."""

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, (float, float, float)),
        "failed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }
    error = None

    def __init__(self, distance_m):
        super().__init__()
        self.starts = 0

    def start(self, window):
        self.starts += 1
        if self.error:
            self.emit("failed", self.error)

    def stop(self):
        pass


@pytest.fixture(scope="module")
def app():
    from cirro import main

    # The style sheet is taken off the display again: it changes the
    # sizes that later test files measure.
    providers = []
    add = Gtk.StyleContext.add_provider_for_display

    def record(display, provider, priority):
        providers.append((display, provider))
        add(display, provider, priority)

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Gtk.StyleContext, "add_provider_for_display", record)
        app = main.Application()
        app.set_flags(Gio.ApplicationFlags.NON_UNIQUE)
        app.register()
    assert providers
    yield app
    for display, provider in providers:
        Gtk.StyleContext.remove_provider_for_display(display, provider)


@pytest.fixture
def make(app, monkeypatch, tmp_path):
    """make(own=…, places=[…]) → (window, toasts)."""
    # Recorded mode without a recording: no network and no radar frames.
    # With frames, a daemon thread may hold h5py's lock when Python exits,
    # and h5py's exit handler then waits for it for ever.
    monkeypatch.setenv("CIRRO_DEMO_DATA", str(tmp_path / "no-radar"))
    from cirro import window

    monkeypatch.setattr(window, "Location", FakeLocation)
    windows = []

    def build(own=None, places=(), default="own"):
        path = tmp_path / "places.json"
        path.write_text(
            json.dumps({"version": 1, "default": default, "own": own or {}, "places": list(places)})
        )
        monkeypatch.setenv("CIRRO_DEMO_PLACES", str(path))
        app._shared()
        built = window.Window(app)
        windows.append(built)
        toasts = []
        monkeypatch.setattr(built._page_toasts, "add_toast", toasts.append)
        return built, toasts

    yield build
    for built in windows:
        built.destroy()


def sentence(window):
    return window.nowcast._sentence.get_label()


def status(window):
    label = window.nowcast._place
    return label.get_label() if label.get_visible() else ""


def spinning(window):
    return isinstance(window._map_buttons.locate.get_child(), SPINNER)


def own_row(window):
    return next(row for row in window.sidebar._rows() if row.place_id == "own").get_subtitle()


def tap(window):
    window._map_buttons.locate.emit("clicked")


def text(toast):
    custom = toast.get_custom_title()
    return custom.get_text() if custom else toast.get_title()


def test_first_start_waits_then_shows_the_fix(make):
    window, toasts = make()
    assert not spinning(window)
    tap(window)
    assert spinning(window)
    assert window._map_buttons.locate.get_tooltip_text() == "Finding your location…"
    assert window._title.get_title() == "My Location"
    assert sentence(window) == "Finding your location…"
    assert status(window) == ""
    window.location.emit("changed", 50.1, 8.7, 20.0)
    assert not spinning(window)
    assert window._map_buttons.locate.get_icon_name() == "find-location-symbolic"
    assert window._map_buttons.locate.get_tooltip_text() == "Show My Location"
    assert sentence(window) != "Finding your location…"
    assert status(window) == "My location"
    assert toasts == []


@pytest.mark.parametrize("at_once", [False, True])
def test_failure_ends_the_search_and_offers_search_places(make, monkeypatch, at_once):
    window, toasts = make()
    if at_once:
        monkeypatch.setattr(FakeLocation, "error", SWITCHED_OFF)
        tap(window)
    else:
        tap(window)
        window.location.emit("failed", SWITCHED_OFF)
    assert not spinning(window)
    assert sentence(window) == "Your location is not known yet"
    assert status(window) == ""
    (toast,) = toasts
    assert toast.get_button_label() == "_Search"
    assert toast.get_action_name() == "win.search"
    # It can be tried again.
    starts = window.location.starts
    tap(window)
    assert window.location.starts == starts + 1


@pytest.mark.parametrize("message", [DENIED, SWITCHED_OFF])
def test_a_refusal_says_what_helps(make, message):
    window, toasts = make()
    tap(window)
    window.location.emit("failed", message)
    assert text(toasts[0]) == "Location unavailable\nTurn on location in the system settings"


@pytest.fixture
def text_scale():
    """text_scale(factor) sets GNOME's text scaling for one test."""
    Adw.init()
    settings = Gtk.Settings.get_default()
    before = settings.props.gtk_xft_dpi

    def scale(factor):
        settings.props.gtk_xft_dpi = int(96 * 1024 * factor)

    yield scale
    settings.props.gtk_xft_dpi = before


@pytest.mark.parametrize("factor", [1.0, 1.25])
@pytest.mark.parametrize("message", [SWITCHED_OFF, NO_PORTAL])
def test_the_toast_fits_the_phone(message, factor, text_scale):
    """At 360 px, also with Large Text (1.25), Search is not cut off and
    the refusal is readable in full."""
    text_scale(factor)
    overlay = Adw.ToastOverlay(child=Adw.Bin())
    window = Adw.Window(content=overlay, default_width=360, default_height=300)
    window.present()
    overlay.add_toast(locating.failed_toast(message))
    loop = GLib.MainLoop()
    GLib.timeout_add(500, loop.quit)
    loop.run()
    try:
        search, close = descendants(overlay, Gtk.Button)
        ok, rect = close.compute_bounds(overlay)
        # Less than 360 where the window draws its own border.
        assert ok and overlay.get_width() <= 360
        assert rect.get_x() + rect.get_width() <= overlay.get_width()
        title, button = descendants(overlay, Gtk.Label)
        assert button.is_ancestor(search)
        assert not button.get_layout().is_ellipsized()
        # Without the advice it is libadwaita's own one-line title, which
        # may lose its end with a wide font.
        if locating.refused(message):
            assert not title.get_layout().is_ellipsized()
    finally:
        window.destroy()


def test_without_a_portal_the_settings_are_not_blamed(make):
    window, toasts = make()
    tap(window)
    window.location.emit("failed", NO_PORTAL)
    assert text(toasts[0]) == "Location unavailable"


def test_my_location_row_without_a_position(make):
    window, toasts = make(places=[BERLIN], default="berlin")
    assert window._title.get_title() == "Berlin"
    window.sidebar.emit("activated", "own")
    assert spinning(window)
    assert (sentence(window), status(window)) == ("Finding your location…", "")
    assert own_row(window) == "Finding your location…"
    window.location.emit("failed", DENIED)
    assert (sentence(window), status(window)) == ("Your location is not known yet", "")
    assert own_row(window) == "Unknown position"
    assert len(toasts) == 1


def test_the_button_keeps_the_selected_place_until_the_fix(make):
    window, _ = make(places=[BERLIN], default="berlin")
    tap(window)
    assert spinning(window)
    assert window._title.get_title() == "Berlin"
    window.location.emit("changed", 50.1, 8.7, 20.0)
    assert window._selected == "own"


def test_last_known_position_shows_while_waiting(make):
    window, _ = make(own=OWN, places=[BERLIN], default="berlin")
    tap(window)
    assert spinning(window)
    assert window._title.get_title() == "Frankfurt am Main"
    assert status(window) == "My location, last known"
    window.location.emit("failed", DENIED)
    assert not spinning(window)
    assert status(window) == "My location, last known"


def test_add_current_location_waits_and_fails(make):
    window, toasts = make(places=[BERLIN], default="berlin")
    window.lookup_action("add-current-location").activate(None)
    assert spinning(window)
    assert own_row(window) == "Finding your location…"
    window.location.emit("failed", DENIED)
    assert not spinning(window)
    assert own_row(window) == "Unknown position"
    assert toasts[0].get_action_name() == "win.search"
    window.lookup_action("add-current-location").activate(None)
    window.location.emit("changed", 50.1, 8.7, 20.0)
    assert not spinning(window)
    assert len(window.places.places()) == 2


def test_following_from_launch_on_is_no_search(make):
    window, toasts = make(own=OWN)
    window.location.start(window)
    assert not spinning(window)
    window.location.emit("failed", SWITCHED_OFF)
    assert toasts == []
