"""One shown map layer: its time steps, and the image for the visible
area and the selected time, drawn by a texture layer on the map.

Images are fetched in worker threads, kept as textures in memory (a
small LRU) and as PNG on disk (cirro/layers/cache.py). Capabilities are
refreshed while the layer is shown, so the time steps move on."""

import logging
from collections import OrderedDict
from datetime import UTC, datetime, timedelta

import gi

gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, GObject  # noqa: E402

from cirro.layers import demo, wms  # noqa: E402
from cirro.layers.timeaxis import latest_at, overlay_time, usable  # noqa: E402
from cirro.radar_layer import RadarLayer  # noqa: E402

log = logging.getLogger(__name__)

MEMORY = 48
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
    arrived (to check readiness while playing); `failed` with a message."""

    __gsignals__ = {
        "steps-changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "image": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "failed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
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
        self._view = None
        self._memory = OrderedDict()  # url → (texture, bounds, fetched at)
        self._pending = set()
        self._time_of = {}  # url → its time step
        self._failed = False
        self._closed = False
        self._timer = 0
        self._shown_url = None
        self._load_capabilities()

    # What a subclass changes: what is drawn, how it is fetched.
    needs_view = True

    def _make_drawing(self, viewport):
        return RadarLayer(viewport)

    def _job(self, url):
        cache = None if self.timeless else self._cache
        return lambda: _load(url, cache)

    def _present(self, result, bounds):
        self.drawing.set_frame(result, bounds)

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
        future.add_done_callback(
            lambda f: GLib.idle_add(self._on_capabilities, f, priority=GLib.PRIORITY_DEFAULT)
        )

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
            self._memory.clear()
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

    def set_time(self, time_):
        self._time = time_
        self._show()

    def set_view(self, view):
        # Recorded images cover one fixed area (store screenshots).
        self._view = demo.view() if demo.active() and view is not None else view
        self._show()

    def _url(self, time_, view):
        url = wms.map_url(
            self.variant.wms,
            view.bbox,
            view.size,
            None if self.timeless else time_,
            self.variant.style,
            self.variant.cql,
            self.caps.reference_time,
            self.variant.dims,
        )
        if time_ is not None:
            self._time_of[url] = time_
        return url

    def _wanted(self):
        """URL of the image to show now, or None."""
        if self.caps is None or (self._view is None and self.needs_view):
            return None
        if not self.timeless and self._time is None:
            return None
        return self._url(self._time, self._view)

    def _show(self):
        url = self._wanted()
        if url is None:
            if self.caps is not None and not self.timeless:
                self.drawing.set_visible(False)
            return
        self.drawing.set_visible(True)
        hit = self._memory.get(url)
        if hit and self.timeless and datetime.now(UTC) - hit[2] > TIMELESS_TTL:
            hit = None
        if hit:
            self._memory.move_to_end(url)
            if url != self._shown_url:
                self._shown_url = url
                self._present(hit[0], hit[1])
            return
        self._request(url, self._view)

    def ready(self, time_):
        if self.caps is None or (self._view is None and self.needs_view):
            return False
        return self._url(time_, self._view) in self._memory

    def prefetch(self, times):
        if self.caps is None or (self._view is None and self.needs_view) or self.timeless:
            return
        for time_ in times:
            url = self._url(time_, self._view)
            if url not in self._memory:
                self._request(url, self._view)

    def _request(self, url, view):
        if url in self._pending:
            return
        self._pending.add(url)
        future = self._executor.submit(self._job(url))
        future.add_done_callback(
            lambda f: GLib.idle_add(self._on_image, url, view, f, priority=GLib.PRIORITY_DEFAULT)
        )

    def _on_image(self, url, view, future):
        self._pending.discard(url)
        if self._closed:
            return GLib.SOURCE_REMOVE
        try:
            texture = future.result()
        except Exception as error:
            log.warning("%s: image: %s", self.name, error)
            time_ = self._time_of.pop(url, None)
            if wms.missing_step(error) and time_ is not None:
                # The axis promised a step the server can't draw: drop it.
                self._missing.add(time_)
                self._update_steps()
                return GLib.SOURCE_REMOVE
            if url == self._wanted():
                self._fail(str(error))
            return GLib.SOURCE_REMOVE
        self._failed = False
        bounds = view.bounds if view is not None else None
        self._memory[url] = (texture, bounds, datetime.now(UTC))
        while len(self._memory) > MEMORY:
            self._memory.popitem(last=False)
        if url == self._wanted():
            self._show()
        self.emit("image")
        return GLib.SOURCE_REMOVE

    def _fail(self, message):
        if not self._failed:
            self._failed = True
            self.emit("failed", message)

    def retry(self):
        self._failed = False
        if self.caps is None:
            self._load_capabilities()
        else:
            self._show()

    def close(self):
        self._closed = True
        if self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0
        self._memory.clear()


def _load(url, cache):
    """Worker thread: PNG from the disk cache or the server → texture."""
    data = cache.get(url) if cache else None
    if data is None:
        data = wms.fetch_map(url)
        if cache:
            cache.put(url, data)
    return Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
