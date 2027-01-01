"""A full disk or a directory that cannot be made (issue #192): the stores
say so in the log, the app goes on, and what was saved before is intact."""

import errno
import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
pytest.importorskip("h5py")

from cirro.frames import FrameStore  # noqa: E402
from cirro.layers.cache import ImageCache  # noqa: E402
from cirro.notify.alerts import State  # noqa: E402
from cirro.notify.watcher import load_state, save_state  # noqa: E402
from cirro.places import PlaceStore  # noqa: E402
from cirro.settings_file import save_bool  # noqa: E402
from cirro.warnings.source import DiskCache  # noqa: E402

MEMBER = Path(__file__).parent / "data" / "composite_rv_20261024_2110_000-hd5"
NOW = datetime(2026, 11, 22, 4, 45, tzinfo=UTC)
URL = "https://example.org/map.png"


def save_place(directory):
    PlaceStore(directory / "places.json").add(52.52, 13.4, custom_name="Berlin")


def save_warnings(directory):
    DiskCache(directory).save(b"zip", '"1"', NOW)


def save_frame(directory):
    store = FrameStore(directory)
    store.add(MEMBER.name, MEMBER.read_bytes())
    assert len(store.timeline()) == 1  # shown all the same


SAVES = {
    "places": save_place,
    "settings": lambda directory: save_bool("network", "x", True, directory / "settings.ini"),
    "notified warnings": lambda directory: save_state(State({"a": None}), directory / "n.json"),
    "layer images": lambda directory: ImageCache(directory).put(URL, b"png"),
    "warnings": save_warnings,
    "radar frames": save_frame,
}


@pytest.mark.parametrize("save", SAVES.values(), ids=SAVES)
def test_a_directory_that_cannot_be_made_is_logged(tmp_path, caplog, save):
    # A file in its place: permissions do not stop the root of a container.
    (tmp_path / "file").write_text("in the way")
    save(tmp_path / "file" / "cirro")
    assert [record.levelname for record in caplog.records].count("WARNING") >= 1
    assert (tmp_path / "file").read_text() == "in the way"


@pytest.fixture
def full_disk(monkeypatch):
    """full_disk(): from now on files are created, but nothing fits."""

    def write(path, *_args, **_kwargs):
        path.touch()
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))

    def fill():
        monkeypatch.setattr(Path, "write_text", write)
        monkeypatch.setattr(Path, "write_bytes", write)

    return fill


def test_a_full_disk_keeps_the_saved_places(tmp_path, full_disk, caplog):
    path = tmp_path / "places.json"
    store = PlaceStore(path)
    store.add(52.52, 13.4, custom_name="Berlin")
    saved = path.read_text()
    changed = []
    store.connect("changed", lambda *_: changed.append(True))
    full_disk()
    store.add(48.14, 11.58, custom_name="Munich")
    assert [place.title for place in store.places()] == ["Berlin", "Munich"] and changed
    assert "could not save places" in caplog.text
    assert path.read_text() == saved
    assert [place["name"] for place in json.loads(saved)["places"]] == ["Berlin"]


def test_a_full_disk_keeps_the_saved_warnings(tmp_path, full_disk, caplog):
    cache = DiskCache(tmp_path)
    cache.save(b"old", '"1"', NOW)
    full_disk()
    cache.save(b"new", '"2"', NOW)
    assert cache.load() == (b"old", '"1"', NOW)
    assert "warnings cache" in caplog.text


def test_a_full_disk_caches_no_half_image(tmp_path, full_disk, caplog):
    cache = ImageCache(tmp_path)
    full_disk()
    cache.put(URL, b"png")
    assert cache.get(URL) is None and "cannot cache" in caplog.text


def test_a_full_disk_caches_no_half_frame(tmp_path, full_disk, caplog):
    store = FrameStore(tmp_path)
    full_disk()
    store.add(MEMBER.name, MEMBER.read_bytes())
    assert len(store.timeline()) == 1 and "cannot write the frame cache" in caplog.text
    restored = FrameStore(tmp_path)
    restored.load_cache(NOW)
    assert restored.timeline() == []


def test_notified_warnings_that_cannot_be_saved_are_not_a_state(tmp_path, full_disk, caplog):
    path = tmp_path / "notified.json"
    full_disk()
    save_state(State({"a": None}), path)
    assert "cannot save" in caplog.text
    assert load_state(path) == State()
