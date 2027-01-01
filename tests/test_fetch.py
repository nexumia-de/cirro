"""The one HTTP GET of the app: what each data source needs from it.
Ranges, ETags and the `User-Agent` against a server: tests/test_source.py."""

import gzip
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

    def read(self):
        return self._body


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
