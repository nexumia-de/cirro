"""Overlays have no legend, so the model behind each one is listed below
the legend (issue #104), with a button that removes it (issue #150)."""

from types import SimpleNamespace

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402
from widgets import descendants  # noqa: E402

from cirro.layers import catalogue  # noqa: E402
from cirro.layers.control import LayerControl  # noqa: E402
from cirro.layers.overlay_notes import OverlayNotes  # noqa: E402

pytestmark = pytest.mark.skipif(not Gtk.init_check(), reason="no display")


def texts(notes):
    lines = []
    row = notes.get_first_child()
    while row:
        lines.append([label.get_label() for label in descendants(row, Gtk.Label)])
        row = row.get_next_sibling()
    return lines


def view(layer_id, index=0):
    layer = catalogue.get(layer_id)
    return SimpleNamespace(layer=layer, variant_index=index, variant=layer.variant(index))


def test_each_overlay_is_a_line_with_its_model():
    notes = OverlayNotes()
    assert not notes.get_visible()
    notes.set_overlays([("isobars", "Isobars", "ICON-EU model"), ("x", "Wind Barbs", "")])
    assert notes.get_visible()
    assert texts(notes) == [["Isobars", "ICON-EU model"], ["Wind Barbs"]]
    notes.set_overlays([])
    assert not notes.get_visible()
    assert texts(notes) == []


def test_control_names_variant_and_model_of_every_shown_overlay():
    control = LayerControl.__new__(LayerControl)
    control.overlay_notes = OverlayNotes()
    overlays = {v.layer.id: v for v in (view("autowarn", 1), view("flashes"))}
    control._on_overlays(SimpleNamespace(overlays=overlays, resized=lambda: None))
    lines = texts(control.overlay_notes)
    assert lines[0][0] == "Automatic Nowcast Warnings · Analysis"
    assert lines[0][1] == "NowCastMIX, moved forward 60 min"
    assert lines[1][1] == "Meteosat Lightning Imager"
    control._on_overlays(SimpleNamespace(overlays={}, resized=lambda: None))
    assert not control.overlay_notes.get_visible()


def test_the_button_of_a_line_removes_its_overlay():
    notes = OverlayNotes()
    removed = []
    notes.connect("remove", lambda _, layer_id: removed.append(layer_id))
    notes.set_overlays([("isobars", "Isobars", "ICON-EU model"), ("x", "Wind Barbs", "")])
    buttons = descendants(notes, Gtk.Button)
    assert len(buttons) == 2
    buttons[1].emit("clicked")
    assert removed == ["x"]
