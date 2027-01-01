"""A decoded radar frame and its grid, shared by the decoders of DWD's RV
(cirro/radar.py) and DMI's composite (cirro/dmi.py). No GTK."""

from dataclasses import dataclass
from datetime import datetime

import numpy as np

from cirro.projection import parse_projdef, stereographic

# Raw values are narrowed to uint16 (largest value seen: 2333); this
# marks cells outside the radar coverage.
NODATA = 0xFFFF
# Values at or above this are clipped so they never collide with NODATA.
RAW_MAX = NODATA - 1


@dataclass(frozen=True)
class Grid:
    """Polar stereographic grid of the composite (row 0 is the north edge)."""

    projdef: str
    xsize: int
    ysize: int
    xscale: float
    yscale: float
    # Outer edges of the grid in projected metres.
    x_min: float
    y_max: float


@dataclass(frozen=True)
class Frame:
    raw: np.ndarray  # uint16, shape (ysize, xsize), NODATA outside
    gain: float
    offset: float  # mm per 5 min = raw * gain + offset
    undetect: int  # raw value meaning "no precipitation"
    analysis_time: datetime  # UTC
    valid_time: datetime  # UTC, end of the 5-min interval
    forecast: bool
    grid: Grid

    def mm_per_hour(self):
        """Rain rate in mm/h as float32, NaN outside the coverage."""
        rate = (self.raw.astype(np.float32) * self.gain + self.offset) * 12
        rate[self.raw == self.undetect] = 0
        rate[self.raw == NODATA] = np.nan
        return rate


def text(value):
    """An HDF5 attribute as str (h5py gives bytes or str)."""
    return value.decode() if isinstance(value, bytes) else str(value)


def cell(grid, latitude, longitude):
    """(row, column) of the grid cell containing the point, None outside."""
    x, y = stereographic(parse_projdef(grid.projdef)).forward(longitude, latitude)
    col = int((float(x) - grid.x_min) // grid.xscale)
    row = int((grid.y_max - float(y)) // grid.yscale)
    if 0 <= row < grid.ysize and 0 <= col < grid.xsize:
        return row, col
    return None
