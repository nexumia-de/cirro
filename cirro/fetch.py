"""HTTP GET for every data source, with the app's `User-Agent` (the
services' usage policies ask for it): conditional requests, byte ranges
and gzip, and the count of received bytes for the bandwidth measurement
(CIRRO_DEBUG=1). urllib, no GTK, so it runs in worker threads; `file:`
URLs serve the recorded data."""

import gzip as gzip_
import logging
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass

from cirro import USER_AGENT

log = logging.getLogger(__name__)
_received = 0
_received_lock = threading.Lock()


def received_bytes():
    return _received


@dataclass(frozen=True)
class Answer:
    body: bytes
    etag: str | None
    kind: str  # the Content-Type


def get(url, *, etag=None, byte_range=None, gzip=False, timeout=30):
    """GET `url` → Answer, or None for `304 Not Modified` (with `etag`,
    the one of the copy the caller has). `byte_range`: (first, last) byte
    to ask for. `gzip`: accept a compressed answer. HTTP errors raise
    urllib.error.HTTPError."""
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
        response = urllib.request.urlopen(request, timeout=timeout)
    except urllib.error.HTTPError as error:
        if error.code == 304:
            log.debug("%s: 304", url[:160])
            return None
        raise
    with response:
        body = response.read()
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
        body = gzip_.decompress(body)
    if byte_range is not None and status != 206:
        # Server ignored the range: cut the requested part out ourselves.
        first, last = byte_range
        body = body[first : last + 1]
    return Answer(body, tag, kind)
