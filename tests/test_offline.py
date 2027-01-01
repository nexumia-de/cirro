"""No test reaches the network, in whatever order or selection the tests
run (issue #208, tests/offline.py). What this does not show: a library
that opens connections of its own, as libsoup does for the map; that was
checked once with strace (docs/dev-environment.md)."""

import os
import socket
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

import pytest

from cirro import fetch
from tests.main_loop import run_for, run_until

ROOT = Path(__file__).resolve().parent.parent


def test_a_request_to_a_server_fails_as_without_a_network():
    with pytest.raises(urllib.error.URLError, match="no network in the tests"):
        fetch.get("https://opendata.dwd.de/")


def test_an_address_is_not_reached_either():
    """Without a name to look up; 192.0.2.1 is reserved for examples."""
    with socket.socket() as client, pytest.raises(OSError, match="no network in the tests"):
        client.connect(("192.0.2.1", 443))


def test_a_proxy_on_this_computer_is_no_way_out():
    assert not {"http", "https", "all"} & urllib.request.getproxies().keys()


def test_a_server_of_a_test_is_reached():
    with (
        socket.create_server(("127.0.0.1", 0)) as server,
        socket.create_connection(server.getsockname(), timeout=5),
    ):
        pass


def test_the_shared_warnings_are_not_live(application):
    """The application of all tests, whichever of them asks first."""
    app, _ = application
    source = app.warnings
    source.hold("test", True)
    try:
        assert not source._active and not source._loading
    finally:
        source.hold("test", False)


def test_the_map_has_no_server(make):
    window, _ = make()
    source = window.map.get_map_source()
    assert source.get_id() == "osm-mapnik"
    assert "OpenStreetMap" in source.get_license()
    window.present()
    run_until(window.get_mapped)
    run_for(1)
    # libshumate keeps every tile it downloads.
    cache = Path(os.environ["XDG_CACHE_HOME"])
    assert not list(cache.glob("shumate/**/*.png"))


def test_a_process_of_a_test_is_offline_too():
    code = "from tests import offline; offline.block(); from cirro import fetch; "
    code += "fetch.get('https://opendata.dwd.de/')"
    path = os.pathsep.join([str(ROOT), str(ROOT / "toolkit/lib")])
    done = subprocess.run(
        [sys.executable, "-c", code],
        env={**os.environ, "PYTHONPATH": path},
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert "no network in the tests" in done.stderr
