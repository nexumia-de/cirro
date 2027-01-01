"""DmiSource's refresh cycle (issue #190) with DMI's recorded scans, a
fake clock and a fake timer: no network, no waiting. It does not prove
how often GLib really runs the timer on a phone."""

import http.client
import io
import json
import urllib.error
import urllib.parse
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from gi.repository import GLib

from cirro import dmi_source
from cirro.fetch import TooLarge
from cirro.frames import PAST, FrameStore
from tests.main_loop import run_until

h5py = pytest.importorskip("h5py")

DATA = Path(__file__).parent / "data" / "dmi"
T0 = datetime(2026, 11, 22, 5, 30, tzinfo=UTC)
FIRST = "dk.com.202611220530.500_max.h5"
# A Doppler scan, listed as full-range here: the next scan to arrive.
SECOND = "dk.com.202611220535.500_max.h5"
MINUTE = timedelta(minutes=1)


def scan_name(when):
    return f"dk.com.{when:%Y%m%d%H%M}.500_max.h5"


def scan_at(when):
    """The recorded scan FIRST with another time."""
    buffer = io.BytesIO((DATA / FIRST).read_bytes())
    with h5py.File(buffer, "r+") as f:
        f["what"].attrs["date"] = f"{when:%Y%m%d}".encode()
        f["what"].attrs["time"] = f"{when:%H%M}01".encode()
    return buffer.getvalue()


class Dmi:
    """DMI's service, the clock and the timer of one DmiSource."""

    def __init__(self, cache):
        self.now = T0 + 10 * MINUTE
        self.names = [FIRST]
        self.online = True
        self.answers = {}  # scan → bytes or an error instead of the recording
        self.calls = []
        self.timers = {}
        self.source = dmi_source.DmiSource(
            FrameStore(cache, names=dmi_source.NAMES), now=lambda: self.now, get=self.get
        )
        self.changed, self.failures = [], []
        self.source.connect("changed", lambda *_: self.changed.append(True))
        self.source.connect("failed", lambda _source, _error, show: self.failures.append(show))

    def get(self, url):
        name = url.rpartition("/")[2]
        listing = not dmi_source.NAMES.fullmatch(name)
        self.calls.append("items" if listing else name)
        if not self.online:
            raise urllib.error.URLError("no network")
        if not listing:
            answer = self.answers.get(name) or (DATA / name).read_bytes()
            if isinstance(answer, Exception):
                raise answer
            return answer
        features = [
            {
                "id": name,
                "properties": {
                    "scanType": "fullRange",
                    "datetime": datetime.strptime(name[7:19], "%Y%m%d%H%M").isoformat() + "Z",
                },
            }
            for name in self.names
        ]
        return json.dumps({"features": features}).encode()

    def list_every_10_minutes(self, newest):
        """List what DMI has at `now`: the scans since the start that the
        request names, up to `newest`."""
        query = urllib.parse.urlsplit(dmi_source.items_url(self.now)).query
        start = urllib.parse.parse_qs(query)["datetime"][0].removesuffix("/..")
        times = []
        while newest >= datetime.fromisoformat(start):
            times.insert(0, newest)
            newest -= 10 * MINUTE
        self.names = [scan_name(when) for when in times]
        self.answers = {scan_name(when): scan_at(when) for when in times}

    def add_timer(self, _seconds, callback):
        number = len(self.timers) + 1
        self.timers[number] = callback
        return number

    def remove_timer(self, number):
        self.timers[number] = None
        return True

    @property
    def running(self):
        return [callback for callback in self.timers.values() if callback]

    def settle(self):
        """Run the main loop until the worker's results are in."""
        run_until(lambda: not self.source.loading)

    def wait(self, minutes):
        """Let time pass with the timer running every CHECK_EVERY."""
        end = self.now + minutes * MINUTE
        while self.now < end:
            self.now += timedelta(seconds=dmi_source.CHECK_EVERY)
            for callback in self.running:
                assert callback() == GLib.SOURCE_CONTINUE
            self.settle()

    def open(self):
        """As the window does: start, then show."""
        self.source.start()
        self.source.set_active(True)
        self.settle()
        self.calls.clear()


class FakeGLib:
    """GLib with the timer of `service`."""

    def __init__(self, service):
        self.timeout_add_seconds = service.add_timer
        self.source_remove = service.remove_timer

    def __getattr__(self, name):
        return getattr(GLib, name)


@pytest.fixture
def service(tmp_path, monkeypatch):
    service = Dmi(tmp_path)
    # For this module only: in GLib itself the fake would also take the
    # timers of others, e.g. of a window an earlier test closed.
    monkeypatch.setattr(dmi_source, "GLib", FakeGLib(service))
    return service


