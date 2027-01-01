"""The legend of the base layer: asks the server for it and remembers
the answers, by WMS name and style."""

import logging

from gi.repository import GLib

from cirro.geoserver import wms
from cirro.layers import legend_data
from cirro.layers.answers import when_done

log = logging.getLogger(__name__)


class BaseLegend:
    def __init__(self, executor, show):
        """`show(legend)`: the legend to show now; None while it loads,
        when it failed and for the radar, which has its own."""
        self._executor = executor
        self._show = show
        self._known = {}  # (WMS name, style) → legend, None after a failure
        self._variant = None  # of the base layer shown, None: the radar
        self._closed = False

    def clear(self):
        """The radar is the base layer."""
        self._variant = None
        self._show(None)

    def load(self, layer, variant):
        self._variant = variant
        name = variant.wms[0]
        key = (name, variant.style)
        if key in self._known:
            self._show(self._known[key])
            return
        self._show(None)
        future = self._executor.submit(wms.fetch_legend, name, variant.style)
        when_done(future, self._on_legend, key, layer, variant)

    def close(self):
        self._closed = True

    def _on_legend(self, key, layer, variant, future):
        if self._closed:
            return GLib.SOURCE_REMOVE
        try:
            legend = legend_data.parse(future.result(), layer.legend)
        except Exception as error:
            log.warning("%s: legend: %s", key[0], error)
            legend = None
        if legend and layer.unit:
            legend = legend_data.Legend(legend.kind, legend.entries, layer.unit)
        self._known[key] = legend
        if self._variant == variant:
            self._show(legend)
        return GLib.SOURCE_REMOVE
