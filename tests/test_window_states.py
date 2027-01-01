"""The real window without radar data and when it is short (issue #151)."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Adw", "1")
gi.require_version("Shumate", "1.0")
gi.require_version("Xdp", "1.0")

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from cirro import attribution  # noqa: E402
from cirro.layers import catalogue  # noqa: E402
from cirro.radar_status import NO_DATA  # noqa: E402
from cirro.warnings import cap  # noqa: E402
from cirro.warnings import text as warning_text  # noqa: E402
from cirro.window.breakpoints import LEGEND_MIN_HEIGHT  # noqa: E402
from tests.widgets import descendants  # noqa: E402

BERLIN = {"id": "berlin", "latitude": 52.52, "longitude": 13.4, "name": "Berlin"}
CAP = next((Path(__file__).parent / "data" / "cap").glob("*.zip"))
WAITING = "Waiting for radar data"
# A window draws a border here, a maximized one on the phone does not.
BORDER = 10


def settle(ms=400):
    loop = GLib.MainLoop()
    GLib.timeout_add(ms, loop.quit)
    loop.run()


def said(window):
    """Sentence, time bar and banner."""
    return (
        window.nowcast._sentence.get_label(),
        window.timebar._kind.get_label(),
        window._banner.get_revealed(),
    )


def test_offline_is_one_state(make):
    window, _ = make(places=[BERLIN], default="berlin")
    assert said(window) == (WAITING, "Loading radar…", False)
    # The recording is missing, as the server is without a connection.
    settle()
    assert not window.source.loading
    assert said(window) == (NO_DATA, NO_DATA, True)
    # A place chosen later says the same.
    window.selection.show_point(None, 50.1, 8.7)
    assert said(window) == (NO_DATA, NO_DATA, True)
    window._banner.emit("button-clicked")
    assert said(window) == (WAITING, "Loading radar…", False)
    settle()
    assert said(window) == (NO_DATA, NO_DATA, True)


@pytest.mark.parametrize("loading", [True, False])
def test_a_source_without_data_says_whether_it_is_asked(make, loading):
    """After a switch between DWD and DMI: the new source's first request
    runs, or it had failed before."""
    window, _ = make(places=[BERLIN], default="berlin")
    settle()
    store = SimpleNamespace(timeline=lambda: [], analysis_time=None)
    window.radar.failed = loading  # the other source's state
    radar = window.radar
    real, radar._source = radar._source, SimpleNamespace(store=store, loading=loading, stale=False)
    try:
        radar._on_frames_changed(radar._source)
        expected = (WAITING, "Loading radar…", False) if loading else (NO_DATA, NO_DATA, True)
        assert said(window) == expected
    finally:
        radar._source = real


@pytest.fixture
def warnings():
    found = cap.parse_zip(CAP.read_bytes())
    return [next(w for w in found if w.event == event) for event in ("frost", "fog")]


def bottom(widget, window):
    ok, rect = widget.compute_bounds(window)
    assert ok
    return rect.get_y() + rect.get_height()


@pytest.mark.parametrize("height", [294, 400, 480, 500, 720])
def test_the_window_fits_its_content(make, warnings, height):
    """With warnings nothing lies below the window's edge, and Search
    not on the zoom buttons."""
    window, _ = make(places=[BERLIN], default="berlin")
    window.set_default_size(360 + BORDER, height + BORDER)
    window.present()
    settle()
    # With radar data there is no banner.
    window._banner.set_revealed(False)
    window.warning_line.set_warnings(warnings, None)
    settle()
    assert window.get_height() == height
    assert bottom(window.timebar.get_parent(), window) <= height
    roomy = height > LEGEND_MIN_HEIGHT
    assert window.details.get_mapped() == roomy
    assert window.layers._radar_legend.get_mapped() == roomy
    if window.map.get_show_zoom_buttons():
        zoom_out = descendants(window.map, Gtk.Button)[-1]
        ok, search = window._map_buttons.search.compute_bounds(window)
        assert ok and bottom(zoom_out, window) < search.get_y()
    else:
        assert height < 720


@pytest.fixture
def status(app, monkeypatch):
    """The application's warnings as after a failed poll: the recorded
    list, confirmed at `checked` or never."""
    app._shared()
    now = datetime(2026, 11, 22, 5, 0, tzinfo=UTC).astimezone()
    monkeypatch.setattr(warning_text, "now", lambda: now)
    source = app.warnings

    def set_status(checked, found=()):
        source.warnings, source.checked, source.outdated = list(found), checked, True

    yield set_status
    source.warnings, source.checked, source.outdated = [], None, False


CHECKED = datetime(2026, 11, 22, 3, 0, tzinfo=UTC)
FREIBURG = {"id": "freiburg", "latitude": 47.99, "longitude": 7.85, "name": "Freiburg"}


def line(widget):
    return widget.get_label() if widget.get_visible() else None


def test_outdated_warnings_say_their_age(make, status, monkeypatch):
    """Issue #189: without a connection "no warnings" is not a fact."""
    window, _ = make(places=[BERLIN, FREIBURG], default="berlin")
    as_of = warning_text.as_of(CHECKED, warning_text.now())
    assert line(window.unknown_line) is None
    status(None)
    assert line(window.unknown_line) == "Warnings not available"
    window.warnings.outdated = False
    assert line(window.unknown_line) is None
    status(CHECKED, cap.parse_zip(CAP.read_bytes()))
    assert line(window.unknown_line) == f"No warnings {as_of}"
    assert not window.warning_line.get_visible()
    window.selection.select("freiburg")
    assert line(window.unknown_line) is None
    assert line(window.warning_line._label) == f"3 warnings: Fog, frost, icy surfaces · {as_of}"
    window.warning_line.emit("clicked")
    notes = [label.get_label() for label in descendants(window.get_visible_dialog(), Gtk.Label)]
    assert f"Source: Deutscher Wetterdienst, {as_of}" in notes
    # Expired since: there was a warning at CHECKED, so not "No warnings".
    later = warning_text.now() + timedelta(days=3)
    monkeypatch.setattr(warning_text, "now", lambda: later)
    window.warnings.notify("outdated")  # the next failed poll
    assert not window.warning_line.get_visible()
    assert line(window.unknown_line).startswith("Warnings not available since Sun ")
    # Aarhus: DWD does not warn there.
    window.selection.show_point(None, 56.16, 10.2)
    assert line(window.unknown_line) is None


