"""Keeps DWD's CAP warning status current: one zip for all places,
polled with `If-None-Match` while the window is visible and kept on
disk, so warnings show soon after a start and without a network. The
zip is read, parsed and saved in the polling thread (docs/warnings.md)."""

import logging
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from gi.repository import GLib, GObject

from cirro import USER_AGENT
from cirro.warnings import cap

log = logging.getLogger(__name__)

URL = (
    "https://opendata.dwd.de/weather/alerts/cap/COMMUNEUNION_DWD_STAT/"
    "Z_CAP_C_EDZW_LATEST_PVW_STATUS_PREMIUMDWD_COMMUNEUNION_EN.zip"
)
# The status changes up to 200 times a day; every 10 min keeps warnings
# current at 0.2–0.8 MB per change, a 304 costs almost nothing.
POLL = timedelta(minutes=10)
RETRY = timedelta(minutes=2)
# On a metered connection with "Save Mobile Data" on (issue #34).
METERED_POLL = timedelta(minutes=30)
# A status not confirmed for so long is not shown as current: two metered
# polls missed.
OUTDATED_AFTER = timedelta(hours=1)
DIRECTORY = Path(GLib.get_user_cache_dir()) / "cirro" / "warnings"


def fetch(etag=None, url=URL, timeout=30):
    """(zip bytes, ETag), or None while the ETag is unchanged."""
    headers = {"User-Agent": USER_AGENT}
    if etag:
        headers["If-None-Match"] = etag
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return response.read(), response.headers.get("ETag")
    except urllib.error.HTTPError as error:
        if error.code == 304:
            return None
        raise


@dataclass(frozen=True)
class Status:
    """What one answer of the server, or the disk cache, says."""

    warnings: list | None  # None: unchanged
    etag: str | None
    checked: datetime  # when the server last confirmed it


class DiskCache:
    """The last status zip, its ETag and when the server last confirmed
    it."""

    def __init__(self, directory=DIRECTORY):
        self._zip = Path(directory) / "status-EN.zip"
        self._etag = Path(directory) / "status-EN.etag"
        self._checked = Path(directory) / "status-EN.checked"

    def load(self):
        """(zip bytes, ETag, time of the last confirmation), all None
        without a zip."""
        try:
            data = self._zip.read_bytes()
            downloaded = datetime.fromtimestamp(self._zip.stat().st_mtime, UTC)
        except OSError:
            return None, None, None
        try:
            etag = self._etag.read_text().strip() or None
        except (OSError, ValueError):
            etag = None
        try:
            checked = datetime.fromisoformat(self._checked.read_text().strip())
            if checked.tzinfo is None:
                checked = downloaded
        except (OSError, ValueError):  # written by version 0.9.1 or older
            checked = downloaded
        return data, etag, checked

    def save(self, data, etag, checked):
        try:
            self._zip.parent.mkdir(parents=True, exist_ok=True)
            partial = self._zip.with_suffix(".part")
            partial.write_bytes(data)
            partial.replace(self._zip)
            self._etag.write_text(etag or "")
        except OSError as error:
            log.warning("warnings cache: %s", error)
            return
        self.confirm(etag, checked)

    def confirm(self, etag, checked):
        """The server says the zip with this ETag is still current. The
        saved one is an older one if saving the last download failed."""
        try:
            if self._etag.read_text() != (etag or ""):
                return
            self._checked.write_text(checked.isoformat())
        except (OSError, ValueError) as error:
            log.warning("warnings cache: %s", error)


def _now():
    return datetime.now(UTC)


