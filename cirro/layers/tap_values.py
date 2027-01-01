"""The values of the shown layers under a tapped point."""

import logging

from gi.repository import GLib
from phosh_toolkit.widgets import weakly

from cirro.geoserver import wms
from cirro.layers import info
from cirro.layers.answers import when_done
from cirro.layers.station_view import StationView
from cirro.time_text import clock

log = logging.getLogger(__name__)


class TapValues:
    def __init__(self, executor):
        self._executor = executor
        self._closed = False

    def close(self):
        self._closed = True

    def ask(self, views, latitude, longitude, method, limit):
        """method(layer title, value and time) for each of up to `limit`
        of `views` that can tell their value under a point. Returns
        whether any was asked. `method` is a bound method; its object,
        which may lead to the map, is not held by a running request."""
        tell = weakly(method)
        asked = 0
        for view in views:
            if asked >= limit:
                break
            if view.layer.value is None or view.caps is None:
                continue
            if isinstance(view, StationView):
                asked += self._ask_station(view, latitude, longitude, tell)
            else:
                asked += self._ask_server(view, latitude, longitude, tell)
        return asked > 0

    def _ask_station(self, view, latitude, longitude, tell):
        """The measurements are here already. Returns whether there is one."""
        text = view.describe_at(latitude, longitude)
        if not text:
            return False
        GLib.idle_add(
            weakly(self._tell),
            tell,
            view.layer,
            view.time,
            text,
            priority=GLib.PRIORITY_DEFAULT,
        )
        return True

    def _ask_server(self, view, latitude, longitude, tell):
        """Returns whether a request was made."""
        time_ = None if view.timeless else view.time
        if not view.timeless and time_ is None:
            return False
        url = wms.feature_info_url(
            view.variant.wms,
            latitude,
            longitude,
            time_,
            view.variant.cql,
            view.caps.reference_time,
            view.layer.value.fields,
            view.variant.dims,
        )
        future = self._executor.submit(wms.fetch_feature_info, url)
        when_done(future, self._on_features, tell, view.layer, time_)
        return True

    def _on_features(self, tell, layer, time_, future):
        if self._closed:
            return GLib.SOURCE_REMOVE
        try:
            text = info.describe(layer.value, future.result())
        except Exception as error:
            log.warning("%s: value: %s", layer.id, error)
            text = None
        if text:
            self._tell(tell, layer, time_, text)
        return GLib.SOURCE_REMOVE

    def _tell(self, tell, layer, time_, text):
        if not self._closed:
            when = f" · {clock(time_)}" if time_ is not None else ""
            tell(layer.title, f"{text}{when}")
        return GLib.SOURCE_REMOVE