def test_the_fake_timer_is_only_the_sources(service):
    other = GLib.timeout_add_seconds(3600, lambda: GLib.SOURCE_REMOVE)
    assert GLib.source_remove(other)
    assert not service.timers


def test_start_fetches_once(service):
    service.source.start()
    service.source.set_active(True)
    service.settle()
    assert service.calls == ["items", FIRST]
    assert service.source.store.analysis_time == T0
    assert service.changed and not service.failures and not service.source.stale


def test_goes_out_of_date_while_the_window_stays_open(service):
    service.open()
    service.online = False
    notified = []
    service.source.connect("notify::stale", lambda *_: notified.append(service.source.stale))
    service.wait(30)  # the scan is 40 min old
    assert not service.source.stale and not notified
    service.wait(1)
    assert service.source.stale and notified == [True]
    # Failures in the background show only as the banner.
    assert service.failures and not any(service.failures)


def test_age_is_checked_without_the_network(service):
    """Between two fetches, not only when one finishes."""
    service.now = T0 + 35 * MINUTE
    service.open()
    assert not service.source.stale
    service.wait(6)
    assert service.source.stale and service.calls == []


def test_refreshes_while_the_window_stays_open(service):
    service.open()
    service.names.append(SECOND)
    service.changed.clear()
    service.wait(10)
    assert service.calls == []  # DMI's terms: not within 10 min
    service.wait(1)
    assert service.calls == ["items", SECOND]
    assert service.changed and service.source.store.analysis_time == T0 + 5 * MINUTE
    service.calls.clear()
    service.wait(10)
    assert service.calls == []
    service.wait(1)
    assert service.calls == ["items"]


def test_a_new_scan_ends_out_of_date(service):
    service.now = T0 + 41 * MINUTE
    service.open()
    assert service.source.stale
    service.now = T0 + 44 * MINUTE
    service.names.append(SECOND)
    service.source.refresh()
    service.settle()
    assert not service.source.stale


def test_failed_fetches_wait_as_long(service):
    service.open()
    service.online = False
    service.wait(33)
    assert service.calls == ["items"] * 3


def test_saving_mobile_data_fetches_every_15_minutes(service):
    service.source.set_metered(True)
    service.open()
    service.wait(15)
    assert service.calls == []
    service.wait(1)
    assert service.calls == ["items"]
    service.calls.clear()
    service.wait(11)
    assert service.calls == []
    service.source.set_metered(False)
    service.wait(1)
    assert service.calls == ["items"]


def test_nothing_runs_while_the_window_is_hidden(service):
    service.open()
    assert len(service.running) == 1
    service.source.set_active(False)
    assert not service.running
    service.wait(60)
    assert service.calls == []


def test_coming_back(service):
    service.open()
    service.source.set_active(False)
    service.wait(9)
    service.source.set_active(True)
    assert not service.source.loading and len(service.running) == 1
    service.source.set_active(False)
    service.wait(2)
    service.source.set_active(True)
    service.settle()
    assert service.calls == ["items"] and len(service.running) == 1


def test_coming_back_soon_to_data_that_went_out_of_date(service):
    """Too early for a fetch, but the age is known at once."""
    service.now = T0 + 35 * MINUTE
    service.open()
    service.source.set_active(False)
    service.wait(8)
    service.source.set_active(True)
    assert service.source.stale and service.calls == []


def test_reload_fetches_at_once_and_shows_its_failure(service):
    service.open()
    service.online = False
    service.source.refresh()
    service.settle()
    assert service.calls == ["items"] and service.failures == [True]


def test_no_data_at_all(service):
    service.online = False
    service.open()
    assert service.source.stale and service.failures == [True]
    service.online = True
    service.wait(11)
    assert service.source.store.analysis_time == T0 and not service.source.stale


def test_starts_with_the_disk_cache(service, tmp_path):
    (tmp_path / FIRST).write_bytes((DATA / FIRST).read_bytes())
    service.online = False
    service.source.start()
    service.settle()
    assert service.changed and service.source.store.analysis_time == T0
    assert service.failures == [False]


def http_error(code):
    return urllib.error.HTTPError("https://example.org", code, "no scan", None, None)


BROKEN = pytest.mark.parametrize(
    "answer",
    [
        b"<html>Service Unavailable</html>",
        http_error(404),
        http.client.IncompleteRead(b"HDF"),
        TooLarge("more than 1 bytes"),
    ],
    ids=["not HDF5", "missing", "cut off", "too large"],
)


