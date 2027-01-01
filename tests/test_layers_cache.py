"""Disk cache of layer images."""

import os
import time

from cirro.layers.cache import ImageCache


def test_put_get(tmp_path):
    cache = ImageCache(tmp_path)
    assert cache.get("https://x/a") is None
    cache.put("https://x/a", b"png")
    assert cache.get("https://x/a") == b"png"


def _kept(cache, count):
    return [i for i in range(count) if cache.get(f"https://x/{i}") is not None]


def _set_mtimes(directory, seconds):
    for path in directory.glob("*/*.png"):
        os.utime(path, (seconds, seconds))


def test_prune_keeps_the_newest(tmp_path):
    cache = ImageCache(tmp_path, limit=1000)
    for i in range(10):
        cache.put(f"https://x/{i}", bytes(300))
    assert _kept(cache, 10) == [8, 9]


def test_prune_ignores_the_file_times_of_this_session(tmp_path):
    """Equal file times, or a clock set back, must not push out the
    image that was just stored."""
    cache = ImageCache(tmp_path, limit=1000)
    for i in range(3):
        cache.put(f"https://x/{i}", bytes(300))
    _set_mtimes(tmp_path, time.time() + 3600)
    cache.put("https://x/3", bytes(300))
    assert _kept(cache, 4) == [2, 3]


def test_prune_keeps_an_image_read_again(tmp_path):
    cache = ImageCache(tmp_path, limit=1000)
    for i in range(3):
        cache.put(f"https://x/{i}", bytes(300))
    _set_mtimes(tmp_path, 1000)
    cache.get("https://x/0")
    cache.put("https://x/3", bytes(300))
    assert _kept(cache, 4) == [0, 3]


def test_prune_drops_images_of_earlier_sessions_first(tmp_path):
    earlier = ImageCache(tmp_path, limit=1000)
    for i in range(3):
        earlier.put(f"https://x/{i}", bytes(300))
        path = earlier._path(f"https://x/{i}")
        os.utime(path, (1000 - i, 1000 - i))  # 0 is the newest
    cache = ImageCache(tmp_path, limit=1000)
    cache.put("https://x/3", bytes(300))
    assert _kept(cache, 4) == [0, 3]


def test_an_image_that_vanishes_while_measuring_costs_nothing(tmp_path, monkeypatch):
    """Another window's cache may prune the same directory."""
    earlier = ImageCache(tmp_path)
    for i in range(3):
        earlier.put(f"https://x/{i}", bytes(300))
    gone = earlier._path("https://x/1")
    listed = ImageCache._files

    def files(self):
        found = listed(self)
        gone.unlink(missing_ok=True)
        return found

    monkeypatch.setattr(ImageCache, "_files", files)
    cache = ImageCache(tmp_path, limit=1000)
    cache.put("https://x/3", bytes(300))  # measures
    assert cache._size == 900
    gone = cache._path("https://x/0")
    cache.put("https://x/4", bytes(300))  # prunes
    assert _kept(cache, 5) == [3, 4]
