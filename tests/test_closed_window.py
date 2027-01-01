"""A closed window is freed while the app runs on for its notifications
(issue #174, phosh-toolkit docs/closed-pages.md): windows are opened as
the application does, used and closed as the user does, and then nothing
may hold them. Answers that come later find no widgets and must not fail.
What this does not show: the memory of a phone, the GTK of the GNOME
runtime and a real location portal."""

import gc
import json
import logging
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Shumate", "1.0")
gi.require_version("Xdp", "1.0")

from gi.repository import GLib, Gtk  # noqa: E402
from phosh_toolkit import closing, collector  # noqa: E402

from cirro import nowcast  # noqa: E402
from cirro import window as window_module  # noqa: E402
from cirro.nominatim import GEOCODER  # noqa: E402
from cirro.places import PlaceStore  # noqa: E402
from tests.fake_location import FakeLocation  # noqa: E402
from tests.widgets import descendants  # noqa: E402

BERLIN = {"id": "berlin", "latitude": 52.52, "longitude": 13.4, "name": "Berlin"}
RECORDED = Path(__file__).parent / "data" / "demo"
TIMES = 3


def run_until(condition, seconds=10):
    context = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timed out"
        if not context.iteration(False):
            time.sleep(0.005)


@pytest.fixture(autouse=True)
def offline(monkeypatch, caplog):
    """Recorded files only."""
    # pytest keeps the records, a logged error its frames and these the window.
    caplog.set_level(logging.CRITICAL)
    urlopen = urllib.request.urlopen

    def opened(request, *args, **kwargs):
        url = getattr(request, "full_url", request)
        if not url.startswith("file:"):
            raise urllib.error.URLError("offline")
        return urlopen(request, *args, **kwargs)

    monkeypatch.setattr(urllib.request, "urlopen", opened)


@pytest.fixture
def open_window(app, monkeypatch, tmp_path):
    """open_window() → the window, as the application opens it."""
    places = tmp_path / "places.json"
    places.write_text(json.dumps({"version": 1, "default": "berlin", "places": [BERLIN]}))
    monkeypatch.setenv("CIRRO_DEMO_PLACES", str(places))
    monkeypatch.setenv("CIRRO_DEMO_DATA", str(tmp_path / "no-radar"))
    monkeypatch.setattr(window_module, "Location", FakeLocation)
    monkeypatch.setattr(app.whats_new, "announce", lambda _add_toast: None)
    app.hold()  # as with notifications on

    def build():
        app.activate()
        window = app.props.active_window
        run_until(window.get_mapped)
        return window

    yield build
    for window in app.get_windows():
        window.destroy()
    app.release()


def watch(window, alive):
    """Puts the window and each of the app's widgets in it into `alive`,
    which GTK empties when it lets go of them."""
    for widget in [window, *descendants(window, Gtk.Widget)]:
        if type(widget).__module__.startswith("cirro."):
            key = object()
            alive[key] = type(widget).__name__
            widget.weak_ref(alive.__delitem__, key)


def collect(condition, seconds=5):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        GLib.MainContext.default().iteration(False)
        gc.collect()
        time.sleep(0.005)


def as_opened(window):
    pass


def on_the_phone(window):
    """One page at a time: the split view is collapsed."""
    run_until(window.split.get_collapsed)
    window.split.set_show_content(False)


def in_landscape(window):
    """The nowcast and the time bar sit next to the map."""
    run_until(lambda: window._side.beside)


def with_layers(window):
    window.layers.show_layer("precip-eu:1")
    window.layers.show_layer("wind-barbs")
    assert not window.layers.radar and window.layers.manager.overlays


def with_places(window):
    window.place_actions.add_at(50.0, 8.0)
    window.selection.show_point("Somewhere", 51.0, 9.0, centre=True)
    window.place_actions.delete("berlin")


def with_a_layer_that_failed(window):
    """Its toast, with Retry, still shows."""
    window.layers.show_layer("wind-barbs")
    run_until(lambda: window.layers._failed_toast)


def choosing_a_place(window):
    window.lookup_action("add-place-on-map").activate(None)


def waiting_for_the_location(window):
    window.own_location.locate()
    assert window.own_location.searching


def opened(dialog):
    """libadwaita 1.5.0 forgets force_close() while the dialog slides in."""
    run_until(dialog.get_mapped)
    end = time.monotonic() + 0.5
    run_until(lambda: time.monotonic() > end)


