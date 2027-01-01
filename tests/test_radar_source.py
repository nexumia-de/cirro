"""RadarSource refresh cycle with the downloads replaced by recorded
members (see test_frames.py), driven by a GLib main loop."""

import io
import tarfile
import urllib.error
from datetime import timedelta
from pathlib import Path

import pytest

pytest.importorskip("h5py")
gi = pytest.importorskip("gi")
from test_frames import STEP, T0, member  # noqa: E402

from cirro import frames, radar_source, source  # noqa: E402
from tests.local_server import serving  # noqa: E402
from tests.main_loop import run_pending, run_until  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def fake_dwd(monkeypatch):
    calls = []
    state = {"t0": T0, "missing": {T0 - 3 * STEP}}

    def poll_latest(etag=None, base_url=None):
        calls.append("poll")
        tag = f'"{state["t0"]:%H%M}"'
        return None if etag == tag else source.Latest(state["t0"], tag)

    def fetch_tar(analysis, base_url=None):
        calls.append(f"tar {analysis:%H%M}")
        return [member(analysis, lead) for lead in range(0, 125, 5)]

    def fetch_analysis(analysis, base_url=None):
        calls.append(f"past {analysis:%H%M}")
        if analysis in state["missing"]:
            raise urllib.error.HTTPError("url", 404, "Not Found", None, None)
        return member(analysis, 0)

    monkeypatch.setattr(source, "poll_latest", poll_latest)
    monkeypatch.setattr(source, "fetch_tar", fetch_tar)
    monkeypatch.setattr(source, "fetch_analysis", fetch_analysis)
    return calls, state


def test_refresh_cycle(fake_dwd, tmp_path):
    calls, state = fake_dwd
    now = {"t": T0 + timedelta(minutes=4)}
    rs = radar_source.RadarSource(frames.FrameStore(tmp_path), now=lambda: now["t"])
    changes = []
    rs.connect("changed", lambda *_: changes.append(len(rs.store.timeline())))

    rs.start()
    run_until(lambda: not rs.loading)
    assert calls[:2] == ["poll", "tar 2110"]
    assert len([c for c in calls if c.startswith("past")]) == 12
    # 25 frames of the tar plus 11 past analyses; 20:55 is not on the server.
    assert len(rs.store.timeline()) == 36 and changes[-1] == 36
    assert not rs.stale

    # Nothing new: one 304 poll, the missing frame is not asked for again.
    calls.clear()
    rs.refresh()
    run_until(lambda: not rs.loading)
    assert calls == ["poll"]

    # A new analysis: one tar, and only the frame that became past.
    state["t0"] = T0 + STEP
    now["t"] = T0 + timedelta(minutes=9)
    calls.clear()
    rs.refresh()
    run_until(lambda: not rs.loading)
    assert calls == ["poll", "tar 2115"]
    assert rs.store.analysis_time == T0 + STEP


def test_filling_the_past_hour_takes_one_connection(tmp_path):
    """Issue #209: each of the 26 requests had its own, with a handshake."""
    analyses = [T0 - i * STEP for i in range(13)]
    tars = {}
    for analysis in analyses:
        buffer = io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as tar:
            for lead in (0, 5) if analysis == T0 else (0,):
                name, data = member(analysis, lead)
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        tars["/" + source.tar_url(analysis, "")] = buffer.getvalue()
    tars["/" + source.LATEST] = tars["/" + source.tar_url(T0, "")]

    def answer(handler):
        data = tars[handler.path]
        if wanted := handler.headers.get("Range"):
            first, last = map(int, wanted.removeprefix("bytes=").split("-"))
            handler.reply(206, data[first : last + 1])
        else:
            handler.reply(200, data)

    with serving(answer) as server:
        store = frames.FrameStore(tmp_path)
        rs = radar_source.RadarSource(store, server.url, lambda: T0 + timedelta(minutes=4))
        rs.start()
        run_until(lambda: not rs.loading)
        rs.stop()
        assert not store.missing_past()
        assert len(server.requests) == 26
        assert server.opened == 1
        assert server.closed.acquire(timeout=5)  # with the worker thread


def test_stale_and_failure(fake_dwd, tmp_path, monkeypatch):
    rs = radar_source.RadarSource(
        frames.FrameStore(tmp_path), now=lambda: T0 + timedelta(minutes=45)
    )
    rs.start()
    run_until(lambda: not rs.loading)
    assert rs.stale

    def offline(*_, **__):
        raise urllib.error.URLError("no network")

    monkeypatch.setattr(source, "poll_latest", offline)
    failures = []
    rs.connect("failed", lambda _, message, show: failures.append(show))
    rs.refresh()
    run_until(lambda: not rs.loading)
    # A failed manual refresh is shown; the old frames stay.
    assert failures == [True] and len(rs.store.timeline()) == 36


def test_sleep_counts_towards_the_next_poll(tmp_path, monkeypatch):
    """The monotonic clock stands still while the phone sleeps: a poll
    that came due in the meantime runs at once on resume (issue #149)."""
    clock = [1000.0]
    delays = []
    monkeypatch.setattr(radar_source, "boot_seconds", lambda: clock[0])
    monkeypatch.setattr(
        radar_source.GLib, "timeout_add_seconds", lambda delay, callback: delays.append(delay) or 0
    )
    rs = radar_source.RadarSource(frames.FrameStore(tmp_path))
    rs.set_active(True)
    rs._schedule_at(clock[0] + 300)
    rs.set_active(False)
    clock[0] += 3600
    rs.set_active(True)
    assert delays == [300, 1]


def test_demo_data_is_a_complete_current_timeline():
    """tests/data/demo, the recorded data the screenshots show
    (CIRRO_DEMO_DATA), read through the real download code."""
    source = radar_source.demo(ROOT / "tests" / "data" / "demo")
    changed = []
    source.connect("changed", lambda *_: changed.append(True))
    source.set_active(True)
    source.start()
    run_until(lambda: not source.loading)
    run_pending()  # the idle callbacks the worker queued
    timeline = source.store.timeline()
    # 12 past analyses, the analysis and 24 forecasts.
    assert len(timeline) == 37
    assert not source.stale and changed


@pytest.mark.parametrize("during", ["tar 2115", "past 2045"])
def test_a_stopped_source_leaves_the_cache_to_the_next_window(
    fake_dwd, tmp_path, monkeypatch, during
):
    """The window is closed while a download runs; the next one has newer
    frames in the same directory by the time it ends (issue #191)."""
    calls, state = fake_dwd
    frames.FrameStore(tmp_path).add(*member(T0, 0))
    state["t0"] = T0 + STEP
    name, data = member(T0 + 2 * STEP, 0)
    rs = radar_source.RadarSource(frames.FrameStore(tmp_path), now=lambda: T0 + STEP)
    rs.set_active(True)

    def then_close(function):
        def download(*args):
            members = function(*args)
            if calls[-1] == during:
                rs.stop()
                (tmp_path / name).write_bytes(data)
            return members

        return download

    for function in ("fetch_tar", "fetch_analysis"):
        monkeypatch.setattr(source, function, then_close(getattr(source, function)))
    rs.start()
    run_until(lambda: not rs.loading)
    assert calls[-1] == during  # nothing more was downloaded
    assert (tmp_path / name).exists()
    assert not rs._timer
