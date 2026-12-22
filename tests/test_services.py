"""Service switch for the Nominatim endpoint (issue #115)."""

import io
import json
import os
import urllib.error
from pathlib import Path

import pytest

from cirro import geocode, services

SWITCH_FILE = Path(__file__).parent.parent / "data" / "services.json"
OTHER = "https://geocoder.example.org/"


class Remote:
    """Stands in for urlopen; counts requests and checks the User-Agent."""

    def __init__(self, body=None, error=None):
        self.body, self.error, self.calls = body, error, 0

    def __call__(self, request, timeout):
        self.calls += 1
        assert request.get_header("User-agent").startswith("Cirro/")
        assert request.full_url == services.REMOTE_URL
        if self.error:
            raise self.error
        return io.BytesIO(self.body)


def switch_file(url=OTHER, off=False):
    return json.dumps({"nominatim": {"url": url, "off": off}}).encode()


@pytest.fixture
def remote(monkeypatch):
    def install(**kwargs):
        fake = Remote(**kwargs)
        monkeypatch.setattr(services.urllib.request, "urlopen", fake)
        return fake

    monkeypatch.delenv(services.NOMINATIM_ENV, raising=False)
    return install


def test_repository_file_matches_the_built_in_endpoint():
    assert services.parse(json.loads(SWITCH_FILE.read_text())) == services.DEFAULTS


def test_remote_file_switches_and_is_cached(tmp_path, remote):
    fake = remote(body=switch_file())
    path = tmp_path / "cirro" / "services.json"
    switch = services.Switch(path)
    assert switch.endpoint("nominatim").url == OTHER
    assert switch.endpoint("nominatim").url == OTHER
    assert fake.calls == 1
    # A later run reads the cached copy and does not fetch within a day.
    assert services.Switch(path).endpoint("nominatim").url == OTHER
    assert fake.calls == 1


def test_fetched_again_after_a_day(tmp_path, remote):
    path = tmp_path / "services.json"
    path.write_bytes(switch_file())
    old = path.stat().st_mtime - services.MAX_AGE - 1
    os.utime(path, (old, old))
    fake = remote(body=switch_file(url="https://new.example.org"))
    assert services.Switch(path).endpoint("nominatim").url == "https://new.example.org/"
    assert fake.calls == 1


def test_offline_falls_back_and_retries_later(tmp_path, remote, monkeypatch):
    fake = remote(error=OSError("offline"))
    switch = services.Switch(tmp_path / "services.json")
    assert switch.endpoint("nominatim") == services.DEFAULTS["nominatim"]
    assert switch.endpoint("nominatim") == services.DEFAULTS["nominatim"]
    assert fake.calls == 1
    now = services.time.time()
    monkeypatch.setattr(services.time, "time", lambda: now + services.RETRY_AFTER + 1)
    switch.endpoint("nominatim")
    assert fake.calls == 2


def test_offline_keeps_a_stale_cached_copy(tmp_path, remote):
    path = tmp_path / "services.json"
    path.write_bytes(switch_file())
    os.utime(path, (0, 0))
    remote(error=OSError("offline"))
    assert services.Switch(path).endpoint("nominatim").url == OTHER


@pytest.mark.parametrize(
    "body",
    [
        b"not json",
        b"[]",
        b'{"nominatim": {"url": "http://plain.example/"}}',
        b'{"nominatim": {"url": "https://"}}',
        b'{"nominatim": {"off": "true"}}',
        b'{"nominatim": []}',
        b"[" * 8000 + b"]" * 8000,
        b" " * 20000,
    ],
)
def test_bad_file_keeps_the_built_in_endpoint(tmp_path, remote, body):
    remote(body=body)
    switch = services.Switch(tmp_path / "services.json")
    assert switch.endpoint("nominatim") == services.DEFAULTS["nominatim"]


def test_bad_file_keeps_the_last_good_copy(tmp_path, remote):
    path = tmp_path / "services.json"
    path.write_bytes(switch_file())
    os.utime(path, (0, 0))
    remote(body=b'{"nominatim": {"url": "http://typo.example/"}}')
    assert services.Switch(path).endpoint("nominatim").url == OTHER
    assert path.read_bytes() == switch_file()


def test_server_error_keeps_the_last_good_copy(tmp_path, remote):
    path = tmp_path / "services.json"
    path.write_bytes(switch_file())
    os.utime(path, (0, 0))
    remote(error=urllib.error.HTTPError(services.REMOTE_URL, 500, "error", {}, None))
    assert services.Switch(path).endpoint("nominatim").url == OTHER


def test_deleted_file_restores_the_built_in_endpoint(tmp_path, remote):
    path = tmp_path / "services.json"
    path.write_bytes(switch_file(off=True))
    os.utime(path, (0, 0))
    remote(error=urllib.error.HTTPError(services.REMOTE_URL, 404, "not found", {}, None))
    assert services.Switch(path).endpoint("nominatim") == services.DEFAULTS["nominatim"]
    assert json.loads(path.read_text()) == {}


def test_off_needs_no_url(tmp_path, remote):
    remote(body=b'{"nominatim": {"off": true}}')
    endpoint = services.Switch(tmp_path / "services.json").endpoint("nominatim")
    assert endpoint == services.Endpoint(services.DEFAULTS["nominatim"].url, True)


def test_copy_from_the_future_is_fetched_again(tmp_path, remote):
    path = tmp_path / "services.json"
    path.write_bytes(switch_file())
    future = services.time.time() + 365 * 24 * 3600
    os.utime(path, (future, future))
    fake = remote(body=b"{}")
    assert services.Switch(path).endpoint("nominatim") == services.DEFAULTS["nominatim"]
    assert fake.calls == 1


def test_entry_removed_restores_the_built_in_endpoint(tmp_path, remote):
    path = tmp_path / "services.json"
    path.write_bytes(switch_file())
    os.utime(path, (0, 0))
    remote(body=b"{}")
    assert services.Switch(path).endpoint("nominatim") == services.DEFAULTS["nominatim"]
    assert json.loads(path.read_text()) == {}


def test_off_raises_and_geocode_sends_nothing(tmp_path, remote, monkeypatch):
    path = tmp_path / "services.json"
    path.write_bytes(switch_file(off=True))
    fake = remote(error=AssertionError("no request expected"))
    monkeypatch.setattr(services, "_switch", services.Switch(path))
    with pytest.raises(services.ServiceOff):
        geocode.reverse(47.99, 7.85)
    assert fake.calls == 0
    # Callers treat it like being offline.
    assert issubclass(services.ServiceOff, OSError)


def test_environment_overrides_the_switch(monkeypatch):
    def fail(*_args, **_kwargs):
        raise AssertionError("no switch request expected")

    monkeypatch.setattr(services.urllib.request, "urlopen", fail)
    monkeypatch.setenv(services.NOMINATIM_ENV, "http://localhost:8080")
    assert services.nominatim() == "http://localhost:8080/"
    monkeypatch.setenv(services.NOMINATIM_ENV, "off")
    with pytest.raises(services.ServiceOff):
        services.nominatim()


def test_cache_follows_xdg_cache_home(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert services.cache_path() == tmp_path / "cirro" / "services.json"
