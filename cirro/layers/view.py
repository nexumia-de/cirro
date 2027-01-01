"""One shown map layer: its time steps, and the image for the visible
area and the selected time, drawn by a texture layer on the map.

Images are fetched in worker threads, kept as textures in memory (a few,
cirro/layers/memory.py) and as PNG on disk (cirro/layers/cache.py).
Capabilities are refreshed while the layer is shown, so the time steps
move on."""

import logging
from datetime import UTC, datetime, timedelta

import gi

gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, GObject  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro.geoserver import demo, wms  # noqa: E402
from cirro.geoserver.timeaxis import latest_at, overlay_time, usable  # noqa: E402
from cirro.layers import catalogue, geometry  # noqa: E402
from cirro.layers.memory import BASE_LIMIT, OVERLAY_LIMIT, ImageMemory  # noqa: E402
from cirro.layers.retries import Retries  # noqa: E402
from cirro.radar_layer import RadarLayer  # noqa: E402

log = logging.getLogger(__name__)

# Timeless layers (warnings) are fetched again after this long.
TIMELESS_TTL = timedelta(minutes=5)
# From the window's return to the request for new steps.
RESUME_DELAY = timedelta(seconds=5)


def refresh_after(axis):
    """How often the time steps are read again: often for nowcasts."""
    if axis is None:
        return timedelta(minutes=5)
    return timedelta(minutes=5) if axis.step <= timedelta(minutes=15) else timedelta(minutes=30)


