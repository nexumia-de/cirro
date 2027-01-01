"""The frame renderer's index tables and colours: what is kept between
frames, and that the pictures are the ones of the plain arithmetic."""

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

pytest.importorskip("h5py")

from cirro import colors, projection, radar, renderer  # noqa: E402
from cirro.radar_frame import NODATA  # noqa: E402

DATA = Path(__file__).parent / "data"
DWD = DATA / "composite_rv_20261024_2110_000-hd5"
DMI = DATA / "dmi" / "dk.com.202611220530.500_max.h5"


@pytest.fixture(scope="module")
def frames():
    return [radar.decode(path.read_bytes()) for path in (DWD, DMI)]


@pytest.fixture
def frame_renderer():
    made = renderer.FrameRenderer(lambda name: None)
    yield made
    made.stop()


@pytest.fixture
def built(monkeypatch):
    """The grids a table was built for, in order; the tables are stand-ins."""
    grids = []

    def reproject_grid(grid):
        grids.append(grid)
        return SimpleNamespace(grid=grid)

    monkeypatch.setattr(projection, "reproject_grid", reproject_grid)
    return grids


def test_switching_the_provider_back_builds_no_table_again(frames, frame_renderer, built):
    dwd, dmi = (frame.grid for frame in frames)
    for grid in (dwd, dmi, dwd, dmi):
        assert frame_renderer._reprojection(grid).grid == grid
    assert built == [dwd, dmi]


def test_only_the_last_used_tables_are_kept(frame_renderer, built):
    for grid in ("a", "b", "a", "c", "a", "b"):
        frame_renderer._reprojection(grid)
    # "c" drops "b", which was used longer ago than "a"; then "b" drops "c".
    assert built == ["a", "b", "c", "b"]
    assert list(frame_renderer._reprojections) == ["a", "b"]


@pytest.mark.parametrize("provider", [0, 1], ids=["dwd", "dmi"])
def test_picture_is_the_plain_lookup(frames, provider):
    """Every pixel against the colour of its cell, looked up byte by byte."""
    frame = frames[provider]
    table = projection.reproject_grid(frame.grid, width=700)
    raw = np.append(frame.raw.ravel(), np.uint16(NODATA))[table.index]
    rate = (raw.astype(np.float64) * frame.gain + frame.offset) * 12
    expected = np.zeros((raw.size, 4), dtype=np.uint8)
    for bound, rgb in colors.SCALE:
        expected[rate >= bound] = (*rgb, colors.ALPHA)
    expected[(raw == frame.undetect) | (raw == NODATA)] = 0
    image = colors.colorize(frame, table)
    assert expected.any()
    np.testing.assert_array_equal(image, expected.reshape(table.height, table.width, 4))


def test_colour_table_is_shared_and_follows_the_scaling(frames):
    dwd, dmi = frames
    lut = colors.rgba_lut(dwd.gain, dwd.offset, dwd.undetect)
    assert colors.rgba_lut(dwd.gain, dwd.offset, dwd.undetect) is lut
    with pytest.raises(ValueError):
        lut[0] = 1
    other = colors.rgba_lut(dmi.gain, dmi.offset, dmi.undetect)
    doubled = colors.rgba_lut(dwd.gain * 2, dwd.offset, dwd.undetect)
    assert not np.array_equal(other, lut) and not np.array_equal(doubled, lut)
