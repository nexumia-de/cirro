"""How many decoded layer images stay in memory, and which requests are
still sent, while the user scrubs, pans and leaves the app (issue #187).
The manager and its views are the real ones; a stand-in for the thread
pool runs the requests when the test says so, and the server answers
with one recorded size. Textures are counted when GObject frees them,
so a reference kept anywhere shows. What this does not show: the
process's memory on a phone, where the GPU keeps its own copy."""

from concurrent.futures import Future
from datetime import UTC, datetime, timedelta

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Shumate", "1.0")
from gi.repository import Gdk, GLib, Gtk, Shumate  # noqa: E402

from cirro.geoserver import wms  # noqa: E402
from cirro.geoserver.timeaxis import Interval, TimeAxis  # noqa: E402
from cirro.layers import geometry, manager, retries, view  # noqa: E402
from cirro.radar_layer import RadarLayer  # noqa: E402
from tests.main_loop import run_pending  # noqa: E402

pytestmark = pytest.mark.skipif(not Gtk.init_check(), reason="no display")

SIDE = geometry.MAX_PIXELS
IMAGE = SIDE * SIDE * 4
MIB = 1024 * 1024
HOUR = timedelta(hours=1)


class Pool:
    """A ThreadPoolExecutor whose jobs run in `run()`, in this thread."""

    def __init__(self, *_args, **_kwargs):
        self.jobs = []

    def submit(self, job, *args):
        future = Future()
        self.jobs.append((future, job, args))
        return future

    def run(self, count=None):
        """Runs the next `count` jobs (default: all) and their answers."""
        while self.jobs and count != 0:
            future, job, args = self.jobs.pop(0)
            if not future.set_running_or_notify_cancel():
                continue
            count = None if count is None else count - 1
            try:
                future.set_result(job(*args))
            except Exception as error:
                future.set_exception(error)
            run_pending()
        run_pending()

    def waiting(self):
        return [job for future, job, _ in self.jobs if not future.cancelled()]

    def shutdown(self, **_kwargs):
        self.jobs.clear()


def png(shade):
    pixels = GLib.Bytes.new(bytes([shade, 0, 0, 255]) * (SIDE * SIDE))
    return (
        Gdk.MemoryTexture.new(SIDE, SIDE, Gdk.MemoryFormat.R8G8B8A8, pixels, SIDE * 4)
        .save_to_png_bytes()
        .get_data()
    )


class Server:
    def __init__(self):
        self.image = png(0)
        self.requests = []  # the time of each image asked for
        self.timeless = False
        self.failing = 0  # so many image requests fail from now on

    def capabilities(self, _name):
        now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
        span = Interval(now - 200 * HOUR, now + 200 * HOUR, HOUR)
        return wms.Capabilities(None if self.timeless else TimeAxis(intervals=(span,)))

    def map(self, url):
        self.requests.append(url)
        if self.failing:
            self.failing -= 1
            raise TimeoutError("timed out")
        return self.image


class Cache:
    """The disk cache."""

    def __init__(self):
        self._images = {}
        self.get, self.put = self._images.get, self._images.__setitem__


@pytest.fixture
def server(monkeypatch):
    server = Server()
    monkeypatch.setattr(wms, "fetch_capabilities", server.capabilities)
    monkeypatch.setattr(wms, "fetch_map", server.map)
    return server


@pytest.fixture
def alive(monkeypatch):
    """The decoded images that exist."""
    alive = set()
    load = view._load

    def counted(url, cache):
        texture = load(url, cache)
        number = object()
        alive.add(number)
        texture.weak_ref(alive.discard, number)
        return texture

    monkeypatch.setattr(view, "_load", counted)
    return alive


