"""HTTP GET for every data source, with the app's `User-Agent` (the
services' usage policies ask for it): conditional requests, byte ranges
and gzip, limits for size and time, and the count of received bytes for
the bandwidth measurement (CIRRO_DEBUG=1). urllib on kept connections
(cirro/connections.py), no GTK, so it runs in worker threads; `file:` URLs
serve the recorded data."""

import gzip as gzip_
import http.client
import io
import logging
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from cirro import USER_AGENT, connections

log = logging.getLogger(__name__)
# The most bytes of an answer, as received and unpacked: several times the
# largest known one (a radar tar on a rainy day, 12 MB), and no risk for
# the memory of a phone.
LIMIT = 64 * 1024 * 1024
# Seconds for one answer. Generous, so that it ends only what never comes:
# 0.8 MB of warnings take 100 s where the provider has throttled the
# connection to 64 kbit/s.
DEADLINE = 300
_CHUNK = 64 * 1024
# The most bytes of an error page worth reading to keep the connection.
_ERROR_PAGE = 64 * 1024
# Seconds to wait for it: the caller waits for the error meanwhile.
_ERROR_WAIT = 2

_received = 0
_received_lock = threading.Lock()


def received_bytes():
    return _received


class TooLarge(ValueError):
    """The answer is larger than the caller allows."""


@dataclass(frozen=True)
class Answer:
    body: bytes
    etag: str | None
    kind: str  # the Content-Type


def _read(response, limit, end):
    """The body, at most `limit` bytes of it and until the time `end`."""
    # `length` is what is still to come, None without a Content-Length.
    if (getattr(response, "length", None) or 0) > limit:
        raise TooLarge(f"more than {limit} bytes")
    parts, size = [], 0
    # read1() returns what one read of the socket gives: read(n) would wait
    # for all n bytes, however slowly they come.
    while part := response.read1(_CHUNK):
        parts.append(part)
        size += len(part)
        if size > limit:
            raise TooLarge(f"more than {limit} bytes")
        if time.monotonic() > end:
            raise TimeoutError(f"not complete in time, {size} bytes so far")
    missing = getattr(response, "length", None)
    if missing:  # only read() checks that itself
        raise http.client.IncompleteRead(b"".join(parts), missing)
    return b"".join(parts)


def _finish(error):
    """Read the page of an HTTPError, which nobody looks at, so that the
    next request can use the connection: past frames may be missing (404),
    and the poll mostly gets a 304."""
    try:
        if connections.limit_wait(error.fp, _ERROR_WAIT):
            _read(error, _ERROR_PAGE, time.monotonic() + _ERROR_WAIT)
            connections.keep(error.fp)
    except (OSError, TooLarge, http.client.HTTPException) as reason:
        log.debug("error page not read: %s", reason)
    finally:
        error.close()


def _unpack(body, limit):
    with gzip_.GzipFile(fileobj=io.BytesIO(body)) as packed:
        unpacked = packed.read(limit + 1)
    if len(unpacked) > limit:
        raise TooLarge(f"unpacks to more than {limit} bytes")
    return unpacked


def get(
    url,
    *,
    etag=None,
    byte_range=None,
    gzip=False,
    timeout=30,
    limit=LIMIT,
    deadline=DEADLINE,
):
    """GET `url` → Answer, or None for `304 Not Modified` (with `etag`,
    the one of the copy the caller has). `byte_range`: (first, last) byte
    to ask for. `gzip`: accept a compressed answer. HTTP errors raise
    urllib.error.HTTPError, closed.

    `timeout`: seconds without a sign of the server. `deadline`: seconds
    until the whole body has to be there, else TimeoutError. An answer of
    more than `limit` bytes, also once unpacked, raises TooLarge."""
    headers = {"User-Agent": USER_AGENT}
    if byte_range is not None:
        headers["Range"] = "bytes={}-{}".format(*byte_range)
    if etag:
        headers["If-None-Match"] = etag
    if gzip:
        headers["Accept-Encoding"] = "gzip"
    request = urllib.request.Request(url, headers=headers)
    started = time.monotonic()
    try:
        response = connections.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        _finish(error)
        if error.code == 304:
            log.debug("%s: 304", url[:160])
            return None
        raise
    with response:
        body = _read(response, limit, started + deadline)
        connections.keep(response)
        status = getattr(response, "status", None)
        tag = response.headers.get("ETag")
        kind = response.headers.get("Content-Type", "")
        encoding = response.headers.get("Content-Encoding")
    global _received
    with _received_lock:
        _received += len(body)
    log.debug(
        "%s: %s, %d bytes in %.2f s", url[:160], status, len(body), time.monotonic() - started
    )
    if encoding == "gzip":
        body = _unpack(body, limit)
    if byte_range is not None and status != 206:
        # Server ignored the range: cut the requested part out ourselves.
        first, last = byte_range
        body = body[first : last + 1]
    return Answer(body, tag, kind)