def test_reload_asks_for_warnings_too(make, monkeypatch):
    window, _ = make(places=[BERLIN], default="berlin")
    settle()
    asked = []
    monkeypatch.setattr(window.warnings, "refresh", lambda: asked.append("warnings"))
    window._banner.emit("button-clicked")
    settle()
    window.lookup_action("reload").activate(None)
    assert asked == ["warnings", "warnings"]
    settle()


@pytest.mark.parametrize("height", [294, 400, 480, 720])
def test_the_window_fits_the_age_of_the_warnings(make, status, height):
    window, _ = make(places=[BERLIN], default="berlin")
    window.set_default_size(360 + BORDER, height + BORDER)
    window.present()
    settle()
    window._banner.set_revealed(False)
    status(CHECKED)
    settle()
    assert window.unknown_line.get_mapped()
    assert window.get_height() == height
    assert bottom(window.timebar.get_parent(), window) <= height


@pytest.mark.parametrize("name", ["Berlin", "Garmisch-Partenkirchen, Zugspitze"])
def test_the_undo_toast_shows_the_whole_name(make, name):
    window, toasts = make(places=[{**BERLIN, "name": name}], default="berlin")
    window.place_actions.delete("berlin")
    (toast,) = toasts
    assert_readable(toast, f"“{name}” deleted")
    assert toast.get_button_label() == "_Undo"


