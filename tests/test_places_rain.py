"""The places list's rain status per radar (issue #146): a place is
sampled by the radar that covers it, and switching the source keeps the
statuses of the places the new radar does not cover."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

pytest.importorskip("gi")
pytest.importorskip("h5py")
from cirro import nowcast  # noqa: E402
from cirro import places_rain  # noqa: E402

T0 = datetime(2026, 12, 22, 10, 0, tzinfo=UTC)
LEIPZIG = SimpleNamespace(id="leipzig", latitude=51.34, longitude=12.37, has_position=True)
STUTTGART = SimpleNamespace(id="stuttgart", latitude=48.78, longitude=9.18, has_position=True)
COPENHAGEN = SimpleNamespace(id="copenhagen", latitude=55.68, longitude=12.57, has_position=True)


class FakeModel:
    def __init__(self, items):
        self._items = items

    def get_n_items(self):
        return len(self._items)

    def get_item(self, index):
        return self._items[index]


class FakeStore:
    def __init__(self, places):
        self.model = FakeModel(places)

    def connect(self, _signal, _handler):
        pass


@pytest.fixture
def sync(monkeypatch):
    """Run the worker thread and the idle callbacks at once."""

    class SyncThread:
        def __init__(self, target, **_):
            self._target = target

        def start(self):
            self._target()

    monkeypatch.setattr(places_rain.threading, "Thread", SyncThread)
    monkeypatch.setattr(places_rain.GLib, "idle_add", lambda fn, *args, **_: fn(*args))
    # The frames here are labels: each place's status is the label of
    # the frames it was sampled from.
    monkeypatch.setattr(
        nowcast,
        "series_many",
        lambda entries, _t0, points, cancelled=lambda: False: [[entries[0]] for _ in points],
    )
    monkeypatch.setattr(nowcast, "short", lambda values: values[0])


def test_switching_source_keeps_status_of_places_it_does_not_cover(sync):
    shown = []
    store = FakeStore([LEIPZIG, STUTTGART, COPENHAGEN])
    rain = places_rain.PlacesRain(store, shown.append, now=lambda: T0)

    rain.set_frames(["rv"], T0, "dwd")
    assert shown[-1] == {"leipzig": "rv", "stuttgart": "rv"}

    rain.set_frames(["dmi"], T0, "dmi")
    assert shown[-1] == {"leipzig": "rv", "stuttgart": "rv", "copenhagen": "dmi"}

    rain.set_frames(["rv"], T0, "dwd")
    assert shown[-1] == {"leipzig": "rv", "stuttgart": "rv", "copenhagen": "dmi"}


def test_kept_status_from_other_radar_expires(sync):
    shown = []
    clock = [T0]
    store = FakeStore([LEIPZIG, STUTTGART, COPENHAGEN])
    rain = places_rain.PlacesRain(store, shown.append, now=lambda: clock[0])
    rain.set_frames(["rv"], T0, "dwd")
    rain.set_frames(["dmi"], T0, "dmi")

    clock[0] = T0 + timedelta(minutes=29)
    rain.expire()
    assert shown[-1] == {"leipzig": "rv", "stuttgart": "rv", "copenhagen": "dmi"}

    clock[0] = T0 + timedelta(minutes=31)
    rain.expire()
    assert shown[-1] == {"copenhagen": "dmi"}
