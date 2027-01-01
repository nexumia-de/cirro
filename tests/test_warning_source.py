"""WarningSource with a fake server (issue #189): what is shown offline
and after errors, and that the main thread neither reads nor parses.
What this does not show: DWD's own server and the phone's speed."""

import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError

import pytest

gi = pytest.importorskip("gi")


from cirro import USER_AGENT  # noqa: E402
from cirro.warnings import cap, source  # noqa: E402
from tests.main_loop import run_until  # noqa: E402
from tests.test_warnings import change_one  # noqa: E402

ZIP = next((Path(__file__).parent / "data" / "cap").glob("*.zip")).read_bytes()
NOW = datetime(2026, 11, 22, 4, 45, tzinfo=UTC)
OFFLINE = URLError("offline")


class Server:
    """Gives `answers` in turn; the last one again and again."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.asked = []  # the ETag of every request

    def __call__(self, etag=None):
        self.asked.append(etag)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        return answer


class Clock:
    time = NOW

    def __call__(self):
        return self.time


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def make(tmp_path, clock):
    """make(answer, …) → (source, server, its delays until the next poll)."""
    sources = []

    def build(*answers):
        server = Server(*answers)
        made = source.WarningSource(source.DiskCache(tmp_path), fetcher=server, now=clock)
        sources.append(made)
        delays = []
        schedule = made._schedule
        made._schedule = lambda delay: (delays.append(delay), schedule(delay))
        return made, server, delays

    yield build
    for made in sources:
        made.hold("test", False)


def poll(made):
    """One poll and its answer: the first by asking for warnings, the
    others with Reload."""
    if made._active:
        made.refresh()
    else:
        made.hold("test", True)
    run_until(lambda: not made._loading)


def save(tmp_path, checked, etag='"old"', data=ZIP):
    source.DiskCache(tmp_path).save(data, etag, checked)


def test_a_download_is_shown_and_saved(make, tmp_path):
    made, server, delays = make((ZIP, '"new"'))
    changes = []
    made.connect("changed", lambda *_: changes.append(len(made.warnings)))
    assert made.warnings == []
    poll(made)
    assert changes == [50]
    assert made.checked == NOW and not made.outdated
    assert source.DiskCache(tmp_path).load() == (ZIP, '"new"', NOW)
    assert delays == [source.POLL]
    poll(made)
    assert server.asked == [None, '"new"']


def test_reading_and_parsing_run_in_the_worker(make, tmp_path, monkeypatch):
    save(tmp_path, NOW)
    threads = []

    def spy(owner, name):
        real = getattr(owner, name)

        def call(*args):
            threads.append((name, threading.current_thread() is threading.main_thread()))
            return real(*args)

        monkeypatch.setattr(owner, name, call)

    spy(cap, "parse_zip")
    for name in ("load", "save"):
        spy(source.DiskCache, name)
    made, _, _ = make((ZIP, '"new"'))
    assert threads == []  # nothing before the window exists
    poll(made)
    steps = ("load", "parse_zip", "parse_zip", "save")
    assert threads == [(name, False) for name in steps]


def test_one_malformed_alert_keeps_the_others(make):
    made, server, _ = make((change_one(b"</alert>", b""), '"new"'), None)
    poll(made)
    assert len(made.warnings) == 49
    poll(made)
    assert server.asked == [None, '"new"']  # not downloaded again


def test_saved_warnings_show_before_the_answer(make, tmp_path):
    save(tmp_path, NOW - timedelta(minutes=5))
    answer = threading.Event()
    made, server, _ = make(None)
    made._fetch = lambda etag: answer.wait(10) and server(etag)
    shown = []
    made.connect("changed", lambda *_: (shown.append(len(made.warnings)), answer.set()))
    poll(made)
    assert shown == [50]
    assert server.asked == ['"old"']


def test_offline_the_saved_warnings_become_outdated(make, tmp_path, clock):
    save(tmp_path, NOW - timedelta(minutes=50))
    made, _, delays = make(OFFLINE)
    told = []
    made.connect("notify::outdated", lambda *_: told.append(made.outdated))
    poll(made)
    assert len(made.warnings) == 50 and not made.outdated
    clock.time += timedelta(minutes=11)
    poll(made)
    poll(made)
    assert made.outdated and told == [True, True]  # the second: older now
    assert made.checked == NOW - timedelta(minutes=50)
    assert set(delays) == {source.RETRY}


def test_a_returning_window_asks_when_the_status_is_old(make, clock):
    """With notifications on, polling never stopped, but its timer stood
    still while the phone slept."""
    made, server, _ = make((ZIP, '"new"'), None)
    poll(made)
    made.hold("window", True)
    assert not made._loading  # current: the timer is enough
    made.hold("window", False)
    clock.time += timedelta(hours=9)
    made.hold("window", True)
    assert made._loading
    run_until(lambda: not made._loading)
    made.hold("window", False)
    assert made.checked == clock.time and len(server.asked) == 2


def test_an_unsaved_download_does_not_renew_the_saved_one(make, tmp_path, clock, monkeypatch):
    save(tmp_path, NOW - timedelta(days=1))
    made, _, _ = make((ZIP, '"new"'), None)
    monkeypatch.setattr(source.DiskCache, "save", lambda *_: None)  # disk full
    poll(made)
    poll(made)
    assert made.checked == NOW
    assert source.DiskCache(tmp_path).load() == (ZIP, '"old"', NOW - timedelta(days=1))


def test_an_unchanged_status_is_current_again(make, tmp_path):
    save(tmp_path, NOW - timedelta(days=1))
    made, _, _ = make(OFFLINE, None)
    poll(made)
    assert made.outdated
    poll(made)
    assert not made.outdated and made.checked == NOW
    assert source.DiskCache(tmp_path).load() == (ZIP, '"old"', NOW)


def test_offline_at_the_first_start(make):
    made, _, _ = make(OFFLINE)
    poll(made)
    assert made.outdated and made.checked is None and made.warnings == []


def test_a_time_in_the_future_does_not_hide_the_age(make, tmp_path):
    save(tmp_path, NOW + timedelta(days=1))  # the clock was wrong
    made, _, _ = make(OFFLINE)
    poll(made)
    assert made.outdated


def test_an_unreadable_download_keeps_the_old_list(make, tmp_path, clock):
    made, server, delays = make((ZIP, '"new"'), (b"no zip", '"bad"'))
    poll(made)
    clock.time += timedelta(hours=2)
    poll(made)
    assert len(made.warnings) == 50 and made.outdated
    assert source.DiskCache(tmp_path).load() == (ZIP, '"new"', NOW)
    # Not every 2 min: it is downloaded again each time.
    assert delays == [source.POLL, source.POLL]


def test_an_unreadable_cache_is_downloaded_again(make, tmp_path):
    save(tmp_path, NOW, data=b"no zip")
    made, server, _ = make((ZIP, '"new"'))
    poll(made)
    assert server.asked == [None]
    assert len(made.warnings) == 50


def test_recorded_mode_never_asks(tmp_path, clock):
    server = Server((ZIP, None))
    made = source.WarningSource(source.DiskCache(tmp_path), live=False, fetcher=server, now=clock)
    made.hold("test", True)
    made.refresh()
    assert not made._loading and server.asked == [] and not made.outdated


def test_metered_polls_are_rarer_and_back_at_once(make):
    made, _, delays = make((ZIP, '"new"'), None)
    made.set_metered(True)
    poll(made)
    assert delays == [source.METERED_POLL]
    made.set_metered(False)
    assert delays == [source.METERED_POLL, source.POLL]


def test_the_time_of_a_cache_without_one_is_its_download(tmp_path):
    """Written by version 0.9.1 or older, or unreadable."""
    save(tmp_path, NOW)
    downloaded = datetime.fromtimestamp((tmp_path / "status-EN.zip").stat().st_mtime, UTC)
    for broken in (b"yesterday", b"2026-11-22T04:45:00", b"\xff"):
        (tmp_path / "status-EN.checked").write_bytes(broken)
        assert source.DiskCache(tmp_path).load() == (ZIP, '"old"', downloaded)
    (tmp_path / "status-EN.checked").unlink()
    (tmp_path / "status-EN.etag").unlink()
    assert source.DiskCache(tmp_path).load() == (ZIP, None, downloaded)


@pytest.fixture
def dwd():
    """(URL of a local server with the status under ETag "1", the headers
    of its requests); any other path is an error of the server."""
    asked = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            asked.append(self.headers)
            if self.path != "/status.zip":
                self.send_error(503)
                return
            unchanged = self.headers.get("If-None-Match") == '"1"'
            self.send_response(304 if unchanged else 200)
            self.send_header("ETag", '"1"')
            self.send_header("Content-Length", "0" if unchanged else str(len(ZIP)))
            self.end_headers()
            if not unchanged:
                self.wfile.write(ZIP)

        def log_message(self, *_):
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}/status.zip", asked
        server.shutdown()


def test_the_download_is_repeated_only_when_it_changed(dwd):
    url, asked = dwd
    assert source.fetch(url=url) == (ZIP, '"1"')
    assert source.fetch('"1"', url) is None
    assert source.fetch('"0"', url) == (ZIP, '"1"')
    assert [headers["If-None-Match"] for headers in asked] == [None, '"1"', '"0"']
    assert all(headers["User-Agent"] == USER_AGENT for headers in asked)
    with pytest.raises(HTTPError):
        source.fetch('"1"', url + ".old")
