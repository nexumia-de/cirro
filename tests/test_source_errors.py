"""Answers of DWD's server that are no usable tar (issue #192), read from
files through the real download code, and what RadarSource does then."""

import io
import tarfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

pytest.importorskip("h5py")
pytest.importorskip("gi")

from cirro import source  # noqa: E402
from cirro.frames import FrameStore  # noqa: E402
from cirro.radar_source import RadarSource  # noqa: E402
from tests.main_loop import run_pending, run_until  # noqa: E402

SAMPLE = Path(__file__).parent / "data" / "composite_rv_20261024_2110_000-hd5"
T0 = datetime(2026, 10, 24, 21, 10, tzinfo=UTC)
TAR = "composite_rv_20261024_2110.tar"
PAGE = b"<html>" + b"Service unavailable. " * 50 + b"</html>"


def tar(*names, data=None):
    data = SAMPLE.read_bytes() if data is None else data
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w", format=tarfile.USTAR_FORMAT) as archive:
        for name in names:
            info = tarfile.TarInfo(name)
            info.size = len(data)
            archive.addfile(info, io.BytesIO(data))
    return buffer.getvalue()


@pytest.fixture
def serve(tmp_path):
    """serve(answer) → base URL; the answer to every request the tests
    make."""

    def build(answer):
        for name in (source.LATEST, TAR):
            (tmp_path / name).write_bytes(answer)
        return tmp_path.as_uri() + "/"

    return build


@pytest.mark.parametrize("name", ["README", "composite_rv_20261024_2110_005-hd5"])
def test_an_unexpected_first_member_is_refused(serve, name):
    base = serve(tar(name))
    with pytest.raises(ValueError, match="unexpected first tar member"):
        source.poll_latest(base_url=base)
    with pytest.raises(ValueError, match="unexpected first tar member"):
        source.fetch_analysis(T0, base)


@pytest.mark.parametrize("answer", [PAGE, b"", bytes(1024)], ids=["page", "empty", "zeros"])
def test_what_is_no_tar_is_an_error(serve, answer):
    base = serve(answer)
    with pytest.raises(tarfile.TarError):
        source.poll_latest(base_url=base)
    with pytest.raises(tarfile.TarError):
        source.fetch_analysis(T0, base)


def test_an_analysis_cut_short_is_refused(serve):
    base = serve(tar(SAMPLE.name)[:10_000])
    with pytest.raises(ValueError, match=f"short read: 9488 of {SAMPLE.stat().st_size} bytes"):
        source.fetch_analysis(T0, base)


@pytest.mark.parametrize("answer", [PAGE, tar(SAMPLE.name)[:10_000]], ids=["page", "cut short"])
def test_a_broken_tar_is_an_error(serve, answer):
    with pytest.raises(tarfile.TarError):
        source.fetch_tar(T0, serve(answer))


def test_a_broken_answer_is_a_failure_and_the_next_poll_recovers(serve, tmp_path):
    radar = RadarSource(FrameStore(), serve(PAGE), now=lambda: T0 + timedelta(minutes=5))
    failures, changes = [], []
    radar.connect("failed", lambda _source, _error, show: failures.append(show))
    radar.connect("changed", lambda *_: changes.append(len(radar.store.timeline())))

    def poll(answer):
        serve(answer)
        radar.refresh()
        run_until(lambda: not radar.loading)
        run_pending()

    poll(PAGE)
    assert failures == [True] and radar.stale and not changes
    # The tar is fine, the radar file in it is not.
    poll(tar(SAMPLE.name, data=b"no radar"))
    assert failures == [True, True] and not changes
    poll(tar(SAMPLE.name))
    assert changes and changes[0] == 1 and not radar.stale
    assert radar.store.analysis_time == T0