def under_the_layer_picker(window):
    window.lookup_action("layers").activate(None)
    opened(window.get_visible_dialog())


def under_the_preferences(window):
    window.props.application.lookup_action("preferences").activate(None)
    opened(window.get_visible_dialog())


USES = [
    as_opened,
    with_layers,
    with_places,
    with_a_layer_that_failed,
    choosing_a_place,
    waiting_for_the_location,
    under_the_layer_picker,
    under_the_preferences,
]


def check_freed(open_window, use):
    alive = {}
    for _ in range(TIMES):
        window = open_window()
        use(window)
        watch(window, alive)
        window.close()
        # With a dialog open that closed only the dialog.
        if window.get_realized():
            window.destroy()
        del window
    collect(lambda: not alive)
    assert not list(alive.values())


@pytest.mark.parametrize("use", USES, ids=lambda use: use.__name__)
def test_closed_windows_are_freed(open_window, use):
    check_freed(open_window, use)


@pytest.mark.parametrize(
    ("use", "size"),
    [(on_the_phone, (360, 720)), (in_landscape, (720, 360))],
    ids=["portrait", "landscape"],
)
def test_closed_windows_of_a_phone_are_freed(open_window, monkeypatch, use, size):
    # Recorded mode maximizes the window before it is shown.
    monkeypatch.setattr(window_module.Window, "maximize", lambda self: self.set_default_size(*size))
    check_freed(open_window, use)


def test_a_closed_window_that_played_the_radar_is_freed(open_window, monkeypatch):
    """With recorded frames: rendered, sampled and played."""
    monkeypatch.setenv("CIRRO_DEMO_DATA", str(RECORDED))

    def play(window):
        run_until(
            lambda: window.radar.entries and window.radar.is_rendered(window.timebar.index), 30
        )
        window.timebar.set_playing(True)
        assert window.timebar.playing

    check_freed(open_window, play)


def test_a_closed_window_with_live_sources_is_freed(open_window, monkeypatch, tmp_path):
    """DWD and DMI instead of a recording, without a network."""
    monkeypatch.setattr(GLib, "get_user_cache_dir", lambda: str(tmp_path))
    monkeypatch.delenv("CIRRO_DEMO_DATA")

    def use(window):
        run_until(lambda: window.radar.failed)
        window.selection.show_point("Copenhagen", 55.7, 12.6)
        assert window.source.provider == "dmi"

    check_freed(open_window, use)


def test_a_closed_window_is_freed_at_once_on_the_main_thread(open_window, monkeypatch):
    """Not when Python's collector happens to run, which may be in a
    worker thread, where GTK must not be used."""
    monkeypatch.setattr(collector, "AGAIN", 1)
    monkeypatch.setenv("CIRRO_DEMO_DATA", str(RECORDED))
    threads = []

    def use_and_close(window):
        run_until(
            lambda: window.radar.entries and window.radar.is_rendered(window.timebar.index), 30
        )
        window.weak_ref(lambda: threads.append(threading.current_thread()))
        window.close()

    gc.collect()
    gc.disable()  # only what the app collects itself
    try:
        use_and_close(open_window())
        run_until(lambda: threads)
    finally:
        gc.enable()
    assert threads == [threading.main_thread()]


def test_closing_leaves_no_threads(open_window):
    before = threading.active_count()
    window = open_window()
    with_layers(window)
    assert threading.active_count() > before
    window.close()
    del window
    collect(lambda: threading.active_count() <= before)
    assert threading.active_count() <= before


def test_closing_stops_the_workers_that_sample_the_radar(open_window, monkeypatch):
    """The nowcast's and the places list's used to hold the window while they
    sampled every frame, on a busy computer for longer than 5 s (issue
    #177). Here each waits in its first frame until the window is freed."""
    monkeypatch.setenv("CIRRO_DEMO_DATA", str(RECORDED))
    freed = threading.Event()
    sampled = Counter()

    def slowly(function, rates):
        def sample(_data, *_points):
            sampled[threading.current_thread()] += 1
            freed.wait(10)
            return rates

        return lambda *args, **kwargs: function(*args, **kwargs, sample=sample)

    monkeypatch.setattr(nowcast, "series", slowly(nowcast.series, 0.0))
    monkeypatch.setattr(nowcast, "series_many", slowly(nowcast.series_many, [0.0]))
    alive = {}

    def close_while_sampling(window):
        run_until(lambda: {thread.name for thread in sampled} == {"nowcast", "places-rain"})
        assert len(window.radar.entries) > 1
        watch(window, alive)
        window.close()
        run_until(lambda: not hasattr(window, "layers"))

    close_while_sampling(open_window())
    collect(lambda: not alive)
    held = bool(alive)
    freed.set()
    run_until(lambda: not any(thread.is_alive() for thread in sampled))
    assert set(sampled.values()) == {1}
    assert not held


