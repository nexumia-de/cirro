"""Downloads of the RV nowcast composite from DWD open data.

Polling uses a conditional range request on `composite_rv_LATEST.tar`:
the first tar header names the analysis, and `If-None-Match` answers
`304` while nothing changed. The analysis and its 24 forecasts then come
from the immutable timestamped tar; past analyses are the first member
of older tars, fetched with two range requests each
(docs/data-sources.md, section 1). No GTK, so it runs in worker threads.
"""

import io
import re
import tarfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from cirro import fetch

BASE_URL = "https://opendata.dwd.de/weather/radar/composite/rv/"
LATEST = "composite_rv_LATEST.tar"
# A tar on a rainy day has 12 MB, which take 25 min at 64 kbit/s (a
# throttled mobile connection): slow, but it arrives.
TAR_DEADLINE = 30 * 60
_MEMBER = re.compile(r"composite_rv_(\d{8}_\d{4})_000-hd5")
_STAMP = "%Y%m%d_%H%M"


def stamp(time_):
    """UTC datetime → the `YYYYMMDD_HHMM` part of DWD file names."""
    return time_.astimezone(UTC).strftime(_STAMP)


def parse_stamp(text):
    return datetime.strptime(text, _STAMP).replace(tzinfo=UTC)


def tar_url(analysis_time, base_url=BASE_URL):
    return f"{base_url}composite_rv_{stamp(analysis_time)}.tar"


def _header(data):
    return tarfile.TarInfo.frombuf(data, tarfile.ENCODING, "surrogateescape")


@dataclass(frozen=True)
class Latest:
    analysis_time: datetime
    etag: str | None


def poll_latest(etag=None, base_url=BASE_URL):
    """Analysis time of `composite_rv_LATEST.tar`, or None if its ETag is
    still `etag`. Costs one 512-byte range request."""
    answer = fetch.get(base_url + LATEST, byte_range=(0, 511), etag=etag)
    if answer is None:
        return None
    header = _header(answer.body)
    match = _MEMBER.fullmatch(header.name)
    if not match:
        raise ValueError(f"unexpected first tar member {header.name!r}")
    return Latest(parse_stamp(match[1]), answer.etag)


def fetch_tar(analysis_time, base_url=BASE_URL):
    """All members (name, HDF5 bytes) of the tar of one analysis: the
    analysis itself and its forecasts up to +120 min."""
    data = fetch.get(tar_url(analysis_time, base_url), deadline=TAR_DEADLINE).body
    # "r:": not compressed, as DWD's are; any other would be unpacked
    # without a limit. Only a sparse member is larger than its part of the tar.
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
        members = [member for member in tar.getmembers() if member.isfile()]
        if sum(member.size for member in members) > fetch.LIMIT:
            raise fetch.TooLarge(f"the tar unpacks to more than {fetch.LIMIT} bytes")
        return [(member.name, tar.extractfile(member).read()) for member in members]


def fetch_analysis(analysis_time, base_url=BASE_URL):
    """(member name, HDF5 bytes) of one analysis frame, without the
    forecasts: the first tar member, fetched with two range requests."""
    url = tar_url(analysis_time, base_url)
    data = fetch.get(url, byte_range=(0, 511)).body
    header = _header(data)
    if header.name != f"composite_rv_{stamp(analysis_time)}_000-hd5":
        raise ValueError(f"unexpected first tar member {header.name!r}")
    data = fetch.get(url, byte_range=(512, 511 + header.size)).body
    if len(data) != header.size:
        raise ValueError(f"short read: {len(data)} of {header.size} bytes")
    return header.name, data


# Refresh policy (docs/radar-architecture.md, RadarSource).
STEP = timedelta(minutes=5)
# A new analysis appears 3–4 min after its nominal time.
PUBLISH_DELAY = timedelta(minutes=4)
RETRY = timedelta(minutes=1)
# How long to retry every minute when a new analysis is late.
RETRY_FOR = timedelta(minutes=10)
POLL = timedelta(minutes=5)
# On a metered connection with "Save Mobile Data" on (issue #34): one
# analysis in three, a third of the bandwidth (docs/radar-architecture.md).
METERED_STEP = timedelta(minutes=15)
# Older data is not shown as current (stale guard).
STALE_AFTER = timedelta(minutes=30)


def next_poll(analysis_time, now, metered=False):
    """Delay until the next poll, given the newest analysis we have.
    `metered`: wait for the analysis 15 min later and retry every 5 min
    instead of every minute."""
    if metered:
        if analysis_time is None:
            return POLL
        due = analysis_time + METERED_STEP + PUBLISH_DELAY
        return due - now if due - now >= RETRY else POLL
    if analysis_time is None:
        return POLL
    due = analysis_time + STEP + PUBLISH_DELAY
    if due - now >= RETRY:
        return min(due - now, POLL)
    return RETRY if now - due < RETRY_FOR else POLL


def is_stale(analysis_time, now):
    return analysis_time is None or now - analysis_time > STALE_AFTER
