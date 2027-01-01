"""The chosen map layers, kept in settings.ini next to the playback
speed: the base layer with its variant and the overlays with theirs."""

from gi.repository import GLib

from cirro import settings_file
from cirro.layers import catalogue
from cirro.settings_file import SETTINGS


def load(path=SETTINGS):
    """(base id, base variant, {overlay id: variant})."""
    keyfile = settings_file.read(path)
    if keyfile is None:
        return catalogue.RADAR, 0, {}

    def read(name, default):
        try:
            return keyfile.get_string("layers", name)
        except GLib.Error:
            return default

    base = read("base", catalogue.RADAR)
    layer = catalogue.get(base)
    if base != catalogue.RADAR and (layer is None or layer.role != catalogue.BASE):
        base = catalogue.RADAR
    try:
        variant = int(read("base-variant", "0"))
    except ValueError:
        variant = 0
    overlays = {}
    for item in read("overlays", "").split(";"):
        name, _, number = item.partition(":")
        layer = catalogue.get(name)
        if layer is None or layer.role != catalogue.OVERLAY:
            continue
        try:
            overlays[name] = int(number or 0)
        except ValueError:
            overlays[name] = 0
    return base, variant, overlays


def save(base, variant, overlays, path=SETTINGS):
    def change(keyfile):
        keyfile.set_string("layers", "base", base)
        keyfile.set_string("layers", "base-variant", str(variant))
        keyfile.set_string("layers", "overlays", ";".join(f"{k}:{v}" for k, v in overlays.items()))

    settings_file.edit(change, path)
