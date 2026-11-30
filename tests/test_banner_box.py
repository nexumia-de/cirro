"""The banner never lies over the map (issue #99)."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from cirro import radar_status  # noqa: E402
from cirro.banner_box import banner_box  # noqa: E402


def bounds(widget, window):
    """(top, bottom) of `widget` in the window."""
    ok, rect = widget.compute_bounds(window)
    assert ok
    return rect.get_y(), rect.get_y() + rect.get_height()


@pytest.mark.parametrize("width", [360, 1000])
@pytest.mark.parametrize("revealed", [True, False])
def test_content_starts_below_the_banner(width, revealed):
    Adw.init()
    title, label = radar_status.banner(None, False, True)
    banner = Adw.Banner(title=title, button_label=label, revealed=revealed)
    content = Gtk.Box()
    view = Adw.ToolbarView(content=banner_box(banner, content))
    view.add_top_bar(Adw.HeaderBar())
    window = Adw.Window(content=view, default_width=width, default_height=720)
    window.present()
    context = GLib.MainContext.default()
    # Past the banner's reveal animation.
    done = []
    GLib.timeout_add(600, lambda: done.append(True))
    while not done:
        context.iteration(True)
    try:
        # The window is a little narrower than asked for (its shadow).
        assert window.get_width() <= width
        banner_top, banner_bottom = bounds(banner, window)
        content_top, content_bottom = bounds(content, window)
        assert content_top == pytest.approx(banner_bottom, abs=1)
        assert content_bottom == pytest.approx(bounds(view, window)[1], abs=1)
        if revealed:
            assert banner_bottom - banner_top > 30
        else:
            assert banner_bottom - banner_top == pytest.approx(0, abs=1)
    finally:
        window.destroy()
