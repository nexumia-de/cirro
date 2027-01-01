"""The map layers shown at a time: one base layer (the radar, or a DWD
layer with its own time steps) and any number of overlays, which follow
the base layer's time. Keeps the map's source note in step with them
and remembers the choice (docs/map-layers.md). A new start opens with
the radar, whatever base layer was shown last; the overlays come back
(issue #150). The base layer's legend, the values under a tap and the
map's area are in base_legend.py, tap_values.py and map_area.py."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timedelta

from gi.repository import GObject
from phosh_toolkit.widgets import weakly

from cirro.attribution import MapAttribution
from cirro.geoserver import demo, timeaxis
from cirro.layers import catalogue, settings
from cirro.layers.base_legend import BaseLegend
from cirro.layers.cache import ImageCache
from cirro.layers.map_area import MapArea
from cirro.layers.station_view import StationView
from cirro.layers.tap_values import TapValues
from cirro.layers.view import LayerView

# Steps fetched ahead of the selected one, for playback.
PREFETCH = 4


@dataclass(frozen=True)
class Step:
    """A time bar entry of a DWD base layer (cirro/timebar.py)."""

    valid_time: datetime
    forecast: bool


class LayerManager(GObject.Object):
    """`changed` when the base layer or its time steps changed (the time
    bar is set up again); `legend` when the base layer's legend is known
    (None: the radar's own, or none); `overlays` when an overlay was
    switched on or off or chose another variant; `ready` when an image
    arrived; `failed` with the layer title; `stalled` when the base
    layer's step after the one shown is given up."""

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "legend": (GObject.SignalFlags.RUN_FIRST, None, (object,)),
        "overlays": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "ready": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "failed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
        "stalled": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    def __init__(self, simple_map, radar_layer, pins, persist=True, attribution=None):
        """`persist`: read and save the choice (not with recorded demo
        data, which screenshots use). `attribution`: the map's source
        note (cirro/attribution.py), told which layers are shown."""
        super().__init__()
        self._map = simple_map.get_map()
        self._attribution = attribution or MapAttribution(simple_map.get_license())
        self._viewport = simple_map.get_viewport()
        self._radar_layer = radar_layer
        self._pins = pins
        self._executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="layers")
        self._cache = ImageCache()
        self._area = MapArea(simple_map, weakly(self._set_view))
        self._legend = BaseLegend(self._executor, weakly(self._show_legend))
        self._values = TapValues(self._executor)
        self._persist = persist
        self.base_id: str
        self.base_variant: int
        self.base_id, self.base_variant = catalogue.RADAR, 0
        overlays = settings.load()[2] if persist else {}
        self.base = None  # LayerView of a DWD base layer
        self.overlays = {}  # id → LayerView
        self._time = None
        self._set_base(self.base_id, self.base_variant, save=False)
        for layer_id, variant in overlays.items():
            self.set_overlay(layer_id, True, variant, save=False)
        self._update_credits()

    def close(self):
        """The window is closed for good: no more timers, requests and
        worker threads; answers on their way find nobody."""
        for part in (self._area, self._legend, self._values):
            part.close()
        for view in self.views():
            view.close()
        self._executor.shutdown(wait=False, cancel_futures=True)

    # Choice

    @property
    def radar(self):
        return self.base_id == catalogue.RADAR

    def set_base(self, layer_id, variant=0):
        self._set_base(layer_id, variant)

    def _set_base(self, layer_id, variant, save=True):
        if self.base is not None:
            self._drop(self.base)
            self.base = None
        layer = catalogue.get(layer_id)
        if layer is None or layer.role != catalogue.BASE:
            layer_id, variant = catalogue.RADAR, 0
        self.base_id, self.base_variant = layer_id, variant
        self._radar_layer.set_visible(self.radar)
        if not self.radar:
            self.base = self._add(layer, variant, behind=self._radar_layer)
            self.base.connect("steps-changed", lambda *_: self.emit("changed"))
            self.base.connect("stalled", lambda *_: self.emit("stalled"))
        self._load_legend()
        self._update_credits()
        if save:
            self._save()
        self.emit("changed")

    def set_overlay(self, layer_id, enabled, variant=0, save=True):
        layer = catalogue.get(layer_id)
        if layer is None or layer.role != catalogue.OVERLAY:
            return
        old = self.overlays.pop(layer_id, None)
        if old is not None:
            self._drop(old)
        if enabled:
            view = self._add(layer, variant, behind=self._pins)
            view.connect("steps-changed", lambda v: self._follow_one(v))
            self.overlays[layer_id] = view
            self._follow_one(view)
        self._update_credits()
        if save:
            self._save()
        self.emit("overlays")

    def _save(self):
        if not self._persist:
            return
        settings.save(
            self.base_id, self.base_variant, {k: v.variant_index for k, v in self.overlays.items()}
        )

    def _add(self, layer, variant, behind):
        kind = StationView if layer.source == "wfs" else LayerView
        view = kind(layer, variant, self._viewport, self._cache, self._executor)
        self._map.insert_layer_behind(view.drawing, behind)
        view.connect("failed", lambda v, message: self.emit("failed", v.layer.title))
        view.connect("image", lambda *_: self.emit("ready"))
        area = self._area.current()
        if area:
            view.set_view(area)
        return view

    def _drop(self, view):
        view.close()
        self._map.remove_layer(view.drawing)

    def views(self):
        return ([self.base] if self.base else []) + list(self.overlays.values())

    # Time

    def steps(self):
        """(time bar entries, the "now" step) of the DWD base layer; the
        "now" step is None when every step is in the future."""
        if self.base is None or not self.base.steps:
            return [], None
        now = demo.now()
        steps = [Step(t, t > now) for t in self.base.steps]
        if self.base.steps[0] > now:
            return steps, None
        return steps, self.base.steps[self.base.now_index(now)]

    @property
    def daily(self):
        axis = self.base.caps.axis if self.base and self.base.caps else None
        return axis is not None and axis.step >= timedelta(days=1)

    @property
    def updated(self):
        """When the DWD base layer's data is from, or None."""
        if self.base is None or self.base.caps is None:
            return None
        return timeaxis.updated(self.base.steps, self.base.caps.reference_time, demo.now())

    def show(self, index):
        """Show step `index` of the DWD base layer (and overlays at it)."""
        if self.base is None or not self.base.steps:
            return
        index = min(max(index, 0), len(self.base.steps) - 1)
        ahead = self.base.steps[index + 1 : index + 1 + PREFETCH]
        self.base.set_time(self.base.steps[index], ahead)
        self.follow(self.base.steps[index])

    def ready(self, index):
        if self.base is None or not self.base.steps:
            return True
        index = min(max(index, 0), len(self.base.steps) - 1)
        return self.base.ready(self.base.steps[index])

    def follow(self, time_):
        """Overlays at the time the base layer shows."""
        self._time = time_
        for view in self.overlays.values():
            self._follow_one(view)

    def _follow_one(self, view):
        if view.caps is None:
            return
        if view.timeless:
            view.set_time(None)
            return
        if self._time is None:
            return
        view.set_time(view.nearest(self._time))

    # Map area

    def _set_view(self, view):
        for layer_view in self.views():
            layer_view.set_view(view)

    def resized(self, *_):
        """The window changed size (GTK widgets don't notify their own)."""
        self._area.moved()

    def set_active(self, active):
        """Whether the window can be seen."""
        for view in self.views():
            view.set_active(active)

    def refresh_soon(self):
        for view in self.views():
            view.refresh_soon()

    def retry(self):
        for view in self.views():
            view.retry()

    # Source note, legend, value at a point

    def _update_credits(self):
        credits = []
        for view in self.views():
            for credit in view.layer.credits:
                if credit not in credits:
                    credits.append(credit)
        self._attribution.set_layers(bool(self.views()), credits)

    def _load_legend(self):
        if self.base is None:
            self._legend.clear()
        else:
            self._legend.load(self.base.layer, self.base.variant)

    def _show_legend(self, legend):
        self.emit("legend", legend)

    def value_at(self, latitude, longitude, method, limit=2):
        """method(layer title, value and time) for each of up to `limit`
        shown layers that can tell their value under a point, the base
        layer first (cirro/layers/tap_values.py). Returns whether any was
        asked."""
        return self._values.ask(self.views(), latitude, longitude, method, limit)
