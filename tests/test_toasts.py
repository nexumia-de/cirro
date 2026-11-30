"""Toasts go to the page that is in front (issue #86)."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Adw", "1")

from gi.repository import Adw  # noqa: E402

from cirro.toasts import PageToasts  # noqa: E402


@pytest.fixture
def pages():
    Adw.init()
    split = Adw.NavigationSplitView(
        sidebar=Adw.NavigationPage(title="Places", child=Adw.Bin()),
        content=Adw.NavigationPage(title="Map", child=Adw.Bin()),
        show_content=True,
    )
    map_overlay, list_overlay = Adw.ToastOverlay(), Adw.ToastOverlay()
    return split, map_overlay, list_overlay, PageToasts(split, map_overlay, list_overlay)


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
