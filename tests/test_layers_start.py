"""A new start opens with the rain radar and brings the overlays back
(issue #150); one tap leads back to it from another layer."""

from datetime import UTC, datetime, timedelta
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
from cirro.radar_status import LAYER_FAILED  # noqa: E402
from cirro.timebar import TimeBar  # noqa: E402

pytestmark = pytest.mark.skipif(not Gtk.init_check(), reason="no display")


class View(GObject.Object):
    """A layer on the map that asks no server."""

    __gsignals__ = {
        name: (GObject.SignalFlags.RUN_FIRST, None, args)
        for name, args in (
            ("steps-changed", ()),
            ("failed", (str,)),
            ("image", ()),
            ("stalled", ()),
        )
    }
    caps, steps, failed, timeless = None, (), False, False

    def __init__(self, layer, variant, viewport, _cache, _executor):
        super().__init__()
        self.layer, self.variant_index = layer, variant
        self.variant = layer.variant(variant)
        self.drawing = RadarLayer(viewport)
        self.loaded = set()
        self.retried = False

    def ready(self, time_):
        return time_ in self.loaded

    def now_index(self, _now):
        return 0

    def retry(self):
        self.retried = True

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
        return control.LayerControl(simple_map, radar, pins, TimeBar(), Gtk.Box(), Gtk.Box(), None)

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
    from cirro.attribution import DMI, DWD, OSM

    layers = start().manager
    note = start.map.get_license()
    layers._attribution.set_provider("dmi")
    assert note.get_extra_text() == f"{OSM} · {DMI}"
    layers.set_overlay("warnings", True)
    assert note.get_extra_text() == f"{OSM} · {DMI} · {DWD} · {catalogue.BKG}"
    layers._attribution.set_provider("dwd")
    assert note.get_extra_text() == f"{OSM} · {DWD} · {catalogue.BKG}"


@pytest.fixture
def playing(start):
    """A layer that plays and waits for its second step."""
    layers = start()
    layers.toasts = []
    layers._toasts = SimpleNamespace(add_toast=layers.toasts.append)
    layers.show_layer("temperature")
    first = datetime(2027, 1, 1, tzinfo=UTC)
    view = layers.manager.base
    view.steps = [first + timedelta(hours=hours) for hours in range(3)]
    view.loaded = {view.steps[0]}
    layers._timebar.set_frames([manager.Step(t, False) for t in view.steps], first)
    layers._timebar.set_playing(True)
    return layers


def test_playback_that_cannot_go_on_stops_and_says_so(playing):
    """Issue #198: the bar stayed on "Pause" and did not move."""
    playing.manager.base.emit("stalled")
    assert not playing._timebar.playing
    (toast,) = playing.toasts
    assert toast.get_custom_title().get_text() == LAYER_FAILED
    assert toast.get_button_label() == "_Retry"
    toast.emit("button-clicked")
    assert playing.manager.base.retried and playing._timebar.playing


def test_a_step_given_up_says_nothing_while_paused(playing):
    playing._timebar.set_playing(False)
    playing.manager.base.emit("stalled")
    assert not playing.toasts


def test_retry_does_not_play_what_was_paused(playing):
    playing._timebar.set_playing(False)
    playing.manager.base.emit("failed", "timed out")
    (toast,) = playing.toasts
    toast.emit("button-clicked")
    assert playing.manager.base.retried and not playing._timebar.playing


def test_play_selects_the_step_shown_again(playing):
    """So that its layer asks again for the steps it gave up."""
    bar, selected = playing._timebar, []
    bar.set_playing(False)
    bar.connect("selected", lambda _bar, index: selected.append(index))
    bar.set_playing(True)
    assert selected == [0]
