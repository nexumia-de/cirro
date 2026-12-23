"""The legend below the map names the layer shown (issue #92), also for
screen readers while its legend still loads, and has the way back to the
rain radar next to the name (issue #150)."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402
from widgets import descendants  # noqa: E402

from cirro.layers.legend import LayerLegend  # noqa: E402

pytestmark = pytest.mark.skipif(not Gtk.init_check(), reason="no display")


def test_heading_and_label_while_the_legend_loads():
    legend = LayerLegend()
    labels = []
    legend.update_property = lambda _props, values: labels.append(values[0])
    legend.set_legend(None, "Pollen · Hazel")
    legend.set_legend(None, "Temperature · Europe model", "ICON-EU model, ~7 km")
    assert legend.get_visible()
    assert labels[-1] == "Legend of Temperature · Europe model"
    texts = [label.get_label() for label in descendants(legend, Gtk.Label)]
    assert texts == ["Temperature · Europe model", "ICON-EU model, ~7 km", "Rain Radar"]
    legend.set_legend(None)
    assert not legend.get_visible()


def test_rain_radar_button():
    legend = LayerLegend()
    asked = []
    legend.connect("rain-radar", lambda *_: asked.append(True))
    legend.set_legend(None, "Pollen · Hazel")
    (button,) = descendants(legend, Gtk.Button)
    button.emit("clicked")
    assert asked == [True]
