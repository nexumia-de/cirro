"""The notification chain end to end (issue #192): DWD's recorded CAP
status or rain series → Watcher → the notifications the application is
asked to send. The clock, the server and the application are fakes; what
this does not show: that the desktop displays a notification, and that
GLib's timer runs on a sleeping phone."""

import threading
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from urllib.error import URLError

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
pytest.importorskip("h5py")

from gi.repository import GLib  # noqa: E402

from cirro.geoserver import wms  # noqa: E402
from cirro.geoserver.timeaxis import Interval, TimeAxis  # noqa: E402
from cirro.notify import watcher  # noqa: E402
from cirro.places import PlaceStore  # noqa: E402
from cirro.warnings.source import DiskCache, WarningSource  # noqa: E402
from tests.main_loop import run_pending, run_until  # noqa: E402
from tests.test_warnings import change_one  # noqa: E402

DATA = Path(__file__).parent / "data"
# 25 steps from 04:50 on, raining throughout.
SERIES = (DATA / "wms" / "info-rv-series.json").read_bytes()
T0 = datetime(2026, 11, 22, 4, 50, tzinfo=UTC)
MINUTE = timedelta(minutes=1)
# In force there: fog, frost and icy surfaces, all level 1.
FREIBURG = (47.99, 7.85)
MINOR, MODERATE = b"<severity>Minor", b"<severity>Moderate"
RECORDED = change_one(MINOR, MINOR)
LEVEL_2 = change_one(MINOR, MODERATE, every=True)


class Notification:
    """Gio's has no getters."""

    @classmethod
    def new(cls, title):
        made = cls()
        made.title = title
        return made

    def set_body(self, body):
        self.body = body

    def set_default_action(self, action):
        self.action = action


class Chain:
    """A Watcher with everything around it."""

    def __init__(self, tmp_path):
        self.now = T0 - 5 * MINUTE
        self.status = (RECORDED, '"1"')
        self.series = SERIES  # an exception: the server's failure
        self.asked = []  # the URLs of the rain checks
        self.sent = []
        self.timers = []
        self.saver = SimpleNamespace(saving=False)
        self.places = PlaceStore(tmp_path / "places.json")
        self.places.default = self.places.add(*FREIBURG, custom_name="Home")
        self._cache = DiskCache(tmp_path / "warnings")
        self.start()

    def start(self):
        """As the application does, also after a restart."""
        self.warnings = WarningSource(
            self._cache, fetcher=lambda etag: self.status, now=lambda: self.now
        )
        self.watcher = watcher.Watcher(
            self, self.warnings, self.saver, lambda: PlaceStore(self.places.path, read_only=True)
        )

    def send_notification(self, key, notification):
        assert notification.action == "app.activate"
        self.sent.append((key, notification.title, notification.body))

    def capabilities(self, _layer):
        axis = TimeAxis(intervals=(Interval(T0 - 60 * MINUTE, T0 + 120 * MINUTE, 5 * MINUTE),))
        return wms.Capabilities(axis, "2026-11-22T04:50:00.000Z")

    def get(self, url):
        self.asked.append(url)
        if isinstance(self.series, Exception):
            raise self.series
        return self.series, "application/json"

    def add_timer(self, seconds, callback):
        # A real source, so that stop() has one to remove.
        self.timers.append((seconds, callback))
        return GLib.timeout_add(3_600_000, lambda: GLib.SOURCE_REMOVE)

    def settle(self):
        run_until(lambda: not self.warnings._loading and not self.watcher._checking)
        run_pending()

    def watch(self):
        self.watcher.start()
        self.settle()

    def reload(self, status):
        self.status = status
        self.warnings.refresh()
        self.settle()

    def check_rain(self, minutes, series=SERIES):
        """The next rain check, `minutes` before (or after) the series."""
        self.now, self.series = T0 + minutes * MINUTE, series
        self.timers[-1][1]()
        self.settle()

    @property
    def rain(self):
        return [(title, body) for key, title, body in self.sent if key == "rain"]

    @property
    def warned(self):
        return [(title, body) for key, title, body in self.sent if key.startswith("warning-")]


@pytest.fixture
def chain(tmp_path, monkeypatch):
    watcher.STATE.unlink(missing_ok=True)
    made = Chain(tmp_path)

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return made.now

    monkeypatch.setattr(watcher, "datetime", Clock)
    monkeypatch.setattr(watcher, "Gio", SimpleNamespace(Notification=Notification))
    monkeypatch.setattr(
        watcher,
        "GLib",
        SimpleNamespace(
            idle_add=GLib.idle_add,
            source_remove=GLib.source_remove,
            timeout_add_seconds=made.add_timer,
            PRIORITY_DEFAULT=GLib.PRIORITY_DEFAULT,
            SOURCE_REMOVE=GLib.SOURCE_REMOVE,
        ),
    )
    monkeypatch.setattr(wms, "fetch_capabilities", made.capabilities)
    monkeypatch.setattr(wms, "get", made.get)
    yield made
    made.watcher.stop()
    watcher.STATE.unlink(missing_ok=True)


