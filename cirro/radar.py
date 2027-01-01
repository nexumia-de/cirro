"""Reads a radar file of any provider: opens it, picks the module for its
format once and lets that do the rest. No GTK.

A format is a module with `peek(f)`, `decode(f)` and `sample_points(f,
points)` on an open HDF5 file: cirro/dwd.py and cirro/dmi.py. A new one
is such a module and a line in `_format()`."""

import atexit
import functools
import io

from cirro import dmi, dwd
from cirro.decoding import guarded, stop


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


def _format(f):
    """The module that reads the open file `f`. What no other module
    knows goes to DWD's, which refuses a quantity that is not its own."""
    return dmi if dmi.is_dmi(f) else dwd


@guarded
def peek(data):
    """(analysis time, valid time, forecast flag) of a member without
    decompressing its data, for the frame timeline."""
    with _open(data) as f:
        return _format(f).peek(f)


@guarded
def decode(data):
    """The `Frame` of one radar file (bytes or path)."""
    with _open(data) as f:
        return _format(f).decode(f)


@guarded
def sample_points(data, points):
    """Rain rates in mm/h at several (latitude, longitude) points of one
    member (NaN outside the coverage). The member is opened and its
    chunk decompressed once for all points (the places list, #56)."""
    with _open(data) as f:
        return _format(f).sample_points(f, points)


def sample(data, latitude, longitude):
    """Rain rate in mm/h at one point of a member, NaN outside the
    coverage."""
    return sample_points(data, [(latitude, longitude)])[0]