@pytest.fixture
def layers(server, monkeypatch):
    """The manager on a map; `layers.look(longitude)` moves the map."""
    monkeypatch.setattr(manager, "ThreadPoolExecutor", Pool)
    monkeypatch.setattr(manager, "ImageCache", Cache)
    monkeypatch.setattr(
        manager.LayerManager, "_load_legend", lambda self: self.emit("legend", None)
    )
    simple_map = Shumate.SimpleMap()
    viewport = simple_map.get_viewport()
    radar, pins = RadarLayer(viewport), Shumate.MarkerLayer(viewport=viewport)
    simple_map.add_overlay_layer(radar)
    simple_map.add_overlay_layer(pins)
    layers = manager.LayerManager(simple_map, radar, pins, persist=False)
    shown = [10.0]
    monkeypatch.setattr(layers._area, "current", lambda: geometry.view(51, shown[0], 6, SIDE, SIDE))

    def look(longitude):
        shown[0] = longitude
        layers._area.report()

    layers.look = look
    layers.pool = layers._executor
    yield layers
    layers.close()
    run_pending()


def base(layers, layer_id="temperature"):
    layers.set_base(layer_id)
    layers.pool.run()
    assert len(layers.base.steps) > 30
    return layers.base


def test_scrubbing_keeps_a_bounded_number_of_images(layers, alive):
    steps = base(layers).steps
    for index in range(len(steps)):
        layers.show(index)
        layers.pool.run()
        assert layers.ready(index)
    assert len(alive) * IMAGE <= 48 * MIB


def test_an_overlay_keeps_fewer_images_than_the_base_layer(layers, alive):
    layers.set_overlay("lightning", True)
    layers.pool.run()
    now = datetime.now(UTC)
    for hours in range(30):
        layers.follow(now - hours * HOUR)
        layers.pool.run()
    assert 0 < len(alive) * IMAGE <= 16 * MIB


def test_panning_drops_the_images_of_the_area_left(layers, alive):
    base(layers)
    layers.show(3)
    layers.pool.run()
    layers.look(12.0)
    layers.pool.run()
    # The step shown and the ones playback needs next, nothing else.
    assert len(alive) == 1 + manager.PREFETCH


def test_the_same_area_again_keeps_the_images(layers, alive):
    """A legend that comes or goes reports a new size, often the old one."""
    base(layers)
    for index in (3, 4, 5):
        layers.show(index)
        layers.pool.run()
    before = len(alive)
    layers.look(10.0)
    assert len(alive) == before and layers.ready(3)


def test_panning_cancels_the_requests_of_the_area_left(layers, server):
    base(layers)
    server.requests.clear()
    layers.show(3)
    for longitude in (11.0, 12.0, 13.0, 14.0):
        layers.look(longitude)
    assert len(layers.pool.waiting()) == 1 + manager.PREFETCH
    layers.pool.run()
    assert len(server.requests) == 1 + manager.PREFETCH
    assert layers.ready(3)


def test_an_answer_for_the_area_left_is_not_kept(layers, alive):
    base(layers)
    layers.show(3)
    layers.pool.run()
    layers.look(12.0)
    running, job, args = layers.pool.jobs.pop(0)
    running.set_running_or_notify_cancel()
    layers.look(13.0)
    layers.pool.run()
    before = len(alive)
    running.set_result(job(*args))
    del running
    run_pending()
    assert len(alive) == before
    assert layers.ready(3)


def test_coming_back_to_a_step_whose_request_was_cancelled(layers):
    base(layers)
    layers.show(3)
    layers.show(20)
    layers.show(3)
    layers.pool.run()
    assert layers.ready(3) and layers.ready(4)


def test_playback_goes_on_after_panning(layers):
    """Playback waits on `ready(next)` and selects nothing meanwhile."""
    base(layers)
    layers.show(3)
    layers.pool.run()
    layers.look(12.0)
    layers.pool.run()
    assert layers.ready(4)


@pytest.fixture
def stalled(layers, server, monkeypatch):
    """stalled(n): step 3 is shown, and of the requests playback needs
    after it the next `n` fail; those asked again wait for no clock.
    `stalled.times` counts how often playback was told to give up."""
    monkeypatch.setattr(retries, "DELAY", timedelta(0))

    def start(failing):
        base(layers)
        layers.connect("stalled", lambda *_: stalled.append(True))
        layers.show(3)
        layers.pool.run(1)
        server.requests.clear()
        server.failing = failing
        layers.pool.run()
        # The answers' timers, and what they ask for.
        while layers.pool.waiting():
            layers.pool.run()

    stalled = start.times = []
    return start


