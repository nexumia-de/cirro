"""The wind measured at DWD's stations, fetched in a worker thread and
kept for the line below the nowcast (cirro/place_details.py, issue #59).

The worker holds no widget (docs/radar-architecture.md, closed windows):
the Job knows the watch only through a weak reference, and the answer
finds the widget on the main thread while that lives."""

import logging
from datetime import UTC, datetime, timedelta

from phosh_toolkit.widgets import weakly

from cirro.geoserver import wfs, wms
from cirro.polling import Job

log = logging.getLogger(__name__)

WIND_LAYER, WIND_FIELD = "RBSN_FF", "SPEED"
# Measurements are hourly; look again this often, and after a failure.
REFRESH = timedelta(minutes=20)
RETRY = timedelta(minutes=5)


def latest_wind():
    """(stations, measurement time) of the newest hour."""
    caps = wms.fetch_capabilities(WIND_LAYER)
    measured = caps.axis.last
    return wfs.fetch(WIND_LAYER, WIND_FIELD, measured), measured


class WindWatch:
    def __init__(self, changed, live=True, fetch=latest_wind):
        """`changed()`, a bound method, is called on the main thread when
        new measurements are in, while its object lives. `live`: fetch
        at all (not with recorded demo data)."""
        self._changed = weakly(changed)
        self._live = live
        self._fetch = fetch
        self.wind = None  # (stations, measured, fetched at)
        self._loading = Job("wind", self._loaded)
        self._tried = None  # start of the last fetch
        self._stopped = False

    def want(self, often=False):
        """Fetch if the measurements are missing or older than `REFRESH`.
        `often`: the caller asks with each radar frame, so a failed fetch
        waits for `RETRY`."""
        now = datetime.now(UTC)
        if (
            not self._live
            or self._stopped
            or self._loading
            or (self.wind is not None and now - self.wind[2] <= REFRESH)
        ):
            return
        if often and self._tried is not None and now - self._tried <= RETRY:
            return
        self._load()

    def stop(self):
        """The window is closed for good: fetch nothing more, and an
        answer on its way is dropped."""
        self._stopped = True

    def _load(self):
        self._tried = datetime.now(UTC)
        self._loading.start(_work, self._fetch)

    def _loaded(self, result):
        if self._stopped:
            return
        if result is not None:
            self.wind = result
        self._changed()


def _work(fetch):
    try:
        stations, measured = fetch()
    except Exception as error:  # network, server
        log.warning("wind: %s", error)
        return None
    return stations, measured, datetime.now(UTC)