class WarningSource(GObject.Object):
    """`changed` when the warnings were (re)loaded; `warnings` holds the
    parsed list, `checked` when the server last confirmed it (None:
    never). `outdated` is True when the last poll failed and that is
    longer ago than OUTDATED_AFTER, or never happened; it is notified
    again with every further failed poll, as the age grows. With `live=False`
    (recorded demo data) it never polls."""

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
    }

    outdated = GObject.Property(type=bool, default=False)

    def __init__(self, cache=None, live=True, fetcher=fetch, now=_now):
        super().__init__()
        self.warnings = []
        self.checked = None
        self._cache = cache or DiskCache()
        self._live = live
        self._fetch = fetcher
        self._now = now
        self._etag = None
        self._cache_read = False
        self._active = False
        self._holders = set()  # who wants polling: window, notify
        self._timer = 0
        self._loading = False
        self._metered = False

    def refresh(self):
        """Poll now (the reload button)."""
        if self._live:
            self._poll()

    def set_metered(self, metered):
        if metered == self._metered:
            return
        self._metered = metered
        if self._active and self._timer and not metered:
            self._schedule(POLL)

    def hold(self, holder, wanted):
        """Poll while anyone wants it: the visible window, notifications."""
        if wanted:
            self._holders.add(holder)
            # The timer stands still while the phone sleeps, and with
            # notifications on the returning window starts no poll below.
            if self._active and self._is_old():
                self._poll()
        else:
            self._holders.discard(holder)
        self._set_active(bool(self._holders))

    def _set_active(self, active):
        if active == self._active or not self._live:
            return
        self._active = active
        if active:
            self._poll()
        elif self._timer:
            GLib.source_remove(self._timer)
            self._timer = 0

    def _schedule(self, delay):
        if self._timer:
            GLib.source_remove(self._timer)
        self._timer = GLib.timeout_add_seconds(int(delay.total_seconds()), self._on_timer)

    def _on_timer(self):
        self._timer = 0
        self._poll()
        return GLib.SOURCE_REMOVE

    def _poll(self):
        if self._loading:
            return
        self._loading = True
        threading.Thread(
            target=self._work,
            args=(self._etag, not self._cache_read),
            name="warnings",
            daemon=True,
        ).start()
        self._cache_read = True

    # Worker: runs off the main thread except the callbacks passed to
    # GLib.idle_add. Parsing takes longer than a frame (docs/warnings.md).

    def _work(self, etag, read_cache):
        if read_cache:
            saved = self._load_cache()
            if saved:
                etag = saved.etag
                GLib.idle_add(self._loaded, saved, priority=GLib.PRIORITY_DEFAULT)
        status, reached = None, True
        try:
            answer = self._fetch(etag)
        except Exception as error:  # network, server
            log.warning("warnings: %s", error)
            reached = False
        else:
            status = self._read(answer, etag)
        GLib.idle_add(self._done, status, reached, priority=GLib.PRIORITY_DEFAULT)

    def _load_cache(self):
        data, etag, checked = self._cache.load()
        if not data:
            return None
        try:
            return Status(cap.parse_zip(data), etag, checked)
        except Exception as error:  # corrupt zip
            log.warning("warnings cache: %s", error)
            return None

    def _read(self, answer, etag):
        """The server's answer, parsed and saved; None when it cannot be
        read. That is not retried early: it would be downloaded again."""
        checked = self._now()
        if answer is None:
            self._cache.confirm(etag, checked)
            return Status(None, etag, checked)
        data, etag = answer
        try:
            warnings = cap.parse_zip(data)
        except Exception as error:  # corrupt zip
            log.warning("warnings: %s", error)
            return None
        self._cache.save(data, etag, checked)
        return Status(warnings, etag, checked)

    # Main thread

    def _loaded(self, status):
        self._etag = status.etag
        self.checked = status.checked
        if status.warnings is not None:
            self.warnings = status.warnings
            self.emit("changed")
        return GLib.SOURCE_REMOVE

    def _done(self, status, reached):
        self._loading = False
        if status:
            self._loaded(status)
        outdated = status is None and self._is_old()
        if outdated != self.outdated:
            self.outdated = outdated
        elif outdated:
            self.notify("outdated")
        if self._active:
            poll = METERED_POLL if self._metered else POLL
            self._schedule(poll if reached else RETRY)
        return GLib.SOURCE_REMOVE

    def _is_old(self):
        # abs(): a time in the future comes from a wrong clock.
        return self.checked is None or abs(self._now() - self.checked) > OUTDATED_AFTER
