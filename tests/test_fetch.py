"""The one HTTP GET of the app: what each data source needs from it.
Ranges, ETags and the `User-Agent` against a server: tests/test_source.py."""

import gzip
import http.client
import socket
import threading
import urllib.error

import pytest

from cirro import USER_AGENT, fetch


class Response:
    def __init__(self, body, headers=None, status=200):
        self._body, self.headers, self.status = body, headers or {}, status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read1(self, size):
        """As a socket: some of what is left, at most `size`."""
        part, self._body = self._body[: min(size, 7)], self._body[min(size, 7) :]
        return part


@pytest.fixture
def server(monkeypatch):
    """server(response or error) → the requests made."""
    requests = []

    def serve(answer):
        def urlopen(request, timeout):
            requests.append(request)
            if isinstance(answer, Exception):
                raise answer
            return answer

        monkeypatch.setattr(fetch.urllib.request, "urlopen", urlopen)
        return requests

    return serve


def test_every_request_names_the_app(server):
    requests = server(Response(b"data", {"ETag": '"1"', "Content-Type": "text/plain"}))
    assert fetch.get("https://example.invalid/a") == fetch.Answer(b"data", '"1"', "text/plain")
    assert dict(requests[0].header_items()) == {"User-agent": USER_AGENT}


def test_a_compressed_answer_is_unpacked_and_counted_as_received(server):
    packed = gzip.compress(b"<xml/>" * 100)
    requests = server(Response(packed, {"Content-Encoding": "gzip"}))
    before = fetch.received_bytes()
    assert fetch.get("https://example.invalid/a", gzip=True).body == b"<xml/>" * 100
    assert requests[0].get_header("Accept-encoding") == "gzip"
    assert fetch.received_bytes() - before == len(packed)


def test_a_server_without_ranges_still_gives_the_part(server):
    """As `file:` URLs of the recorded data do."""
    requests = server(Response(b"0123456789", status=None))
    assert fetch.get("file:///a", byte_range=(2, 5)).body == b"2345"
    assert requests[0].get_header("Range") == "bytes=2-5"
    server(Response(b"2345", status=206))
    assert fetch.get("https://example.invalid/a", byte_range=(2, 5)).body == b"2345"


def test_an_unchanged_copy_is_none_and_other_errors_raise(server):
    requests = server(urllib.error.HTTPError("https://example.invalid/a", 304, "", {}, None))
    assert fetch.get("https://example.invalid/a", etag='"1"') is None
    assert requests[0].get_header("If-none-match") == '"1"'
    server(urllib.error.HTTPError("https://example.invalid/a", 500, "boom", {}, None))
    with pytest.raises(urllib.error.HTTPError):
        fetch.get("https://example.invalid/a")


def test_an_answer_over_the_limit_is_refused(server):
    server(Response(b"0123456789"))
    assert fetch.get("https://example.invalid/a", limit=10).body == b"0123456789"
    server(Response(b"0123456789"))
    with pytest.raises(fetch.TooLarge):
        fetch.get("https://example.invalid/a", limit=9)


def test_an_answer_that_unpacks_over_the_limit_is_refused(server):
    packed = gzip.compress(bytes(100_000))
    server(Response(packed, {"Content-Encoding": "gzip"}))
    assert len(fetch.get("https://example.invalid/a", gzip=True, limit=100_000).body) == 100_000
    server(Response(packed, {"Content-Encoding": "gzip"}))
    with pytest.raises(fetch.TooLarge):
        fetch.get("https://example.invalid/a", gzip=True, limit=99_999)


@pytest.fixture
def raw_server():
    """raw_server(head, chunk) → the URL of a real connection that sends
    the head and then `chunk` every 20 ms, until the client leaves; without
    `chunk` it closes after the head."""
    listener = socket.create_server(("127.0.0.1", 0))

    def serve(head, chunk=b""):
        def answer():
            connection, _ = listener.accept()
            with connection:
                connection.recv(4096)
                connection.sendall(head)
                while chunk and not done.wait(0.02):
                    try:
                        connection.sendall(chunk)
                    except OSError:
                        return

        threading.Thread(target=answer, daemon=True).start()
        return f"http://127.0.0.1:{listener.getsockname()[1]}/"

    done = threading.Event()
    yield serve
    done.set()
    listener.close()


def test_an_answer_that_trickles_in_ends_at_the_deadline(raw_server):
    """Each part comes well within `timeout`, which alone never ends it."""
    url = raw_server(b"HTTP/1.1 200 OK\r\nContent-Length: 1000000\r\n\r\n", b"x")
    with pytest.raises(TimeoutError):
        fetch.get(url, timeout=5, deadline=0.3)


def test_an_announced_size_over_the_limit_is_refused_unread(raw_server):
    url = raw_server(b"HTTP/1.1 200 OK\r\nContent-Length: 1000000\r\n\r\n", b"x")
    with pytest.raises(fetch.TooLarge):
        fetch.get(url, timeout=5, limit=999_999, deadline=3)


def test_an_answer_cut_short_is_an_error(raw_server):
    url = raw_server(b"HTTP/1.1 200 OK\r\nContent-Length: 10\r\n\r\nhalf")
    with pytest.raises(http.client.IncompleteRead):
        fetch.get(url, timeout=5)
