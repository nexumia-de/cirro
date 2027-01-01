"""Radar files that cannot be used (issue #192): each is refused with an
error, which the sources turn into "failed", and never drawn wrongly. Made
from DWD's recorded member by changing what the test names."""

import io
import math
from pathlib import Path

import pytest

h5py = pytest.importorskip("h5py")

from cirro import frames, radar  # noqa: E402

SAMPLE = Path(__file__).parent / "data" / "composite_rv_20261024_2110_000-hd5"
NAME = SAMPLE.name
BERLIN, NEW_YORK = (52.52, 13.4), (40.7, -74.0)
READERS = {
    "decode": radar.decode,
    "sample": lambda data: radar.sample(data, *BERLIN),
    "sample_points": lambda data: radar.sample_points(data, [BERLIN]),
}
each_reader = pytest.mark.parametrize("read", READERS.values(), ids=READERS)


def changed(change):
    """The recorded member after `change(open file)`."""
    buffer = io.BytesIO(SAMPLE.read_bytes())
    with h5py.File(buffer, "r+") as f:
        change(f)
    return buffer.getvalue()


@each_reader
def test_another_quantity_is_refused(read):
    """Rain in other units would show as a wrong rate."""

    def rate(f):
        f["dataset1/data1/what"].attrs["quantity"] = b"RATE"

    with pytest.raises(ValueError, match="unexpected quantity 'RATE'"):
        read(changed(rate))


def test_data_that_does_not_match_its_grid_is_refused():
    def one_row_less(f):
        f["where"].attrs["ysize"] = f["where"].attrs["ysize"] - 1

    with pytest.raises(ValueError, match="does not match grid 1199×1100"):
        radar.decode(changed(one_row_less))


@each_reader
@pytest.mark.parametrize("group", ["where", "dataset1/data1/what"])
def test_a_missing_group_is_an_error(read, group):
    def remove(f):
        del f[group]

    with pytest.raises(KeyError):
        read(changed(remove))


BROKEN = {
    "empty": b"",
    "a web page": b"<html>Service unavailable</html>",
    "cut short": SAMPLE.read_bytes()[:200_000],
}


@each_reader
@pytest.mark.parametrize("data", BROKEN.values(), ids=BROKEN)
def test_what_is_no_hdf5_file_is_an_error(read, data):
    with pytest.raises(OSError):
        read(data)


@pytest.mark.parametrize("data", BROKEN.values(), ids=BROKEN)
def test_a_broken_download_changes_neither_the_timeline_nor_the_cache(tmp_path, data):
    store = frames.FrameStore(tmp_path)
    store.add(NAME, SAMPLE.read_bytes())
    with pytest.raises(OSError):
        store.add(NAME.replace("_000-", "_005-"), data)
    assert [entry.name for entry in store.timeline()] == [NAME]
    assert [path.name for path in tmp_path.iterdir()] == [NAME]


def test_points_outside_the_grid_have_no_rate():
    data = SAMPLE.read_bytes()
    assert math.isnan(radar.sample(data, *NEW_YORK))
    inside, outside = radar.sample_points(data, [BERLIN, NEW_YORK])
    assert inside == radar.sample(data, *BERLIN) and math.isnan(outside)
    assert all(map(math.isnan, radar.sample_points(data, [NEW_YORK])))
