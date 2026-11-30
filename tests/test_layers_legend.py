"""The legend below the map names the layer shown (issue #92), also for
screen readers while its legend still loads."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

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
    texts = []
    child = legend.get_first_child().get_first_child()
    while child:
        texts.append(child.get_label())
        child = child.get_next_sibling()
    assert texts == ["Temperature · Europe model", "ICON-EU model, ~7 km"]
    legend.set_legend(None)
    assert not legend.get_visible()
