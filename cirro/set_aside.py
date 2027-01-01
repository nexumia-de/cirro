"""Keeps a broken file of the app next to the one it starts over with, as
`<name>.bad`, so that nothing the user entered is lost (docs/places.md)."""

import logging
import os
import shutil

log = logging.getLogger(__name__)


def set_aside(path, copy=False):
    """Rename `path` to `<name>.bad`. With `copy` the file also stays where
    it is, for one that is only partly wrong and still read from there.
    Returns whether `<name>.bad` now holds the file."""
    bad = path.with_name(f"{path.name}.bad")
    try:
        if copy:
            # Not straight to `bad`: a full disk must not cut an older one short.
            temporary = path.with_name(f"{path.name}.bad.tmp")
            shutil.copyfile(path, temporary)
            os.replace(temporary, bad)
        else:
            os.replace(path, bad)
    except OSError as error:
        log.warning("cannot keep %s as %s: %s", path, bad.name, error)
        return False
    return True
