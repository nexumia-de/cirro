"""The user's settings in the key file `settings.ini` of the config
directory (in the Flatpak: ~/.var/app/<app id>/config/cirro/): the one
place that reads and writes it. Each setting's own module names its
group and key. No GTK."""

import contextlib
import logging
from pathlib import Path

from gi.repository import GLib

log = logging.getLogger(__name__)

SETTINGS = Path(GLib.get_user_config_dir()) / "cirro" / "settings.ini"


def read(path=SETTINGS):
    """The key file, or None when there is none or it cannot be read."""
    keyfile = GLib.KeyFile()
    try:
        keyfile.load_from_file(str(path), GLib.KeyFileFlags.NONE)
    except GLib.Error:
        return None
    return keyfile


def edit(change, path=SETTINGS):
    """Call `change(keyfile)` on the file's content and save it; the
    other settings and the comments stay."""
    keyfile = GLib.KeyFile()
    with contextlib.suppress(GLib.Error):
        keyfile.load_from_file(str(path), GLib.KeyFileFlags.KEEP_COMMENTS)
    change(keyfile)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        keyfile.save_to_file(str(path))
    except (OSError, GLib.Error) as error:
        log.warning("cannot save %s: %s", path, error)


def _load(get, group, key, default, path):
    keyfile = read(path)
    if keyfile is None:
        return default
    try:
        return get(keyfile, group, key)
    except GLib.Error:
        return default


def load_bool(group, key, default, path=SETTINGS):
    return _load(GLib.KeyFile.get_boolean, group, key, default, path)


def save_bool(group, key, value, path=SETTINGS):
    edit(lambda keyfile: keyfile.set_boolean(group, key, value), path)


def load_string(group, key, default, path=SETTINGS):
    return _load(GLib.KeyFile.get_string, group, key, default, path)


def save_string(group, key, value, path=SETTINGS):
    edit(lambda keyfile: keyfile.set_string(group, key, value), path)


def load_double(group, key, default, path=SETTINGS):
    return _load(GLib.KeyFile.get_double, group, key, default, path)


def save_double(group, key, value, path=SETTINGS):
    edit(lambda keyfile: keyfile.set_double(group, key, value), path)
