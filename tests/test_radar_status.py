"""Banner and time bar texts for a failed or outdated radar."""

import pytest

pytest.importorskip("h5py")
gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402
from test_frames import T0  # noqa: E402

from cirro import radar_status  # noqa: E402
from cirro.frames import Entry  # noqa: E402
from cirro.time_text import clock  # noqa: E402
from cirro.timebar import LOADING, TimeBar  # noqa: E402


def test_no_banner_while_loading_or_fresh():
    assert radar_status.banner(None, False, False) is None
    # Stale without data: nothing has failed yet, the time bar says "Loading".
    assert radar_status.banner(None, True, False) is None
    assert radar_status.banner(T0, False, False) is None


def test_failure_without_data_offers_retry():
    assert radar_status.banner(None, False, True) == (
        "No radar data – check the connection",
        "Retry",
    )


def test_old_data_wins_over_a_failure():
    title, button = radar_status.banner(T0, True, True)
    assert title == f"Radar data from {clock(T0)} is out of date"
    assert button == "Reload"


def test_toast_titles_fit_360_px():
    # About 30 characters fit next to a button at 360 px.
    for title in (radar_status.RELOAD_FAILED, radar_status.LAYER_FAILED):
        assert len(title) <= 20


def labels(widget):
    found = []
    child = widget.get_first_child()
    while child:
        if isinstance(child, Gtk.Label):
            found.append(child.get_label())
        found += labels(child)
        child = child.get_next_sibling()
    return found


def test_time_bar_says_why_it_is_empty():
    if not Gtk.init_check():
        pytest.skip("no display")
    bar = TimeBar()
    # What others append (the Map Layers button) stays usable (#98).
    extra = Gtk.Button()
    bar.append(extra)
    assert LOADING in labels(bar)
    bar.set_empty(radar_status.NO_DATA)
    assert radar_status.NO_DATA in labels(bar)
    assert LOADING not in labels(bar)
    assert not bar.usable
    assert not bar._play.get_sensitive() and not bar._scale.is_sensitive()
    assert extra.is_sensitive()
    # A retry is loading again; frames replace the text.
    bar.set_empty()
    assert LOADING in labels(bar)
    bar.set_frames([Entry("a", T0, T0, False, b"")], T0)
    assert LOADING not in labels(bar)
    assert bar.usable
    assert bar._play.is_sensitive() and bar._scale.is_sensitive()
    bar.set_timeless("No time steps")
    assert not bar.usable and extra.is_sensitive()
