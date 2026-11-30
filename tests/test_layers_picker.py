"""The layer picker's rows at phone width (issue #92): the chosen variant
is in the subtitle, which wraps, not in a value label that is cut."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402

from cirro.layers import catalogue, picker  # noqa: E402
from cirro.layers.control import shown_title  # noqa: E402

pytestmark = pytest.mark.skipif(not Gtk.init_check(), reason="no display")


def test_subtitle_names_the_variant_then_the_note():
    layer = catalogue.get("precip-eu")
    assert picker.subtitle(layer, 3) == "24 hours · Europe"
    assert picker.subtitle(catalogue.get("lightning")) == "Detected and forecast, next 3 hours"
    assert "overlay" not in picker.subtitle(catalogue.get("wind-barbs"), 0)
    # Subtitles are markup.
    amp = catalogue.Layer("x", "X", "Wind", ("x",), note="a & b")
    assert picker.subtitle(amp) == "a &amp; b"


def test_variant_row_keeps_the_variant_in_the_subtitle():
    Adw.init()
    layer = catalogue.get("precip-eu")
    row = picker._variant_row(layer, 0)
    assert row.get_use_subtitle()
    assert row.get_subtitle() == "1 hour · Europe"
    row.set_selected(3)
    assert row.get_subtitle() == "24 hours · Europe"
    # libadwaita after 1.5 writes the variant alone after notify::selected.
    row.set_subtitle("24 hours")
    assert row.get_subtitle() == "24 hours · Europe"


def test_shown_title():
    assert shown_title(catalogue.get("pollen"), 3) == "Pollen · Birch"
    assert shown_title(catalogue.get("lightning"), 0) == "Lightning Areas"
