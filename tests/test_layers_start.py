"""A new start opens with the rain radar and brings the overlays back
(issue #150); one tap leads back to it from another layer."""

from functools import partial
from types import SimpleNamespace

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Shumate", "1.0")
from gi.repository import GObject, Gtk, Shumate  # noqa: E402
from widgets import descendants  # noqa: E402

from cirro.layers import catalogue, control, manager, settings  # noqa: E402
from cirro.radar_layer import RadarLayer  # noqa: E402
from cirro.timebar import TimeBar  # noqa: E402

pytestmark = pytest.mark.skipif(not Gtk.init_check(), reason="no display")


class View(GObject.Object):
    """A layer on the map that asks no server."""

    __gsignals__ = {
        name: (GObject.SignalFlags.RUN_FIRST, None, args)
        for name, args in (("steps-changed", ()), ("failed", (str,)), ("image", ()))
    }
    caps, steps, failed, timeless = None, (), False, False

    def __init__(self, layer, variant, viewport, _cache, _executor):
        super().__init__()
        self.layer, self.variant_index = layer, variant
        self.variant = layer.variant(variant)
        self.drawing = RadarLayer(viewport)

    def set_view(self, view):
        pass

    def close(self):
        pass


@pytest.fixture
def start(tmp_path, monkeypatch):
    """start() → a LayerControl as after an app start, with the stored
    choice; its settings file is `start.path`."""
    path = tmp_path / "settings.ini"
    stored = SimpleNamespace(
        load=partial(settings.load, path), save=partial(settings.save, path=path)
    )
    monkeypatch.setattr(manager, "settings", stored)
    monkeypatch.setattr(manager, "LayerView", View)
    monkeypatch.setattr(manager, "StationView", View)
    monkeypatch.setattr(
        manager.LayerManager, "_load_legend", lambda self: self.emit("legend", None)
    )

    def build():
        simple_map = Shumate.SimpleMap()
        viewport = simple_map.get_viewport()
        radar, pins = RadarLayer(viewport), Shumate.MarkerLayer(viewport=viewport)
        simple_map.add_overlay_layer(radar)
        simple_map.add_overlay_layer(pins)
        build.map = simple_map
        return control.LayerControl(
            Gtk.Window(),
            simple_map,
            radar,
            pins,
            TimeBar(),
            Gtk.Box(),
            Gtk.Box(),
            None,
            lambda: ([], None),
        )

    build.path = path
    return build


def test_a_stored_base_layer_starts_as_the_radar_with_the_overlays(start):
    settings.save("pollen", 3, {"warnings": 1, "lightning": 0}, start.path)
    layers = start().manager
    assert layers.radar and layers.base is None
    assert {k: v.variant_index for k, v in layers.overlays.items()} == {
        "warnings": 1,
        "lightning": 0,
    }
    # The setting stays as it was until something is chosen.
    assert settings.load(start.path)[:2] == ("pollen", 3)


def test_one_tap_leads_back_to_the_radar(start):
    layers = start()
    assert not descendants(layers.legend, Gtk.Button)
    layers.show_layer("pollen:3")
    (button,) = descendants(layers.legend, Gtk.Button)
    assert button.get_label() == "Rain Radar"
    button.emit("clicked")
    assert layers.radar
    assert not layers.legend.get_visible()
    assert settings.load(start.path)[0] == catalogue.RADAR


def test_an_overlay_is_removed_next_to_its_name(start):
    layers = start()
    layers.show_layer("lightning")
    layers.show_layer("wind-barbs")
    first = descendants(layers.overlay_notes, Gtk.Button)[0]
    first.emit("clicked")
    assert list(layers.manager.overlays) == ["wind-barbs"]
    assert len(descendants(layers.overlay_notes, Gtk.Button)) == 1
    assert settings.load(start.path)[2] == {"wind-barbs": 0}


def test_the_source_note_has_one_owner(start):
    """An overlay switched on under DMI's radar, or the radar changed
    under an overlay, used to overwrite the other's note."""
    from cirro.attribution import DMI, DWD

    layers = start().manager
    note = start.map.get_license()
    layers._attribution.set_provider("dmi")
    assert note.get_extra_text() == DMI
    layers.set_overlay("warnings", True)
    assert note.get_extra_text() == f"{DMI} · {DWD} · {catalogue.BKG}"
    layers._attribution.set_provider("dwd")
    assert note.get_extra_text() == f"{DWD} · {catalogue.BKG}"
