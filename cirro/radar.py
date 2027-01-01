"""Decoder for one member of the DWD RV nowcast composite (ODIM HDF5).

Layout and units: docs/data-sources.md, section 1. Pure functions, no
GTK, so they are unit-tested with the recorded file in tests/data/.
"""

import atexit
import functools
import io
from datetime import UTC, datetime

import numpy as np

from cirro import dmi
from cirro.decoding import guarded, stop
from cirro.projection import parse_projdef, stereographic
from cirro.radar_frame import NODATA, RAW_MAX, Frame, Grid, cell, text


def _time(date, time):
    return datetime.strptime(text(date) + text(time), "%Y%m%d%H%M%S").replace(tzinfo=UTC)


@functools.cache
def _h5py():
    """h5py, imported when the first member is read. Exit handlers run
    last in, first out: registered after h5py's own, stop() runs before
    it, in every process that decodes (cirro/decoding.py)."""
    import h5py

    atexit.register(stop)
    return h5py


def _open(data):
    source = io.BytesIO(data) if isinstance(data, (bytes, bytearray)) else data
    return _h5py().File(source, "r")


def _times(f):
    """(analysis time, valid time, forecast flag) from the attributes."""
    dataset = f["dataset1/what"].attrs
    top = f["what"].attrs
    return (
        _time(top["date"], top["time"]),
        _time(dataset["enddate"], dataset["endtime"]),
        text(f["how"].attrs.get("simulated", b"False")) == "True",
    )


def _grid(f):
    where = f["where"].attrs
    projdef = text(where["projdef"])
    # The corner coordinates are the outer cell edges; the upper-left
    # one fixes the grid's position (docs/data-sources.md).
    x_min, y_max = stereographic(parse_projdef(projdef)).forward(
        float(where["UL_lon"]), float(where["UL_lat"])
    )
    return Grid(
        projdef,
        int(where["xsize"]),
        int(where["ysize"]),
        float(where["xscale"]),
        float(where["yscale"]),
        round(float(x_min), 1),
        round(float(y_max), 1),
    )


@guarded
def sample(data, latitude, longitude):
    """Rain rate in mm/h at one point of a member, NaN outside the
    coverage. Reads one cell instead of decoding the whole frame, though
    HDF5 still decompresses the member's single chunk."""
    with _open(data) as f:
        if dmi.is_dmi(f):
            return dmi.sample_points(f, [(latitude, longitude)])[0]
        what = f["dataset1/data1/what"].attrs
        if text(what["quantity"]) != "ACRR":
            raise ValueError(f"unexpected quantity {text(what['quantity'])!r}")
        where = cell(_grid(f), latitude, longitude)
        if where is None:
            return float("nan")
        value = int(f["dataset1/data1/data"][where])
        if value == int(what["nodata"]):
            return float("nan")
        if value == int(what["undetect"]):
            return 0.0
        return (value * float(what["gain"]) + float(what["offset"])) * 12


@guarded
def sample_points(data, points):
    """Rain rates in mm/h at several (latitude, longitude) points of one
    member (NaN outside the coverage). The member is opened and its
    chunk decompressed once for all points (the places list, #56)."""
    with _open(data) as f:
        if dmi.is_dmi(f):
            return dmi.sample_points(f, points)
        what = f["dataset1/data1/what"].attrs
        if text(what["quantity"]) != "ACRR":
            raise ValueError(f"unexpected quantity {text(what['quantity'])!r}")
        grid = _grid(f)
        dataset = f["dataset1/data1/data"]
        nodata, undetect = int(what["nodata"]), int(what["undetect"])
        gain, offset = float(what["gain"]), float(what["offset"])
        cells = [cell(grid, lat, lon) for lat, lon in points]
        inside = [c for c in cells if c is not None]
        values = {}
        if inside:
            rows = [r for r, _ in inside]
            cols = [c for _, c in inside]
            # One read of the bounding block: a single decompression.
            block = dataset[min(rows) : max(rows) + 1, min(cols) : max(cols) + 1]
            for r, c in inside:
                values[(r, c)] = int(block[r - min(rows), c - min(cols)])
        rates = []
        for where in cells:
            value = values.get(where) if where is not None else None
            if value is None or value == nodata:
                rates.append(float("nan"))
            elif value == undetect:
                rates.append(0.0)
            else:
                rates.append((value * gain + offset) * 12)
        return rates


@guarded
def peek(data):
    """(analysis time, valid time, forecast flag) of a member without
    decompressing its data, for the frame timeline."""
    with _open(data) as f:
        if dmi.is_dmi(f):
            return dmi.peek(f)
        return _times(f)


@guarded
def decode(data):
    """Decode one `composite_rv_<time>_<lead>-hd5` member (bytes or path)."""
    with _open(data) as f:
        if dmi.is_dmi(f):
            return dmi.decode(f)
        what = f["dataset1/data1/what"].attrs
        quantity = text(what["quantity"])
        if quantity != "ACRR":
            raise ValueError(f"unexpected quantity {quantity!r}")
        values = f["dataset1/data1/data"][()]
        nodata = int(what["nodata"])
        undetect = int(what["undetect"])

        raw = np.minimum(values, RAW_MAX).astype(np.uint16)
        raw[values == nodata] = NODATA

        grid = _grid(f)
        if values.shape != (grid.ysize, grid.xsize):
            raise ValueError(
                f"data shape {values.shape} does not match grid {grid.ysize}×{grid.xsize}"
            )

        analysis_time, valid_time, forecast = _times(f)
        return Frame(
            raw=raw,
            gain=float(what["gain"]),
            offset=float(what["offset"]),
            undetect=undetect,
            analysis_time=analysis_time,
            valid_time=valid_time,
            forecast=forecast,
            grid=grid,
        )