@BROKEN
def test_an_unreadable_older_scan_is_left_out(service, caplog, answer):
    service.names = [FIRST, SECOND]
    service.answers[FIRST] = answer
    service.source.start()
    service.settle()
    assert service.calls == ["items", SECOND, FIRST]
    assert [e.name for e in service.source.store.timeline()] == [SECOND]
    assert service.changed == [True] and not service.failures
    assert FIRST in caplog.text
    # It is asked for again, and a Reload that has the newest scan worked.
    service.source.refresh()
    service.settle()
    assert service.calls[3:] == ["items", FIRST]
    assert service.changed == [True] and not service.failures
    del service.answers[FIRST]
    service.source.refresh()
    service.settle()
    assert len(service.source.store.timeline()) == 2


@BROKEN
def test_an_unreadable_newest_scan_still_shows_the_older_one(service, caplog, answer):
    service.names = [FIRST, SECOND]
    service.answers[SECOND] = answer
    service.source.start()
    service.settle()
    assert [e.name for e in service.source.store.timeline()] == [FIRST]
    assert service.changed == [True] and service.failures == [False]
    assert SECOND in caplog.text
    # A Reload that cannot get the newest scan says so.
    service.source.refresh()
    service.settle()
    assert service.changed == [True] and service.failures == [False, True]


def test_no_readable_scan_is_a_failure(service):
    service.names = [FIRST, SECOND]
    service.answers = {FIRST: b"broken", SECOND: http_error(503)}
    service.source.start()
    service.settle()
    assert service.calls == ["items", SECOND, FIRST]
    assert not service.changed and service.failures == [True]


ENDS = pytest.mark.parametrize(
    "error", [urllib.error.URLError("no network"), http_error(429)], ids=["offline", "rate limit"]
)


@ENDS
def test_the_fetch_ends_when_no_scan_can_come(service, error):
    service.names = [FIRST, SECOND]
    service.answers[SECOND] = error
    service.source.start()
    service.settle()
    assert service.calls == ["items", SECOND]
    assert not service.changed and service.failures == [True]


@ENDS
def test_scans_added_before_the_fetch_ended_are_shown(service, error):
    service.names = [FIRST, SECOND]
    service.answers[FIRST] = error
    service.source.start()
    service.settle()
    assert service.source.store.analysis_time == T0 + 5 * MINUTE
    assert service.changed == [True] and service.failures == [False]


def kept(newest):
    """The scans the timeline shows with `newest` as its last, newest first."""
    return [scan_name(newest - k * 10 * MINUTE) for k in range(PAST // (10 * MINUTE) + 1)]


def test_scans_the_timeline_drops_are_not_downloaded(service):
    """DMI lists 80 min, the timeline keeps 60 (issue #203)."""
    service.list_every_10_minutes(T0)
    assert len(service.names) == 8
    service.source.start()
    service.settle()
    assert service.calls == ["items", *kept(T0)]
    service.calls.clear()
    service.changed.clear()
    service.source.refresh()
    service.settle()
    assert service.calls == ["items"]
    assert not service.changed and not service.failures
    # A new scan is the only one to come, and the oldest one leaves.
    service.now += 10 * MINUTE
    newest = T0 + 10 * MINUTE
    service.list_every_10_minutes(newest)
    service.calls.clear()
    service.source.refresh()
    service.settle()
    assert service.calls == ["items", scan_name(newest)] and service.changed == [True]
    assert [e.name for e in service.source.store.timeline()] == kept(newest)[::-1]


def test_the_newest_readable_scan_decides_what_is_kept(service):
    """An unreadable newest one (issue #201) does not shorten the timeline."""
    service.list_every_10_minutes(T0)
    newest = scan_name(T0)
    readable = service.answers[newest]
    service.answers[newest] = b"broken"
    older = kept(T0 - 10 * MINUTE)
    assert older[-1] == service.names[0]  # the oldest listed one
    service.source.start()
    service.settle()
    assert service.calls == ["items", newest, *older]
    assert [e.name for e in service.source.store.timeline()] == older[::-1]
    service.calls.clear()
    service.changed.clear()
    service.source.refresh()
    service.settle()
    assert service.calls == ["items", newest] and not service.changed
    # Once it can be read, the oldest one leaves and does not come back.
    service.answers[newest] = readable
    service.source.refresh()
    service.settle()
    service.calls.clear()
    service.source.refresh()
    service.settle()
    assert service.calls == ["items"] and service.changed == [True]
    assert [e.name for e in service.source.store.timeline()] == kept(T0)[::-1]
