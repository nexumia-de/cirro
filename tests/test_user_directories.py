"""Tests never read or write the places, settings and caches of the user
who runs them (issue #192)."""

import os
from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
pytest.importorskip("h5py")

from gi.repository import GLib  # noqa: E402

from cirro import dmi_source, places  # noqa: E402
from cirro.layers import cache  # noqa: E402
from cirro.notify import watcher  # noqa: E402
from cirro.settings_file import SETTINGS  # noqa: E402
from cirro.warnings import source  # noqa: E402

PATHS = {
    "places": places.PATH,
    "settings": SETTINGS,
    "notified warnings": watcher.STATE,
    "layer images": cache.DIRECTORY,
    "Danish radar": dmi_source.CACHE,
    "warnings": source.DIRECTORY,
    "radar frames": Path(GLib.get_user_cache_dir()),  # the window's, built on use
}


@pytest.mark.parametrize("path", PATHS.values(), ids=PATHS)
def test_the_app_keeps_its_files_in_the_tests_own_directories(path):
    own = Path(os.environ["XDG_CACHE_HOME"]).parent
    assert own.name.startswith("cirro-tests-")
    assert path.is_relative_to(own)
