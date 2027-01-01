"""Decoder for one member of the DWD RV nowcast composite (ODIM HDF5).

Rain sums (ACRR, mm per 5 min) on a polar stereographic grid. Layout and
units: docs/data-sources.md, section 1. The functions take an open file
and are the same as in cirro/dmi.py; cirro/radar.py picks the module. No
GTK, so they are unit-tested with the recorded file in tests/data/."""

from datetime import UTC, datetime

import numpy as np

from cirro.projection import parse_projdef, stereographic
from cirro.radar_frame import NODATA, RAW_MAX, Frame, Grid, cell, text


def _time(date, time):
    return datetime.strptime(text(date) + text(time), "%Y%m%d%H%M%S").replace(tzinfo=UTC)


def _what(f):
    """The attributes that scale the data; refuses any other quantity,
    which would show as a wrong rate."""
    what = f["dataset1/data1/what"].attrs
    quantity = text(what["quantity"])
    if quantity != "ACRR":
        raise ValueError(f"unexpected quantity {quantity!r}")
    return what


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


def peek(f):
    """(analysis time, valid time, forecast flag) from the attributes."""
    dataset = f["dataset1/what"].attrs
    top = f["what"].attrs
    return (
        _time(top["date"], top["time"]),
        _time(dataset["enddate"], dataset["endtime"]),
        text(f["how"].attrs.get("simulated", b"False")) == "True",
    )


def decode(f):
    """The `Frame` of a `composite_rv_<time>_<lead>-hd5` member."""
    what = _what(f)
    values = f["dataset1/data1/data"][()]
    raw = np.minimum(values, RAW_MAX).astype(np.uint16)
    raw[values == int(what["nodata"])] = NODATA

    grid = _grid(f)
    if values.shape != (grid.ysize, grid.xsize):
        raise ValueError(f"data shape {values.shape} does not match grid {grid.ysize}×{grid.xsize}")

    analysis_time, valid_time, forecast = peek(f)
    return Frame(
        raw=raw,
        gain=float(what["gain"]),
        offset=float(what["offset"]),
        undetect=int(what["undetect"]),
        analysis_time=analysis_time,
        valid_time=valid_time,
        forecast=forecast,
        grid=grid,
    )


def sample_points(f, points):
    """Rain rates in mm/h at (latitude, longitude) points, NaN outside.
    Reads the block around the points instead of decoding the frame,
    though HDF5 still decompresses the member's single chunk."""
    what = _what(f)
    grid = _grid(f)
    nodata, undetect = int(what["nodata"]), int(what["undetect"])
    gain, offset = float(what["gain"]), float(what["offset"])
    cells = [cell(grid, lat, lon) for lat, lon in points]
    inside = [c for c in cells if c is not None]
    values = {}
    if inside:
        rows = [r for r, _ in inside]
        cols = [c for _, c in inside]
        # One read of the bounding block: a single decompression.
        block = f["dataset1/data1/data"][min(rows) : max(rows) + 1, min(cols) : max(cols) + 1]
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