def test_a_failed_step_playback_needs_is_asked_for_again(layers, stalled):
    stalled(manager.PREFETCH)
    assert all(layers.ready(index) for index in range(3, 4 + manager.PREFETCH))
    assert not stalled.times


def test_a_step_that_keeps_failing_is_given_up(layers, server, stalled):
    stalled(1000)
    assert layers.ready(3) and not layers.ready(4)
    assert len(server.requests) == manager.PREFETCH * (1 + retries.RETRIES)
    assert stalled.times == [True]
    # Not the step shown: nothing to say while nobody plays.
    assert not layers.base.failed


@pytest.mark.parametrize("again", [lambda m: m.show(3), lambda m: m.retry()], ids=["play", "retry"])
def test_a_step_given_up_is_asked_for_again_by_the_user(layers, server, stalled, again):
    stalled(1000)
    server.failing = 0
    again(layers)
    layers.pool.run()
    assert layers.ready(4)


def test_a_failed_step_waits_before_it_is_asked_for_again(layers, server):
    base(layers)
    layers.show(3)
    layers.pool.run(1)
    server.failing = 1
    layers.pool.run()
    assert not layers.ready(4) and not layers.pool.waiting()
    assert layers.base._retries.waiting


@pytest.mark.parametrize(
    "leave", [lambda m: m.close(), lambda m: m.set_active(False)], ids=["closed", "out of sight"]
)
def test_nothing_is_asked_for_again_when_nobody_looks(layers, server, leave):
    base(layers)
    layers.show(3)
    layers.pool.run(1)
    server.failing = 1
    layers.pool.run()
    leave(layers)
    assert not layers.base._retries.waiting


def test_scrubbing_back_and_forth_keeps_the_next_step_ready(layers):
    steps = base(layers).steps
    for index in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 1, 5, 0, 7, 2, len(steps) - 1, 4):
        layers.show(index)
        layers.pool.run()
        assert layers.ready(index) and layers.ready(index + 1)


def test_out_of_sight_only_the_shown_images_stay(layers, alive, server):
    base(layers)
    layers.set_overlay("lightning", True)
    layers.pool.run()
    layers.show(3)
    layers.pool.run()
    layers.set_active(False)
    assert len(alive) == 2
    server.requests.clear()
    layers.set_active(True)
    layers.pool.run()
    # Ready for playback again, from the disk cache.
    assert layers.ready(3) and layers.ready(4)
    assert not server.requests


def test_closing_frees_the_images_not_shown(layers, alive):
    base(layers)
    layers.show(3)
    layers.pool.run()
    layers.close()
    assert len(alive) <= 1


def test_a_refreshed_layer_without_time_steps_is_drawn(layers, server):
    """Warnings: the same request, another answer five minutes later."""
    server.timeless = True
    layers.set_overlay("warnings", True)
    layers.pool.run()
    overlay = layers.overlays["warnings"]
    first = overlay.drawing._texture
    assert first is not None
    server.image = png(200)
    overlay._on_timer()
    layers.pool.run()
    assert overlay.drawing._texture is not first


def test_waking_up_asks_for_nothing_at_once(layers, server, monkeypatch):
    """The network needs a moment to come back: warnings older than five
    minutes wait for the layer's own refresh, else every unlock of the
    phone could say "Layer not available"."""
    server.timeless = True
    layers.set_overlay("warnings", True)
    layers.pool.run()
    layers.set_active(False)
    server.requests.clear()
    with monkeypatch.context() as asleep:
        asleep.setattr(view, "TIMELESS_TTL", timedelta(0))
        layers.set_active(True)
    layers.pool.run()
    assert not server.requests
