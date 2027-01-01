"""Disk cache of layer images (PNG), keyed by the request.

The GeoServer sends no `ETag` or `Cache-Control`, so Cirro decides:
images of a time step and model run don't change and are kept on disk
up to a size limit, least recently used first out. Timeless layers
(warnings) are not cached here, they change at any moment. Thread safe."""

import contextlib
import hashlib
import itertools
import logging
import os
import threading
from pathlib import Path

from gi.repository import GLib

log = logging.getLogger(__name__)

LIMIT = 80 * 1024 * 1024
DIRECTORY = Path(GLib.get_user_cache_dir()) / "cirro" / "layers"


def key(url):
    return hashlib.sha1(url.encode()).hexdigest()


class ImageCache:
    def __init__(self, directory=DIRECTORY, limit=LIMIT):
        self._dir = Path(directory)
        self._limit = limit
        self._lock = threading.Lock()
        self._size = None
        # File times are too coarse to order images stored in quick
        # succession, so the uses of this session are counted.
        self._clock = itertools.count(1)
        self._used = {}  # path -> count at its last use

    def _path(self, url):
        name = key(url)
        return self._dir / name[:2] / f"{name}.png"

    def _touch(self, path):
        with self._lock:
            self._used[path] = next(self._clock)

    def get(self, url):
        path = self._path(url)
        try:
            data = path.read_bytes()
        except OSError:
            return None
        self._touch(path)
        with contextlib.suppress(OSError):
            os.utime(path)  # the order for the next session
        return data

    def put(self, url, data):
        path = self._path(url)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".tmp")
            tmp.write_bytes(data)
            self._touch(path)  # before another thread can prune it
            os.replace(tmp, path)
        except OSError as error:
            log.warning("cannot cache %s: %s", path, error)
            return
        with self._lock:
            if self._size is None:
                self._size = self._measure()
            else:
                self._size += len(data)
            if self._size > self._limit:
                self._prune()

    def _files(self):
        return list(self._dir.glob("*/*.png"))

    def _stats(self):
        """[(path, its stat)]. A file that is gone by now is left out:
        another window's cache may prune the same directory."""
        found = []
        for path in self._files():
            with contextlib.suppress(OSError):
                found.append((path, path.stat()))
        return found

    def _measure(self):
        return sum(stat.st_size for _, stat in self._stats())

    def _prune(self):
        # Images not used in this session first, by file time.
        files = sorted(
            self._stats(),
            key=lambda file: (self._used.get(file[0], 0), file[1].st_mtime_ns),
        )
        size = sum(stat.st_size for _, stat in files)
        # Down to 80 % so that pruning does not run on every write.
        while files and size > self._limit * 0.8:
            path, stat = files.pop(0)
            try:
                path.unlink(missing_ok=True)
            except OSError:
                continue
            size -= stat.st_size
            self._used.pop(path, None)
        self._size = size
