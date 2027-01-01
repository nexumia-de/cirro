"""Cirro's settings for the shared place search (issue #139). The
geocoder, the switch and the dialog are tested in phosh-toolkit."""

import io
import json
from pathlib import Path

import pytest
from phosh_toolkit import geocode, services

from cirro.namer import Namer
from cirro.nominatim import GEOCODER, SWITCH
from cirro.places import PlaceStore
from tests.main_loop import run_until

SWITCH_FILE = Path(__file__).parent.parent / "data" / "services.json"
REMOTE_URL = "https://raw.githubusercontent.com/nexumia-de/cirro/main/data/services.json"
OTHER = "https://geocoder.example.org/"


@pytest.fixture
def requests(tmp_path, monkeypatch):
    """The URLs asked for; the switch file names OTHER, a search finds
    nothing. The switch starts without a copy in memory or on disk."""
    asked = []

    def urlopen(request, timeout):
        assert request.get_header("User-agent").startswith("Cirro/")
        asked.append(request.full_url)
        if request.full_url == REMOTE_URL:
            return io.BytesIO(json.dumps({"nominatim": {"url": OTHER}}).encode())
        return io.BytesIO(b"[]")

    monkeypatch.setattr("urllib.request.urlopen", urlopen)
    monkeypatch.setattr(geocode, "MIN_INTERVAL", 0)
    monkeypatch.setattr(SWITCH, "_endpoints", None)
    monkeypatch.setattr(SWITCH, "_retry_at", 0.0)
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    monkeypatch.delenv("CIRRO_NOMINATIM_URL", raising=False)
    return asked


def test_repository_file_matches_the_built_in_address():
    """A change to the file is a deliberate switch."""
    assert services.parse(json.loads(SWITCH_FILE.read_text()), SWITCH.defaults) == SWITCH.defaults


def test_cirros_switch_file_moves_the_search(requests, tmp_path):
    assert GEOCODER.search("a town only this test asks for") == []
    assert requests[0] == REMOTE_URL
    assert requests[1].startswith(f"{OTHER}search?")
    # Where installed copies already have it.
    assert json.loads((tmp_path / "cirro" / "services.json").read_text())


def test_the_copy_of_an_older_cirro_is_used(requests, tmp_path):
    (tmp_path / "cirro").mkdir()
    (tmp_path / "cirro" / "services.json").write_text('{"nominatim": {"off": true}}')
    with pytest.raises(services.ServiceOff):
        GEOCODER.reverse(47.99, 7.85)
    assert requests == []


def test_the_environment_overrides_the_file(requests, monkeypatch):
    monkeypatch.setenv("CIRRO_NOMINATIM_URL", "http://localhost:8080")
    GEOCODER.reverse(47.99, 7.85)
    assert [url.split("?")[0] for url in requests] == ["http://localhost:8080/reverse"]


@pytest.mark.parametrize("failure", [services.ServiceOff("off"), ValueError("bad answer")])
def test_a_failed_name_lookup_is_tried_again(tmp_path, monkeypatch, failure):
    """The place keeps its coordinates as title until then."""
    from gi.repository import GLib

    def reverse(*_position):
        raise failure

    monkeypatch.setattr(GEOCODER, "reverse", reverse)
    store = PlaceStore(tmp_path / "places.json")
    place = store.add(47.99, 7.85)
    namer = Namer(store)
    namer.request(place)
    run_until(lambda: namer._retry)
    GLib.source_remove(namer._retry)
    assert not place.default_name
    assert place.title == "47.99° N, 7.85° E"


@pytest.mark.parametrize("answer", [{"address": "Freiburg"}, {"address": {"city": ["Freiburg"]}}])
def test_an_unexpected_answer_does_not_end_the_lookups(tmp_path, monkeypatch, answer):
    """The worker goes on with the next place; the first is tried again."""
    from gi.repository import GLib

    answers = [answer, {"name": "Berlin"}]
    monkeypatch.setattr(GEOCODER, "_get", lambda *_: answers.pop(0))
    store = PlaceStore(tmp_path / "places.json")
    first, second = store.add(47.99, 7.85), store.add(52.52, 13.4)
    namer = Namer(store)
    namer.request(first)
    namer.request(second)
    run_until(lambda: second.default_name == "Berlin")
    assert not first.default_name
    assert first not in namer._pending
    assert namer._retry
    GLib.source_remove(namer._retry)