@pytest.mark.parametrize(
    "value",
    ["0.0 mm · 02:00", "4 Bft (25 km/h) from NNE, Garmisch-Partenkirchen · Thu 14:00"],
)
def test_a_tap_shows_the_value_first(make, monkeypatch, value):
    window, _ = make(places=[BERLIN], default="berlin")
    toasts = []
    monkeypatch.setattr(window.layers._toasts, "add_toast", toasts.append)
    monkeypatch.setattr(
        window.layers.manager, "value_at", lambda _lat, _lon, show: show("Precipitation", value)
    )
    gesture = SimpleNamespace(get_widget=window.map.get_map)
    monkeypatch.setattr(window.layers.manager, "views", lambda: [None])
    window.layers._on_tap(gesture, 1, 10, 10)
    assert_readable(toasts.pop(), value)
    # A short window hides the legend with the layer's name.
    window.layers._legend_box.set_visible(False)
    window.layers._on_tap(gesture, 1, 10, 10)
    assert_readable(toasts.pop(), f"{value}\nPrecipitation")
    window.layers._legend_box.set_visible(True)
    # With several layers on the map the value alone is ambiguous.
    monkeypatch.setattr(window.layers.manager, "views", lambda: [None, None])
    window.layers._on_tap(gesture, 1, 10, 10)
    assert_readable(toasts.pop(), f"{value}\nPrecipitation")


def assert_readable(toast, text):
    """The toast says `text` in full at 360 px."""
    assert toast.get_custom_title().get_text() == text
    overlay = Adw.ToastOverlay(child=Adw.Bin())
    phone = Adw.Window(content=overlay, default_width=360, default_height=300)
    phone.present()
    overlay.add_toast(toast)
    settle(500)
    try:
        for label in descendants(overlay, Gtk.Label):
            assert not label.get_layout().is_ellipsized()
        for button in descendants(overlay, Gtk.Button):
            ok, rect = button.compute_bounds(overlay)
            assert ok and rect.get_x() + rect.get_width() <= overlay.get_width()
    finally:
        phone.destroy()


@pytest.mark.parametrize("width", [861, 900])
@pytest.mark.parametrize("zoom", [7.5, 11])
def test_a_long_source_note_ends_before_the_map_scale(make, width, zoom):
    """From 861 px on the scale is shown, next to the list of places: the
    map is narrow then and the scale wide at these zoom levels."""
    window, _ = make(places=[BERLIN], default="berlin")
    window.set_default_size(width + BORDER, 700 + BORDER)
    window.present()
    credits = []
    for layer in catalogue.LAYERS:
        credits += [credit for credit in layer.credits if credit not in credits]
    note, scale = window.map.get_license(), window.map.get_scale()
    note.set_extra_text(attribution.text("dmi", True, credits))
    window.map.get_viewport().set_zoom_level(zoom)
    settle()
    assert window.get_width() == width and scale.get_mapped()
    (_, text), (_, bar) = note.compute_bounds(window.map), scale.compute_bounds(window.map)
    assert bar.get_width() > 60
    assert bar.get_x() + bar.get_width() <= text.get_x()
    # Where the note begins depends on how its text wraps; it may begin
    # at its margin.
    assert bar.get_x() + bar.get_width() <= note.get_margin_start()


@pytest.mark.parametrize("zoom", [5.65, 5.8, 7.5, 11])
def test_the_map_scale_is_as_long_as_it_says(make, zoom):
    """libshumate's bar is a label and never shorter than its text: with
    too small a maximum width it states less than its length."""
    window, _ = make(places=[BERLIN], default="berlin")
    window.set_default_size(900 + BORDER, 700 + BORDER)
    window.present()
    viewport, label = window.map.get_viewport(), window.map.get_scale().get_first_child()
    viewport.set_zoom_level(zoom)
    settle()
    number, unit = label.get_label().split()
    metres = int(number) * {"m": 1, "km": 1000}[unit]
    at = viewport.get_latitude(), viewport.get_longitude()
    px = metres / viewport.get_reference_map_source().get_meters_per_pixel(zoom, *at)
    _, bar = label.compute_bounds(window.map)
    assert bar.get_width() == pytest.approx(px, abs=1)
