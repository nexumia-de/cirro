"""Toasts go to the page that is in front (issue #86), and their text
leaves the button its room (issue #220) and keeps its end (#235)."""

from contextlib import contextmanager
from types import SimpleNamespace

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk  # noqa: E402

from cirro import locating  # noqa: E402
from cirro.layers.control import LayerControl  # noqa: E402
from cirro.radar_status import LAYER_FAILED  # noqa: E402
from cirro.toasts import PageToasts, set_text  # noqa: E402
from tests.main_loop import run_for, run_pending  # noqa: E402
from tests.widgets import descendants  # noqa: E402


@pytest.fixture
def pages():
    Adw.init()
    split = Adw.NavigationSplitView(
        sidebar=Adw.NavigationPage(title="Places", child=Adw.Bin()),
        content=Adw.NavigationPage(title="Map", child=Adw.Bin()),
        show_content=True,
    )
    map_overlay, list_overlay = Adw.ToastOverlay(), Adw.ToastOverlay()
    yield split, map_overlay, list_overlay, PageToasts(split, map_overlay, list_overlay)
    # Turning the page of a collapsed split view leaves libadwaita an idle
    # callback that writes into it: freed before that ran, the tests crash
    # later, anywhere (phosh-toolkit docs/closed-pages.md).
    run_pending()


def test_side_by_side_toasts_show_on_the_map(pages):
    split, map_overlay, _, toasts = pages
    assert toasts.overlay() is map_overlay
    # show-content only matters once the split view is collapsed.
    split.set_show_content(False)
    assert toasts.overlay() is map_overlay


def test_collapsed_toasts_follow_the_visible_page(pages):
    split, map_overlay, list_overlay, toasts = pages
    split.set_collapsed(True)
    assert toasts.overlay() is map_overlay
    split.set_show_content(False)
    assert toasts.overlay() is list_overlay
    split.set_show_content(True)
    assert toasts.overlay() is map_overlay


@contextmanager
def shown_at_360(toast):
    """The toast in an overlay as wide as the phone."""
    overlay = Adw.ToastOverlay(child=Adw.Bin(), width_request=360, height_request=300)
    window = Adw.Window(content=overlay)
    window.present()
    overlay.add_toast(toast)
    run_for(0.5)
    try:
        assert overlay.get_width() == 360
        yield overlay
    finally:
        window.destroy()


def cut_off(overlay):
    labels = descendants(overlay, Gtk.Label)
    return [label.get_text() for label in labels if label.get_layout().is_ellipsized()]


@pytest.mark.parametrize("factor", [1.0, 1.25])
@pytest.mark.parametrize(
    ("button", "text", "detail"),
    [
        ("_Search", "Location unavailable", "Turn on location in the system settings"),
        ("_Undo", "“Garmisch-Partenkirchen, Zugspitze” deleted", ""),
    ],
)
def test_the_text_leaves_the_button_its_room(button, text, detail, factor, text_scale):
    """Also with Large Text (1.25) the toast asks for no more than 360 px
    have. When it asks for more, libadwaita 1.5 narrows the text and 1.10
    cuts off the button's label, so only this fails on both."""
    text_scale(factor)
    toast = Adw.Toast(button_label=button)
    set_text(toast, text, detail)
    with shown_at_360(toast) as overlay:
        shown = overlay.get_last_child()
        ok, given = shown.compute_bounds(overlay)
        asks = shown.measure(Gtk.Orientation.HORIZONTAL, -1).natural
        assert ok and asks <= given.get_width()
        assert not cut_off(overlay)


def location_toast():
    return locating.failed_toast("There is no portal")


def layer_toast():
    control = LayerControl.__new__(LayerControl)
    control._failed_toast = None
    control._toasts = SimpleNamespace(add_toast=lambda toast: None)
    control._show_failed()
    return control._failed_toast


@pytest.mark.parametrize("factor", [1.0, 1.1, 1.25, 1.5])
@pytest.mark.parametrize(
    ("build", "text"),
    [(location_toast, locating.UNAVAILABLE), (layer_toast, LAYER_FAILED)],
)
def test_a_short_text_keeps_its_end(build, text, factor, text_scale):
    """Issue #235: as a toast's own title, always one line, it lost its
    end. Where it breaks, it breaks between words."""
    text_scale(factor)
    with shown_at_360(build()) as overlay:
        (label,) = (x for x in descendants(overlay, Gtk.Label) if x.get_text() == text)
        starts = [line.start_index for line in label.get_layout().get_lines_readonly()]
        assert all(text[start - 1] == " " for start in starts[1:])
        assert not cut_off(overlay)
