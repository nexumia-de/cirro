"""Requests of one thread to the same server share a connection, and
fetch.get() keeps its promises on it. Against a real server on this
machine, without TLS: what a handshake costs is not shown here."""

import functools
import http.client
import threading
import time
import urllib.error

import pytest

from cirro import connections, fetch
from tests.local_server import serving


@pytest.fixture(autouse=True)
def own_connections(monkeypatch):
    """None left from an earlier test, and none left for a later one."""
    monkeypatch.setattr(connections, "_thread", connections._Thread())


def answer(handler):
    path = handler.path
    if path == "/unchanged":
        handler.reply(304)
    elif path == "/missing":
        handler.reply(404, b"<html>not here</html>")
    elif path == "/huge-error":
        handler.reply(500, bytes(2 * fetch._ERROR_PAGE))
    elif path == "/stalled-error":  # the page never comes
        handler.send_response(500)
        handler.send_header("Content-Length", "10")
        handler.end_headers()
        handler.rfile.read(1)  # until the client closes the connection
        handler.close_connection = True
    elif path == "/moved":
        handler.reply(302, b"over there", Location="/there")
    elif path == "/last":
        handler.reply(200, b"bye", Connection="close")
    elif path == "/leaves":  # closes without having said so
        handler.reply(200, b"bye")
        handler.close_connection = True
    elif path == "/chunked":
        handler.send_response(200)
        handler.send_header("Transfer-Encoding", "chunked")
        handler.end_headers()
        handler.wfile.write(b"3\r\nabc\r\n2\r\nde\r\n0\r\n\r\n")
    elif path == "/cut-short":
        handler.send_response(200)
        handler.send_header("Content-Length", "10")
        handler.end_headers()
        handler.wfile.write(b"half")
        handler.close_connection = True
    else:
        handler.reply(200, path.encode())


@pytest.fixture
def server():
    with serving(answer) as server:
        yield server


def test_requests_to_a_server_share_a_connection(server):
    for path in ("a", "b", "chunked", "c"):
        body = b"abcde" if path == "chunked" else f"/{path}".encode()
        assert fetch.get(server.url + path).body == body
    assert server.opened == 1


def test_an_unchanged_copy_and_a_missing_file_keep_the_connection(server):
    assert fetch.get(server.url + "unchanged", etag='"1"') is None
    with pytest.raises(urllib.error.HTTPError) as error:
        fetch.get(server.url + "missing")
    assert error.value.code == 404
    assert fetch.get(server.url + "a").body == b"/a"
    assert server.opened == 1


def test_a_redirect_is_followed(server):
    assert fetch.get(server.url + "moved").body == b"/there"
    assert [path for _, path in server.requests] == ["/moved", "/there"]


@pytest.mark.parametrize("path", ["last", "leaves"])
def test_a_connection_the_server_closed_is_opened_again(server, path):
    assert fetch.get(server.url + path).body == b"bye"
    assert server.closed.acquire(timeout=5)
    assert fetch.get(server.url + "a").body == b"/a"
    assert server.requests == [(1, f"/{path}"), (2, "/a")]


def test_a_connection_that_ends_under_a_request_is_opened_again_once(server, monkeypatch):
    """The server closes it just as the request leaves, so looking at the
    connection first does not help."""
    fetch.get(server.url + "a")
    lost = []

    def getresponse(connection):
        if not lost:
            lost.append(connection)
            raise http.client.RemoteDisconnected("closed")
        return original(connection)

    original = http.client.HTTPConnection.getresponse
    monkeypatch.setattr(http.client.HTTPConnection, "getresponse", getresponse)
    assert fetch.get(server.url + "b").body == b"/b"
    assert server.opened == 2
    assert lost[0].sock is None


def test_a_new_connection_that_fails_is_not_tried_again(server, monkeypatch):
    calls = []

    def getresponse(connection):
        calls.append(connection)
        raise http.client.RemoteDisconnected("closed")

    monkeypatch.setattr(http.client.HTTPConnection, "getresponse", getresponse)
    with pytest.raises(http.client.RemoteDisconnected):
        fetch.get(server.url + "a")
    assert len(calls) == 1