FOG = ("Fog warning, level 2", "Home: Official WARNING of FOG")


def test_warnings_of_level_two_at_the_default_place_are_sent(chain):
    chain.status = (LEVEL_2, '"1"')
    chain.watch()
    assert len(chain.warned) == 3 and FOG in chain.warned
    assert len({key for key, _, _ in chain.sent}) == len(chain.sent)


def test_level_one_is_not_sent(chain):
    chain.watch()
    assert len(chain.warnings.warnings) == 50
    assert chain.warned == []


def test_a_new_warning_is_sent_when_the_status_changes(chain):
    chain.status = (change_one(b"</alert>", b"", every=True), '"1"')
    chain.watch()
    assert chain.warnings.warnings == [] and chain.warned == []
    chain.reload((LEVEL_2, '"2"'))
    assert len(chain.warned) == 3


def test_a_warning_is_sent_once_also_after_a_restart(chain):
    chain.status = (LEVEL_2, '"1"')
    chain.watch()
    chain.reload((LEVEL_2, '"2"'))
    assert len(chain.warned) == 3
    chain.watcher.stop()
    chain.start()
    chain.watch()
    assert len(chain.warnings.warnings) == 50
    assert len(chain.warned) == 3


def test_a_change_of_the_default_place_counts(chain):
    """The place is read again at every check."""
    chain.places.default = chain.places.add(0.0, 0.0)
    chain.status = (LEVEL_2, '"1"')
    chain.watch()
    assert chain.warned == []
    chain.places.default = chain.places.places()[0]
    chain.reload((LEVEL_2, '"2"'))
    assert len(chain.warned) == 3


def test_the_own_location_stands_in_for_a_place_without_position(chain):
    chain.places.default = None
    chain.status = (LEVEL_2, '"1"')
    chain.watch()
    assert chain.sent == [] and chain.asked == []  # no position anywhere
    chain.places.update_own(*FREIBURG)
    chain.reload((LEVEL_2, '"2"'))
    assert len(chain.warned) == 3


def test_nothing_is_sent_while_switched_off(chain):
    chain.status = (LEVEL_2, '"1"')
    chain.warnings.hold("window", True)  # the window polls
    chain.settle()
    assert len(chain.warnings.warnings) == 50
    assert chain.sent == [] and chain.asked == [] and not chain.watcher.running
    chain.watch()
    assert len(chain.warned) == 3
    chain.warnings.hold("window", False)


def test_rain_that_starts_soon_is_sent_once_per_shower(chain):
    chain.now = T0 - 50 * MINUTE
    chain.watch()
    assert chain.rain == []  # further away than 30 min
    assert len(chain.asked) == 1 and "GetFeatureInfo" in chain.asked[0]
    chain.check_rain(-20)
    assert chain.rain == [("Rain in about 20 min", "At Home")]
    chain.check_rain(-5)
    chain.check_rain(10)
    assert len(chain.rain) == 1
    # The recorded series with negative values, which mean dry.
    dry = SERIES.replace(b'"RV_ANALYSIS":0.', b'"RV_ANALYSIS":-0.')
    chain.check_rain(60, dry)
    chain.check_rain(-20)
    assert len(chain.rain) == 2


def test_a_failed_rain_check_is_tried_again(chain):
    chain.now, chain.series = T0 - 20 * MINUTE, URLError("offline")
    chain.watch()
    assert chain.rain == [] and len(chain.timers) == 1
    chain.check_rain(-15)
    assert chain.rain == [("Rain in about 15 min", "At Home")]


def test_rain_is_checked_less_often_to_save_mobile_data(chain):
    chain.watch()
    chain.saver.saving = True
    chain.check_rain(-60)
    assert [seconds for seconds, _ in chain.timers] == [15 * 60, 30 * 60]


def test_rain_found_after_switching_off_is_not_sent(chain, monkeypatch):
    answer = threading.Event()
    get = chain.get
    monkeypatch.setattr(wms, "get", lambda url: answer.wait(10) and get(url))
    chain.now = T0 - 20 * MINUTE
    chain.watcher.start()
    chain.watcher.stop()
    answer.set()
    chain.settle()
    assert chain.asked and chain.rain == []
    # Nor lost: it is sent once they are on again.
    chain.watch()
    assert len(chain.rain) == 1
