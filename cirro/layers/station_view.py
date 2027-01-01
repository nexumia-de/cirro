"""A station layer (WFS `dwd:RBSN_*`): the time steps come from the
layer's WMS capabilities like any other layer; the data is one GeoJSON
per time step for all stations, drawn by Cirro (station_layer.py)."""

from cirro.geoserver import wfs
from cirro.layers import info
from cirro.layers.station_layer import StationLayer
from cirro.layers.view import LayerView

# Rounded up: a station is an object with a few numbers and its name.
STATION_BYTES = 1024


class StationView(LayerView):
    needs_view = False

    def _make_drawing(self, viewport):
        value = self.layer.value
        kind = "wind" if value is not None and value.kind == "wind" else "value"
        unit = value.unit if value is not None and kind == "value" else ""
        decimals = value.decimals if value is not None else 0
        return StationLayer(viewport, kind, unit, decimals)

    def _url(self, time_, view):
        return wfs.features_url(self.name, time_)

    def _job(self, url, time_):
        name, field = self.name, self.layer.field
        return lambda: wfs.fetch(name, field, time_)

    def _present(self, result, bounds):
        self.stations = result
        self.drawing.set_stations(result)

    def _bytes(self, result):
        return len(result) * STATION_BYTES

    stations = ()

    def describe_at(self, latitude, longitude):
        """Text of the nearest shown station within 30 km, or None."""
        return info.station_text(self.layer.value, self.stations, latitude, longitude)