def test_a_timeout_on_a_kept_connection_is_not_tried_again(server, monkeypatch):
    """The server has had its time."""
    fetch.get(server.url + "a")
    calls = []

    def getresponse(connection):
        calls.append(connection.sock.gettimeout())
        raise TimeoutError

    monkeypatch.setattr(http.client.HTTPConnection, "getresponse", getresponse)
    with pytest.raises(TimeoutError):
        fetch.get(server.url + "b", timeout=7)
    assert calls == [7]  # of this request, not of the one before


def test_a_body_not_read_to_its_end_closes_the_connection(server):
    """What is left of it would be taken for the next answer."""
    with pytest.raises(fetch.TooLarge):
        fetch.get(server.url + "a-long-path", limit=3)
    assert server.closed.acquire(timeout=5)
    with pytest.raises(urllib.error.HTTPError):
        fetch.get(server.url + "huge-error")
    assert server.closed.acquire(timeout=5)
    with pytest.raises(http.client.IncompleteRead):
        fetch.get(server.url + "cut-short")
    assert fetch.get(server.url + "a").body == b"/a"
    assert server.opened == 4


def test_an_error_does_not_wait_for_its_page(server, monkeypatch):
    monkeypatch.setattr(fetch, "_ERROR_WAIT", 0.1)
    started = time.monotonic()
    with pytest.raises(urllib.error.HTTPError) as error:
        fetch.get(server.url + "stalled-error", timeout=20)
    assert error.value.code == 500
    assert time.monotonic() - started < 10
    assert server.closed.acquire(timeout=5)
    assert fetch.get(server.url + "a").body == b"/a"


def test_a_connection_from_another_address_is_not_used_again(server, monkeypatch):
    """A phone that left the Wi-Fi: its old connections are silent, and a
    request on one would hang. Here the first one comes from 127.0.0.2, and
    the machine would now use 127.0.0.1."""
    with monkeypatch.context() as patch:
        init = functools.partialmethod(
            http.client.HTTPConnection.__init__, source_address=("127.0.0.2", 0)
        )
        patch.setattr(http.client.HTTPConnection, "__init__", init)
        fetch.get(server.url + "a")
    fetch.get(server.url + "b")
    fetch.get(server.url + "c")
    assert server.requests == [(1, "/a"), (2, "/b"), (2, "/c")]


def test_a_connection_that_lay_unused_is_not_used_again(server, monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(connections, "boot_seconds", lambda: now[0])
    fetch.get(server.url + "a")
    now[0] += connections.IDLE - 1
    fetch.get(server.url + "b")
    assert server.opened == 1
    now[0] += connections.IDLE
    fetch.get(server.url + "c")
    assert server.opened == 2


def test_each_thread_has_its_connection_and_closes_it_at_its_end(server):
    fetch.get(server.url + "a")
    thread = threading.Thread(target=fetch.get, args=(server.url + "b",))
    thread.start()
    thread.join()
    assert server.closed.acquire(timeout=5)
    time.sleep(0.05)
    assert not server.closed.acquire(blocking=False)  # only that one
    fetch.get(server.url + "c")
    assert server.requests == [(1, "/a"), (2, "/b"), (1, "/c")]


def test_the_proxy_of_the_environment_is_used(server, monkeypatch):
    for name in ("no_proxy", "NO_PROXY", "HTTP_PROXY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("http_proxy", server.url)
    connections._opener.cache_clear()
    try:
        for path in ("a", "b"):
            url = f"http://example.invalid/{path}"
            assert fetch.get(url).body == url.encode()
    finally:
        connections._opener.cache_clear()
    assert server.opened == 1


def test_a_recorded_file_is_read(tmp_path):
    (tmp_path / "file").write_bytes(b"0123456789")
    url = (tmp_path / "file").as_uri()
    assert fetch.get(url, byte_range=(2, 5)).body == b"2345"
