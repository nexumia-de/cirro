"""Overlays have no legend, so the model behind each one is listed below
the legend (issue #104), with a button that removes it (issue #150)."""

import time
from types import SimpleNamespace

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk  # noqa: E402
from widgets import descendants  # noqa: E402

from cirro.layers import catalogue  # noqa: E402
from cirro.layers.control import LayerControl  # noqa: E402
from cirro.layers.overlay_notes import MAX_HEIGHT, OverlayNotes  # noqa: E402

pytestmark = pytest.mark.skipif(not Gtk.init_check(), reason="no display")


def texts(notes):
    lines = []
    row = descendants(notes, Gtk.Box)[0].get_first_child()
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


def test_many_overlays_scroll_instead_of_covering_the_map():
    """All 15 at 44 px each would be higher than a phone's window."""
    notes = OverlayNotes()

    def height(count):
        notes.set_overlays([(str(i), f"Overlay {i}", "Model") for i in range(count)])
        return notes.measure(Gtk.Orientation.VERTICAL, 360)[:2]

    one, two, many = height(1), height(2), height(15)
    assert one[1] < two[1] < many[1] <= MAX_HEIGHT
    # On a short window the lines give way, down to one.
    assert many[0] <= one[1]


def test_the_list_keeps_its_place_when_a_line_is_removed():
    """Else the button under the finger belongs to another overlay."""
    notes = OverlayNotes()
    shown = [(str(i), f"Overlay {i}", "Model") for i in range(15)]
    notes.connect("remove", lambda _, name: notes.set_overlays([s for s in shown if s[0] != name]))
    notes.set_overlays(shown)
    window = Gtk.Window(child=notes, default_width=360, default_height=100)
    window.present()
    place = notes.get_vadjustment()

    def wait(condition):
        end = time.monotonic() + 5
        while not condition() and time.monotonic() < end:
            GLib.MainContext.default().iteration(False)
        assert condition()

    def settle():
        """GTK moves a lost focus, and the list with it, frames later."""
        end = time.monotonic() + 0.5
        wait(lambda: time.monotonic() > end)

    wait(lambda: place.get_upper() > place.get_page_size() > 1)
    place.set_value(136)
    button = descendants(notes, Gtk.Button)[4]
    button.grab_focus()  # as a click does; scrolls the line into view
    settle()
    before, at = place.get_upper(), place.get_value()
    assert at > 100
    button.emit("clicked")
    wait(lambda: place.get_upper() < before)
    settle()
    assert abs(place.get_value() - at) <= 1
    assert descendants(notes, Gtk.Button)[4].is_focus()
    assert [line[0] for line in texts(notes)] == [f"Overlay {i}" for i in range(15) if i != 4]
    # A line that changed is replaced, in the order given.
    notes.set_overlays([shown[2], ("0", "Overlay 0", "Other"), shown[1]])
    assert texts(notes) == [["Overlay 2", "Model"], ["Overlay 0", "Other"], ["Overlay 1", "Model"]]
    window.destroy()
