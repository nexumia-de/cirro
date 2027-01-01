"""Keeps the FrameStore current: loads the disk cache, polls DWD while the
window is visible and fetches missing past frames
(docs/radar-architecture.md, RadarSource)."""

import logging
import os
import time
import urllib.error
from datetime import UTC, datetime, timedelta
from pathlib import Path

from gi.repository import GLib

from cirro import fetch, source
from cirro.back_to_now import boot_seconds
from cirro.frames import FrameStore
from cirro.polling import Job, Timer
from cirro.source_base import Source

log = logging.getLogger(__name__)


def _now():
    return datetime.now(UTC)


def _rss_mb():
    try:
        with open("/proc/self/statm") as statm:
            pages = int(statm.read().split()[1])
    except OSError:
        return float("nan")
    return pages * os.sysconf("SC_PAGE_SIZE") / 1e6


class RadarSource(Source):
    """DWD's RV composite (the contract: cirro/source_base.py); `stale`
    is True while the newest analysis is older than source.STALE_AFTER
    (or there is none after the first attempt)."""

    def __init__(self, store, base_url=source.BASE_URL, now=_now):
        super().__init__()
        self.store = store
        self._base_url = base_url
        self._now = now
        self._etag = None
        self._active = False
        self._job = Job("radar", self._finished)
        self._timer = Timer(self._on_timer, clock=boot_seconds, paused=True)
        self._unavailable = set()  # past analyses the server does not have
        self._metered = False  # poll less often (issue #34)

    def start(self):
        """Load the disk cache, then poll."""
        self._run(manual=False, load_cache=True)

    def set_active(self, active):
        """Poll only while the window is visible; catch up on resume."""
        if active == self._active:
            return
        self._active = active
        if active:
            self._timer.resume()
        else:
            self._timer.pause()

    def set_metered(self, metered):
        """Poll less often on a metered connection; back to every 5 min
        at once when it is not metered any more."""
        if metered == self._metered:
            return
        self._metered = metered
        if self._timer.due is not None:  # not while a poll runs
            delay = source.next_poll(self.store.analysis_time, self._now(), metered)
            self._schedule_at(boot_seconds() + delay.total_seconds())

    def refresh(self):
        """Poll now (the reload button)."""
        self._run(manual=True)

    def stop(self):
        """The window is closed for good: poll no more, and end a running
        refresh after the download it waits for."""
        self.set_active(False)
        self.store.close()

    # Scheduling

    def _schedule_at(self, due):
        self._timer.start_at(due)

    def _on_timer(self):
        self._run(manual=False)

    def _run(self, manual, load_cache=False):
        if self._job.start(self._work, manual, load_cache):
            self.loading = True
            self._timer.cancel()

    # Workers: everything below runs off the main thread except the
    # callbacks passed to GLib.idle_add.

    def _work(self, manual, load_cache):
        """(why the refresh failed or None, manual)."""
        if load_cache:
            try:
                self.store.load_cache(self._now())
            except Exception:
                log.exception("cannot load the frame cache")
            if self.store.analysis_time:
                GLib.idle_add(self.emit, "changed", priority=GLib.PRIORITY_DEFAULT)
        try:
            self._refresh()
        except Exception as error:  # network, HTTP or format errors
            log.warning("radar refresh failed: %s", error)
            return str(error), manual
        return None, manual

    def _refresh(self):
        if self.store.closed:
            return
        latest = source.poll_latest(self._etag, self._base_url)
        if self.store.closed:
            return
        if latest and latest.analysis_time != self.store.analysis_time:
            members = source.fetch_tar(latest.analysis_time, self._base_url)
            # All of them or none: with the analysis alone in the cache the
            # next start would wait for the next one to have a forecast.
            if self.store.closed:
                return
            for name, data in members:
                self.store.add(name, data)
            self.store.prune()
            GLib.idle_add(self.emit, "changed", priority=GLib.PRIORITY_DEFAULT)
        if latest:
            self._etag = latest.etag
        self._fetch_past()

    def _fetch_past(self):
        missing = self.store.missing_past()
        self._unavailable &= set(missing)
        for time_ in missing:
            if self.store.closed:
                return
            if time_ in self._unavailable:
                continue
            try:
                name, data = source.fetch_analysis(time_, self._base_url)
            except urllib.error.HTTPError as error:
                if error.code != 404:
                    raise
                # A gap in DWD's archive: do not ask again every poll.
                log.info("past frame %s unavailable: %s", time_, error)
                self._unavailable.add(time_)
                continue
            self.store.add(name, data)
            GLib.idle_add(self.emit, "changed", priority=GLib.PRIORITY_DEFAULT)
        self.store.prune()

    def _finished(self, outcome):
        error, manual = outcome or ("unexpected error", False)
        self.loading = False
        if log.isEnabledFor(logging.DEBUG):
            log.debug(
                "%d frames; %.1f MB received, RSS %.0f MB, CPU %.1f s",
                len(self.store.timeline()),
                fetch.received_bytes() / 1e6,
                _rss_mb(),
                time.process_time(),
            )
        now = self._now()
        self.stale = source.is_stale(self.store.analysis_time, now)
        delay = source.next_poll(self.store.analysis_time, now, self._metered)
        self._schedule_at(boot_seconds() + delay.total_seconds())
        if error:
            # Background failures only show up through the stale guard.
            self.emit("failed", error, manual or self.store.analysis_time is None)


def demo(directory):
    """RadarSource for recorded data instead of DWD (CIRRO_DEMO_DATA, used
    for screenshots): reads a directory laid out like DWD's through
    file:// URLs, keeps no disk cache, and runs its clock 5 min after the
    recorded analysis so the data is current."""
    store = FrameStore()

    def now():
        return (store.analysis_time or _now()) + timedelta(minutes=5)

    return RadarSource(store, Path(directory).resolve().as_uri() + "/", now)
