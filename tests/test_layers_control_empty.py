"""The time bar's text for a DWD base layer without time steps (issue #112)."""

from types import SimpleNamespace

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402
from widgets import descendants  # noqa: E402

from cirro import radar_status  # noqa: E402
from cirro.layers.control import LayerControl  # noqa: E402
from cirro.timebar import LOADING, TimeBar  # noqa: E402


def labels(widget):
    return [label.get_label() for label in descendants(widget, Gtk.Label)]


def control(base, radar=False):
    """A LayerControl around a fake manager; only the time bar is real."""
    if not Gtk.init_check():
        pytest.skip("no display")
    manager = SimpleNamespace(
        radar=radar,
        base=base,
        daily=False,
        steps=lambda: ([], None),
        follow=lambda time_: None,
        retry=lambda: setattr(base, "failed", False),
    )
    shown = LayerControl.__new__(LayerControl)
    shown.manager = manager
    shown._timebar = TimeBar()
    shown._radar_legend = Gtk.Box()
    shown.legend = SimpleNamespace(set_legend=lambda *args: None)
    shown._toasts = SimpleNamespace(add_toast=lambda toast: None)
    shown._failed_toast = None
    return shown, manager


def layer(caps=None, failed=False, timeless=False):
    return SimpleNamespace(caps=caps, failed=failed, timeless=timeless)


def test_loading_layer_is_not_loading_radar():
    shown, manager = control(layer())
    shown._timebar.set_empty()
    shown._on_changed(manager)
    texts = labels(shown._timebar)
    assert radar_status.LAYER_LOADING in texts
    assert LOADING not in texts
    assert not shown._timebar.usable


def test_failed_capabilities_say_no_data_for_this_layer():
    base = layer()
    shown, manager = control(base)
    shown._on_changed(manager)
    base.failed = True
    shown._on_failed(manager, "Temperature")
    texts = labels(shown._timebar)
    assert radar_status.LAYER_NO_DATA in texts
    assert LOADING not in texts
    # Retry is loading again until the answer is in.
    shown._retry()
    assert radar_status.LAYER_LOADING in labels(shown._timebar)


def test_layer_without_steps_after_capabilities_has_no_data():
    shown, manager = control(layer(caps=object()))
    shown._on_changed(manager)
    assert radar_status.LAYER_NO_DATA in labels(shown._timebar)


def test_failure_leaves_a_timeless_layer_and_the_radar_alone():
    shown, manager = control(layer(caps=object(), timeless=True))
    shown._timebar.set_timeless("Climate map")
    shown._on_failed(manager, "Climate")
    assert radar_status.LAYER_NO_DATA not in labels(shown._timebar)
    shown, manager = control(None, radar=True)
    shown._timebar.set_empty()
    shown._on_failed(manager, "Overlay")
    assert LOADING in labels(shown._timebar)


def test_texts_fit_360_px():
    assert len(radar_status.LAYER_NO_DATA) <= 24
    assert len(radar_status.LAYER_LOADING) <= 24
