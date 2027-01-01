"""The places list samples a radar file once per place, not again at every
change of the timeline (issue #191). The workers run on the main thread
here; tests/test_sampling.py covers the threads."""

from datetime import UTC, datetime, timedelta

import pytest

gi = pytest.importorskip("gi")
from gi.repository import Gio, GObject  # noqa: E402

from cirro import nowcast, places_rain  # noqa: E402
from cirro.frames import Entry  # noqa: E402

T0 = datetime(2026, 10, 24, 21, 10, tzinfo=UTC)
STEP = timedelta(minutes=5)
BERLIN, MAINZ = (52.52, 13.4), (50.0, 8.27)


class Place(GObject.Object):
    has_position = True

    def __init__(self, id_, position):
        super().__init__()
        self.id = id_
        self.latitude, self.longitude = position


class Places(GObject.Object):
    __gsignals__ = {"changed": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self, **positions):
        super().__init__()
        self.model = Gio.ListStore(item_type=Place)
        self.show(**positions)

    def show(self, **positions):
        self.model.remove_all()
        for id_, position in positions.items():
            self.model.append(Place(id_, position))
        self.emit("changed")


class AtOnce:
    """Sampling without a thread."""

    def __init__(self, _name, done):
        self._done = done

    def start(self, work):
        self._done(work(lambda: False))

    def stop(self):
        pass


def timeline(t0, past=12):
    """t0's 25 members and the first `past` analyses before it, as
    RadarSource fetches them, in time order."""
    frames = [Entry(f"{t0:%H%M}_{k}", t0, t0 + k * STEP, k > 0, b"") for k in range(25)]
    for k in range(1, past + 1):
        time = t0 - k * STEP
        frames.insert(0, Entry(f"{time:%H%M}_0", time, time, False, b""))
    return frames


@pytest.fixture
def sampled(monkeypatch):
    """The points of every file that was opened, in order."""
    opened = []
    real = nowcast.series_many

    def sample(_data, points):
        opened.append(list(points))
        # Rain in Berlin only.
        return [1.0 if point == BERLIN else 0.0 for point in points]

    monkeypatch.setattr(places_rain, "Sampling", AtOnce)
    monkeypatch.setattr(
        nowcast, "series_many", lambda *args, **kwargs: real(*args, **kwargs, sample=sample)
    )
    return opened


def test_a_start_samples_every_file_once(sampled):
    """25 files of the analysis, then `changed` after each past one."""
    texts = []
    rain = places_rain.PlacesRain(Places(berlin=BERLIN, mainz=MAINZ), texts.append)
    for past in range(13):
        rain.set_frames(timeline(T0, past), T0)
    assert sampled == [[BERLIN, MAINZ]] * 37
    assert len(texts) == 13
    assert texts[-1] == {"berlin": "Raining", "mainz": "Dry for 2 h"}


def test_a_new_analysis_samples_only_its_own_files(sampled):
    rain = places_rain.PlacesRain(Places(berlin=BERLIN), lambda _texts: None)
    rain.set_frames(timeline(T0), T0)
    sampled.clear()
    rain.set_frames(timeline(T0 + STEP), T0 + STEP)
    assert len(sampled) == 25


def test_a_new_place_does_not_sample_the_others_again(sampled):
    texts = []
    places = Places(berlin=BERLIN)
    rain = places_rain.PlacesRain(places, texts.append)
    rain.set_frames(timeline(T0), T0)
    sampled.clear()
    places.show(mainz=MAINZ, berlin=BERLIN)
    assert sampled == [[MAINZ]] * 37
    assert texts[-1] == {"berlin": "Raining", "mainz": "Dry for 2 h"}


def test_only_what_the_list_shows_is_kept(sampled):
    """My Location moves and the timeline goes on: neither may pile up."""
    places = Places(berlin=BERLIN)
    rain = places_rain.PlacesRain(places, lambda _texts: None)
    for k in range(20):
        rain.set_frames(timeline(T0 + k * STEP), T0 + k * STEP)
        places.show(berlin=BERLIN, here=(50.0 + k / 100, 8.0))
    assert len(rain._cache) == 2 * 37
