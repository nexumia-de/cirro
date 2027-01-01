"""Decoded layer images in memory, bounded by their size: an image of
the map area takes up to 6.6 MB (issue #187). Least recently used out
first, but never one that is shown or that playback waits for."""

from collections import OrderedDict

MIB = 1024 * 1024
# A base layer: the step shown and the four playback needs next take at
# most 33 MB, the rest is for scrubbing back.
BASE_LIMIT = 48 * MIB
# An overlay shows one step and fetches none ahead.
OVERLAY_LIMIT = 16 * MIB


class ImageMemory:
    def __init__(self, limit):
        self._limit = limit
        self._entries = OrderedDict()  # key → (value, bytes)
        self._size = 0

    def __contains__(self, key):
        return key in self._entries

    @property
    def size(self):
        return self._size

    def get(self, key):
        entry = self._entries.get(key)
        if entry is None:
            return None
        self._entries.move_to_end(key)
        return entry[0]

    def put(self, key, value, size, needed=()):
        """Stores `value` of `size` bytes; the keys in `needed` stay even
        when they alone are over the limit."""
        self._remove(key)
        self._entries[key] = (value, size)
        self._size += size
        for old in list(self._entries):
            if self._size <= self._limit:
                break
            if old not in needed:
                self._remove(old)

    def keep(self, keys):
        """Drops everything but `keys`."""
        for key in [key for key in self._entries if key not in keys]:
            self._remove(key)

    def _remove(self, key):
        entry = self._entries.pop(key, None)
        if entry is not None:
            self._size -= entry[1]