class LayerView(GObject.Object):
    """`steps-changed` when the time steps changed; `image` when an image
    arrived (to check readiness while playing); `failed` with a message;
    `stalled` when the step playback needs next is given up after asking
    for it again (`set_time()` and `retry()` start anew)."""

    __gsignals__ = {
        "steps-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "image": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "failed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "stalled": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, layer, variant_index, viewport, cache, executor):
        super().__init__()
        self.layer = layer
        self.variant_index = variant_index
        self.variant = layer.variant(variant_index)
        self._cache = cache
        self._executor = executor
        self.drawing = self._make_drawing(viewport)
        self.drawing.set_opacity(layer.alpha)
        self.caps = None
        self.steps = []
        self._known = False  # steps-changed was emitted once
        self._missing = set()  # steps the server had no data for
        self._time = None
        self._ahead: tuple[datetime, ...] = ()  # the steps playback needs next
        self._view = None
        self._active = True
        # url → (texture, bounds, fetched at)
        self._memory = ImageMemory(BASE_LIMIT if layer.role == catalogue.BASE else OVERLAY_LIMIT)
        self._pending = {}  # url → its future
        self._retries = Retries(weakly(self._ask_again))
        self._failed = False
        self._closed = False
        self._timer = 0
        self._shown = None  # what was drawn last
        self._load_capabilities()

    # What a subclass changes: what is drawn, how it is fetched.
    needs_view = True

    def _make_drawing(self, viewport):
        return RadarLayer(viewport)

    def _job(self, url, time_):
        cache = None if self.timeless else self._cache
        return lambda: _load(url, cache)

    def _present(self, result, bounds):
        self.drawing.set_frame(result, bounds)

    def _bytes(self, result):
        """About how much memory a result of `_job` takes."""
        return result.get_width() * result.get_height() * 4

    @property
    def name(self):
        return self.variant.wms[0]

    @property
    def failed(self):
        """A request for this layer failed; cleared by an image that loads
        or by `retry()`, not by capabilities that load later."""
        return self._failed

    @property
    def timeless(self):
        return self.caps is not None and self.caps.axis is None

    # Time steps

    def _load_capabilities(self):
        future = self._executor.submit(wms.fetch_capabilities, self.name)
        _when_done(future, self._on_capabilities)

    def _on_capabilities(self, future):
        if self._closed:
            return GLib.SOURCE_REMOVE
        try:
            self.caps = future.result()
        except Exception as error:  # network, parsing
            log.warning("%s: capabilities: %s", self.name, error)
            self._fail(str(error))
            self._schedule(timedelta(minutes=1))
            return GLib.SOURCE_REMOVE
        self._update_steps()
        self._schedule(refresh_after(self.caps.axis))
        self._show()
        return GLib.SOURCE_REMOVE

    def _schedule(self, delay):
        if self._timer:
            GLib.source_remove(self._timer)
        self._timer = GLib.timeout_add_seconds(int(delay.total_seconds()), self._on_timer)

    def refresh_soon(self):
        """After an absence: the timer stood still while the phone slept.
        Not at once, the network needs a moment to come back."""
        self._schedule(RESUME_DELAY)

    def _on_timer(self):
        self._timer = 0
        if self.timeless:
            self._memory.keep(())
        self._load_capabilities()
        return GLib.SOURCE_REMOVE

    def _update_steps(self, now=None):
        now = now or demo.now()
        axis = self.caps.axis
        if axis is None:
            steps = []
        else:
            first = now - self.layer.past - axis.step
            steps = axis.times(first, axis.last or now)
            if not steps and axis.last:
                steps = axis.times(axis.last - axis.step * 24, axis.last)
            steps = usable(steps, self.caps.reference_time, self.variant.lead, self.variant.every)
            steps = [t for t in steps if t not in self._missing]
        if steps != self.steps or not self._known:
            self._known = True
            self.steps = steps
            self.emit("steps-changed")

    def now_index(self, now=None):
        return latest_at(self.steps, now or demo.now())

    def nearest(self, time_):
        """The step to show for a time of the base layer
        (timeaxis.overlay_time); None hides the layer."""
        if self.caps is None or self.caps.axis is None or not self.steps or time_ is None:
            return None
        # Only the layer's own window: the server does not keep every
        # time it advertises (docs/data-sources.md, section 11).
        return overlay_time(self.steps, self.caps.axis.step, time_)

    # Images

    @property
    def time(self):
        return self._time

    def set_time(self, time_, ahead=()):
        """Show the step `time_`; `ahead` are the steps playback needs
        next, which are fetched too."""
        self._time = time_
        self._ahead = tuple(ahead)
        self._retries.reset()
        self._show()

    def set_view(self, view):
        before = self._view
        # Recorded images cover one fixed area (store screenshots).
        recorded = demo.active() and view is not None
        self._view = geometry.View(*demo.area()) if recorded else view
        if self._view != before:
            self._retries.reset()
        self._show()
        if self.needs_view and self._view != before:
            # What is drawn stays drawn until the new area's image is in.
            self._memory.keep(self._needed())

    def set_active(self, active):
        """Out of sight only the image shown stays in memory; seen again,
        the steps playback needs next come back from the disk. The
        image shown is not asked for here, however old: after a sleep the
        network needs a moment to come back (`refresh_soon()`)."""
        if active == self._active:
            return
        self._active = active
        self._retries.reset()
        needed = self._needed()
        if active:
            self._fetch_ahead(needed)
        else:
            self._cancel_except(needed)
            self._memory.keep(needed)

    def _url(self, time_, view):
        return wms.map_url(
            self.variant.wms,
            view.bbox,
            view.size,
            None if self.timeless else time_,
            self.variant.style,
            self.variant.cql,
            self.caps.reference_time,
            self.variant.dims,
        )

    @property
    def _drawable(self):
        return self.caps is not None and (self._view is not None or not self.needs_view)

    def _wanted(self):
        """URL of the image to show now, or None."""
        if not self._drawable or (not self.timeless and self._time is None):
            return None
        return self._url(self._time, self._view)

    def _needed(self):
        """URL → time step of the image to show now, then of those that
        playback needs next."""
        url = self._wanted()
        if url is None:
            return {}
        needed = {url: self._time}
        if self._active and not self.timeless:
            for time_ in self._ahead:
                if time_ not in self._missing:
                    needed[self._url(time_, self._view)] = time_
        return needed

    def _show(self):
        needed = self._needed()
        self._cancel_except(needed)
        url = next(iter(needed), None)
        if url is None:
            if self.caps is not None and not self.timeless:
                self.drawing.set_visible(False)
            return
        self.drawing.set_visible(True)
        hit = self._memory.get(url)
        if hit and self.timeless and datetime.now(UTC) - hit[2] > TIMELESS_TTL:
            hit = None
        if hit:
            # Not by the URL: a refreshed timeless layer has the same one.
            if hit[0] is not self._shown:
                self._shown = hit[0]
                self._present(hit[0], hit[1])
        else:
            self._request(url, self._time, self._view)
        self._fetch_ahead(needed)

    def _fetch_ahead(self, needed):
        """Requests what is missing of `_needed()` but the image to show."""
        for url, time_ in list(needed.items())[1:]:
            if url not in self._memory and not self._retries.given_up(url):
                self._request(url, time_, self._view)

    def _ask_again(self):
        self._fetch_ahead(self._needed())

    def ready(self, time_):
        return self._drawable and self._url(time_, self._view) in self._memory

    def _request(self, url, time_, view):
        if url in self._pending:
            return
        future = self._executor.submit(self._job(url, time_))
        self._pending[url] = future
        _when_done(future, self._on_image, url, time_, view)

    def _cancel_except(self, needed):
        """Forget the requests still queued for images nobody waits for
        any more (the map moved on, the user scrubs); running ones end."""
        for url in [url for url in self._pending if url not in needed]:
            if self._pending[url].cancel():
                del self._pending[url]

    def _on_image(self, url, time_, view, future):
        # A cancelled one left `_pending` already, maybe for a new one.
        if future.cancelled():
            return GLib.SOURCE_REMOVE
        self._pending.pop(url, None)
        if self._closed:
            return GLib.SOURCE_REMOVE
        try:
            result = future.result()
        except Exception as error:
            log.warning("%s: image: %s", self.name, error)
            if wms.missing_step(error) and time_ is not None:
                # The axis promised a step the server can't draw: drop it.
                self._missing.add(time_)
                self._update_steps()
                return GLib.SOURCE_REMOVE
            if url == self._wanted():
                self._fail(str(error))
            else:
                self._failed_ahead(url)
            return GLib.SOURCE_REMOVE
        self._failed = False
        self._retries.loaded(url)
        needed = self._needed()
        if url not in needed and (not self._active or (self.needs_view and view != self._view)):
            return GLib.SOURCE_REMOVE  # it is on the disk, should it be wanted again
        bounds = view.bounds if view is not None else None
        entry = (result, bounds, datetime.now(UTC))
        self._memory.put(url, entry, self._bytes(result), needed)
        if url == self._wanted():
            self._show()
        self.emit("image")
        return GLib.SOURCE_REMOVE

    def _failed_ahead(self, url):
        """Playback selects nothing while it waits for the next step, so
        nothing else would ask for that one again."""
        ahead = list(self._needed())[1:]
        if url not in ahead:
            return
        self._retries.failed(url)
        if url == ahead[0] and self._retries.given_up(url):
            self.emit("stalled")

    def _fail(self, message):
        if not self._failed:
            self._failed = True
            self.emit("failed", message)

    def retry(self):
        self._failed = False
        self._retries.reset()
        if self.caps is None:
            self._load_capabilities()
        else:
            self._show()

    def close(self):
        self._closed = True
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        self._retries.reset()
        self._cancel_except(())
        self._memory.keep(())


def _when_done(future, method, *args):
    """Calls `method(*args, future)` on the main thread. A request that
    still runs does not hold the view of `method` once that is closed."""
    call = weakly(method)
    future.add_done_callback(
        lambda f: GLib.idle_add(call, *args, f, priority=GLib.PRIORITY_DEFAULT)
    )


def _load(url, cache):
    """Worker thread: PNG from the disk cache or the server → texture."""
    data = cache.get(url) if cache else None
    if data is None:
        data = wms.fetch_map(url)
        if cache:
            cache.put(url, data)
    return Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
