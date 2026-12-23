"""The bar below the map moves next to it on a short window (issue #107)
and is as high as its wrapped content needs (issue #148)."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from cirro.side_panel import SIDE_WIDTH, SidePanel  # noqa: E402


def settle(ms=300):
    context = GLib.MainContext.default()
    done = []
    GLib.timeout_add(ms, lambda: done.append(True))
    while not done:
        context.iteration(True)


def make(width, height):
    Adw.init()
    view = Adw.ToolbarView()
    bar = Gtk.Label(label="bar", height_request=100)
    area = Gtk.Box()
    panel = SidePanel(bar, area)
    view.set_content(panel)
    window = Adw.Window(content=view, default_width=width, default_height=height)
    window.present()
    settle()
    return window, panel, bar, area


def bounds(widget, window):
    ok, rect = widget.compute_bounds(window)
    assert ok
    return rect


def test_bar_starts_below_the_map():
    window, panel, bar, area = make(720, 360)
    try:
        assert not panel.beside
        assert (
            bounds(bar, window).get_y()
            >= bounds(area, window).get_y() + bounds(area, window).get_height()
        )
    finally:
        window.destroy()


def test_content_that_wraps_is_not_cut_off():
    """A legend that is longer at 360 px than at its natural width."""
    Adw.init()
    area = Gtk.Box()
    legend = Gtk.Label(wrap=True)
    view = Adw.ToolbarView(content=SidePanel(Adw.Clamp(maximum_size=560, child=legend), area))
    view.add_top_bar(Adw.HeaderBar())
    window = Adw.Window(content=view, default_width=360, default_height=720)
    window.present()
    try:
        settle()
        # The content arrives while the window is open, as a layer's does.
        legend.set_label("None, none to low, low, low to moderate, moderate, high " * 5)
        settle()
        needed = legend.measure(Gtk.Orientation.VERTICAL, legend.get_width())[0]
        assert needed > legend.measure(Gtk.Orientation.VERTICAL, 560)[0]
        rect = bounds(legend, window)
        assert rect.get_height() >= needed
        assert rect.get_y() + rect.get_height() <= window.get_height()
        map_rect = bounds(area, window)
        assert map_rect.get_y() + map_rect.get_height() <= rect.get_y()
    finally:
        window.destroy()


def test_bar_moves_to_the_right_of_the_map_and_back():
    window, panel, bar, area = make(720, 360)
    try:
        panel.to_side()
        settle()
        assert panel.beside
        map_rect, bar_rect = bounds(area, window), bounds(bar, window)
        assert bar_rect.get_x() >= map_rect.get_x() + map_rect.get_width()
        assert bounds(bar.get_parent(), window).get_width() >= SIDE_WIDTH - 2
        # The map keeps the full height of the page.
        assert map_rect.get_height() > 250

        panel.to_bar()
        settle()
        assert not panel.beside
        assert (
            bounds(bar, window).get_y()
            >= bounds(area, window).get_y() + bounds(area, window).get_height()
        )
    finally:
        window.destroy()


def test_long_text_keeps_the_panel_width():
    window, panel, bar, area = make(720, 360)
    try:
        panel.to_side()
        settle()
        before = bounds(area, window).get_width()
        bar.set_wrap(True)
        bar.set_label("Light rain from 21:55, heavier from 22:20 until about 23:10, then dry")
        settle()
        assert bounds(bar, window).get_width() == SIDE_WIDTH
        assert bounds(area, window).get_width() == before
    finally:
        window.destroy()


def test_moving_twice_is_harmless():
    window, panel, bar, area = make(720, 360)
    try:
        panel.to_bar()
        panel.to_side()
        panel.to_side()
        assert panel.beside
        panel.to_bar()
        panel.to_bar()
        assert not panel.beside
        assert bar.get_parent() is not None
    finally:
        window.destroy()