def test_closing_stops_the_wind_of_the_place(open_window):
    """Its request would hold the line below the nowcast."""
    window = open_window()
    watch = window.details.watch
    window.close()
    run_until(lambda: not hasattr(window, "layers"))
    assert watch._stopped


def test_late_answers_find_no_widgets(open_window, app, capfd):
    """The application's objects, the portal, the radar and the renderer
    answer to a window that is closed."""
    window = open_window()
    location, source, renderer = window.location, window.source, window.radar.renderer
    window.close()
    run_until(lambda: closing.closed(window))
    run_until(lambda: not hasattr(window, "layers"))
    assert source.store.closed  # its worker leaves the cache alone (issue #191)
    location.emit("changed", 52.0, 13.0, 10.0)
    location.emit("failed", "refused")
    source.emit("changed")
    source.emit("failed", "offline", True)
    source.notify("stale")
    app.warnings.emit("changed")
    app.warnings.notify("outdated")
    app.data_saver.notify("saving")
    renderer._ready("frame")
    window.notify("suspended")
    window.show_toast("Late")
    assert "Traceback" not in capfd.readouterr().err


def test_closing_lets_go_of_every_signal_of_the_warnings(open_window, app, monkeypatch):
    """One method listens to two of them."""
    asked = []
    original = window_module.Window._update_warnings
    monkeypatch.setattr(
        window_module.Window,
        "_update_warnings",
        lambda self, *args: (asked.append(args), original(self, *args)),
    )
    window = open_window()
    asked.clear()
    app.warnings.emit("changed")
    app.warnings.notify("outdated")
    assert len(asked) == 2
    window.close()
    run_until(lambda: not hasattr(window, "layers"))
    asked.clear()
    app.warnings.emit("changed")
    app.warnings.notify("outdated")
    assert not asked


def test_closing_a_window_leaves_the_next_one_working(open_window, app):
    """Opened at once: the old window is not emptied yet."""
    old = open_window()
    old.close()
    window = open_window()
    assert window is not old
    run_until(lambda: closing.closed(old) and not hasattr(old, "layers"))
    assert "window" in app.warnings._holders
    assert window.source._active
    window.show_toast("Here")
    window.selection.select("berlin")
    assert window.selection.selected == "berlin"


def test_a_window_that_is_hidden_stays_whole(open_window):
    window = open_window()
    window.set_visible(False)
    for _ in range(50):
        GLib.MainContext.default().iteration(False)
    assert not closing.closed(window)
    window.present()
    run_until(window.get_mapped)
    assert window.source._active
    assert window.layers.radar


def test_a_name_that_arrives_after_its_window_is_saved(open_window, monkeypatch, tmp_path):
    """And next to what was changed meanwhile, not over it."""
    path = tmp_path / "places.json"
    answer = threading.Event()

    def reverse(*_position):
        answer.wait(5)
        return "Mainz"

    monkeypatch.setattr(GEOCODER, "reverse", reverse)
    monkeypatch.setattr(window_module, "PlaceStore", lambda *_, **__: PlaceStore(path))
    window = open_window()
    window.namer._enabled = True
    window.place_actions.add_at(50.0, 8.27)
    window.close()
    run_until(lambda: not hasattr(window, "layers"))
    PlaceStore(path).add(53.55, 10.0, default_name="Hamburg")
    answer.set()

    def names():
        saved = json.loads(path.read_text())
        return [place.get("default_name") for place in saved["places"]]

    run_until(lambda: "Mainz" in names())
    assert names() == [None, "Mainz", "Hamburg"]


def test_a_place_store_is_freed(tmp_path):
    """The watcher of the notifications reads a new one at every check."""
    path = tmp_path / "places.json"
    path.write_text(json.dumps({"version": 1, "default": "berlin", "places": [BERLIN]}))
    alive = {"store": True}
    store = PlaceStore(path)
    store.weak_ref(alive.clear)
    del store
    collect(lambda: not alive)
    assert not alive
