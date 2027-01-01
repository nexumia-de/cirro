"""DMI's radar composite for places in Denmark (issue #11,
docs/decisions/dmi-radar.md): the full-range scans of the last hour from
DMI's STAC API, kept in a FrameStore with a disk cache.

DMI's terms ask mobile apps not to update continuously and never while
not active, so this source fetches at start, on Reload, and only while
the window shows when the last fetch is more than REFRESH_AFTER ago
(METERED_REFRESH_AFTER while saving mobile data). A local timer looks at
the clock for that and for the age of the newest scan (issue #190); it
stops with the window.

Same signals and properties as RadarSource, so the window can use either
(docs/data-sources.md, section 8)."""

import http.client
import json
import logging
import re
import urllib.error
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path

from gi.repository import GLib

from cirro import fetch
from cirro.frames import PAST, FrameStore
from cirro.polling import Job
from cirro.source_base import Source

log = logging.getLogger(__name__)

ITEMS_URL = "https://opendataapi.dmi.dk/v1/radardata/collections/composite/items"
DOWNLOAD_URL = "https://opendataapi.dmi.dk/v1/radardata/download/"
NAMES = re.compile(r"dk\.com\.\d{12}\.500_max\.h5")
# Full-range scans (240 km) every 10 min; the Doppler scans in between
# cover only 120 km around each radar.
SCAN_TYPE = "fullRange"
REFRESH_AFTER = timedelta(minutes=10)
# On a metered connection with "Save Mobile Data" on (issue #34), the
# interval the preference names.
METERED_REFRESH_AFTER = timedelta(minutes=15)
CHECK_EVERY = 60  # seconds
# Scans appear 8–13 min after their time; older than this is out of date.
STALE_AFTER = timedelta(minutes=40)
CACHE = Path(GLib.get_user_cache_dir()) / "cirro" / "dmi"


def _now():
    return datetime.now(UTC)


def _get(url):
    return fetch.get(url).body


def items_url(now):
    start = (now - PAST - timedelta(minutes=20)).strftime("%Y-%m-%dT%H:%M:%SZ")
    query = {"datetime": f"{start}/..", "limit": 40, "sortorder": "datetime,DESC"}
    return f"{ITEMS_URL}?{urllib.parse.urlencode(query, safe=':/,')}"


def scans(body):
    """STAC item list → [(file name, time)] of the full-range scans."""
    found = []
    for feature in json.loads(body).get("features", []):
        properties = feature.get("properties", {})
        name = feature.get("id", "")
        if properties.get("scanType") != SCAN_TYPE or not NAMES.fullmatch(name):
            continue
        when = datetime.fromisoformat(properties["datetime"].replace("Z", "+00:00"))
        found.append((name, when))
    return sorted(found, key=lambda item: item[1])


class DmiSource(Source):
    def __init__(self, store=None, now=_now, get=_get):
        super().__init__()
        self.store = store or FrameStore(CACHE, names=NAMES)
        self._now = now
        self._get = get
        self._active = False
        self._metered = False  # fetch less often
        self._fetched = None  # when the last fetch finished
        self.provider = "dmi"
        self._job = Job("dmi", self._finished)
        # Runs all the time while active: it also looks at the data's age,
        # so it is not the Timer of cirro/polling.py, set to the next poll.
        self._timer = 0

    def start(self):
        self._run(manual=False, load_cache=True)

    def set_active(self, active):
        if active == self._active:
            return
        self._active = active
        if active:
            self._timer = GLib.timeout_add_seconds(CHECK_EVERY, self._on_timer)
            self._check()
        else:
            GLib.source_remove(self._timer)
            self._timer = 0

    def _on_timer(self):
        self._check()
        return GLib.SOURCE_CONTINUE

    def _check(self):
        """Fetch when it is time, otherwise only look at the data's age.
        A running fetch does that itself when it finishes."""
        if self.loading:
            return
        wait = METERED_REFRESH_AFTER if self._metered else REFRESH_AFTER
        if self._fetched is None or self._now() - self._fetched > wait:
            self._run(manual=False)
        else:
            self._update_stale()

    def _update_stale(self):
        t0 = self.store.analysis_time
        stale = t0 is None or self._now() - t0 > STALE_AFTER
        if stale != self.stale:
            self.stale = stale

    def set_metered(self, metered):
        """Fetch less often on a metered connection; the next check of the
        timer goes by it."""
        self._metered = metered

    def refresh(self):
        self._run(manual=True)

    def stop(self):
        """The window is closed for good: fetch no more, and end a running
        refresh after the download it waits for."""
        self.set_active(False)
        self.store.close()

    def _run(self, manual, load_cache=False):
        if self._job.start(self._worker, manual, load_cache):
            self.loading = True

    def _worker(self, manual, load_cache):
        """(why the newest scan is missing or None, manual)."""
        if load_cache:
            try:
                self.store.load_cache(self._now())
            except Exception:
                log.exception("cannot load the DMI cache")
            if self.store.analysis_time:
                GLib.idle_add(self.emit, "changed", priority=GLib.PRIORITY_DEFAULT)
        try:
            return self._fetch(), manual
        except Exception as error:  # offline, or no list of scans
            log.warning("DMI refresh failed: %s", error)
            return str(error), manual

    def _fetch(self):
        """Add the listed scans the store does not have, newest first: the
        newest readable one decides how far back the timeline goes, and
        older ones, which prune() would drop again, are not downloaded
        (issue #203). Returns why the newest one is missing, None when it
        is there; raises when the service cannot be reached."""
        have = {e.name for e in self.store.timeline()}
        added = False
        errors = []  # of each scan looked at, None when it is there
        try:
            for name, time in reversed(scans(self._get(items_url(self._now())))):
                t0 = self.store.analysis_time
                if self.store.closed or (t0 and time < t0 - PAST):
                    break
                errors.append(None if name in have else self._add(name))
                added = added or (name not in have and errors[-1] is None)
        finally:
            # Also when the connection broke after the first scans.
            if added:
                GLib.idle_add(self.emit, "changed", priority=GLib.PRIORITY_DEFAULT)
                self.store.prune()
        return errors[0] if errors else None

    def _add(self, name):
        """Download one scan. One that is missing or unreadable is left
        out, so that it does not keep the others away (issue #201): returns
        why. Raises when the next one would fail as well."""
        try:
            data = self._get(DOWNLOAD_URL + name)
        except (
            urllib.error.HTTPError,
            http.client.IncompleteRead,
            fetch.TooLarge,
        ) as error:
            if getattr(error, "code", None) == 429:  # too many requests
                raise
            reason = str(error)
        else:
            try:
                self.store.add(name, data)
                return None
            except Exception as error:  # not HDF5, or not as expected
                reason = str(error)
        log.warning("leaving out DMI scan %s: %s", name, reason)
        return reason

    def _finished(self, outcome):
        error, manual = outcome or ("unexpected error", False)
        self.loading = False
        self._fetched = self._now()
        self._update_stale()
        if error:
            self.emit("failed", error, manual or self.store.analysis_time is None)
