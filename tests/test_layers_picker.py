"""The layer picker's rows: the chosen variant is in the subtitle, which
wraps, not in a value label that is cut (issue #92); a tap on a row shows
the layer, the button at its end chooses the variant (issue #145). What
is on comes first, in *Shown Now*, in step with the list (issue #150)."""

import time
from types import SimpleNamespace

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, GLib, Graphene, Gtk  # noqa: E402
from widgets import descendants  # noqa: E402

from cirro.layers import catalogue, picker  # noqa: E402
from cirro.layers.control import shown_title  # noqa: E402
from cirro.layers.variant_row import VariantRow  # noqa: E402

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
    row = VariantRow(catalogue.get("precip-eu"), 0, Gtk.CheckButton())
    assert row.get_subtitle() == "1 hour · Europe"
    pick(row, 3)
    assert row.get_subtitle() == "24 hours · Europe"


def test_a_saved_variant_that_is_gone_is_the_last_one():
    Adw.init()
    layer = catalogue.get("precip-eu")
    row = VariantRow(layer, 99, Gtk.CheckButton())
    assert row.selected == len(layer.variants) - 1


def test_shown_title():
    assert shown_title(catalogue.get("pollen"), 3) == "Pollen · Birch"
    assert shown_title(catalogue.get("lightning"), 0) == "Lightning Areas"


class Manager:
    """The part of LayerManager the picker uses, without a map."""

    def __init__(self, base=catalogue.RADAR, variant=0):
        self.base_id, self.base_variant = base, variant
        self.overlays = {}
        self.calls = 0

    def set_base(self, layer_id, variant=0):
        self.calls += 1
        self.base_id, self.base_variant = layer_id, variant

    def set_overlay(self, layer_id, enabled, variant=0):
        self.calls += 1
        self.overlays.pop(layer_id, None)
        if enabled:
            self.overlays[layer_id] = SimpleNamespace(variant_index=variant)

    @property
    def shown(self):
        return {name: view.variant_index for name, view in self.overlays.items()}


@pytest.fixture
def rows_of():
    """Opens the picker in a window; its rows by title."""
    Adw.init()
    # A switch changes when its animation ends.
    settings = Gtk.Settings.get_default()
    animations = settings.props.gtk_enable_animations
    settings.props.gtk_enable_animations = False
    window = Adw.Window(default_width=360, default_height=720)
    window.present()

    def rows(manager):
        dialog = picker.LayerPicker(manager)
        dialog.present(window)
        # The list's rows: after those of *Shown Now*, which it repeats.
        return {row.get_title(): row for row in descendants(dialog, Adw.ActionRow)}

    yield rows
    window.destroy()
    settings.props.gtk_enable_animations = animations


def pick(row, index):
    """Choose a variant in the row's list, as a tap on it does."""
    row.variants.emit("row-activated", row.variants.get_row_at_index(index))


def title(layer_id):
    return catalogue.get(layer_id).title


def test_tapping_a_base_row_shows_the_layer_with_its_variant(rows_of):
    # Issue #145: the row only opened the list of variants.
    manager = Manager()
    rows = rows_of(manager)
    rows[title("precip-eu")].activate()
    assert (manager.base_id, manager.base_variant) == ("precip-eu", 0)
    rows["Rain Radar"].activate()
    assert manager.base_id == catalogue.RADAR


def test_tapping_an_overlay_row_switches_it_on_and_off(rows_of):
    manager = Manager()
    row = rows_of(manager)[title("wind-barbs")]
    row.activate()
    assert manager.shown == {"wind-barbs": 0}
    row.activate()
    assert manager.shown == {}


def test_picking_the_ticked_variant_shows_the_layer(rows_of):
    manager = Manager()
    rows = rows_of(manager)
    pick(rows[title("precip-eu")], 0)
    assert (manager.base_id, manager.base_variant) == ("precip-eu", 0)
    pick(rows[title("wind-barbs")], 0)
    assert manager.shown == {"wind-barbs": 0}


def test_picking_another_variant_shows_it_and_the_row_keeps_it(rows_of):
    manager = Manager()
    rows = rows_of(manager)
    rain, wind = rows[title("precip-eu")], rows[title("wind-barbs")]
    pick(rain, 2)
    assert (manager.base_id, manager.base_variant) == ("precip-eu", 2)
    pick(wind, 1)
    assert manager.shown == {"wind-barbs": 1}
    # Away and back: the variant is still the row's.
    rows["Rain Radar"].activate()
    rain.activate()
    assert (manager.base_id, manager.base_variant) == ("precip-eu", 2)
    wind.activate()
    wind.activate()
    assert manager.shown == {"wind-barbs": 1}


def test_what_is_shown_already_is_not_loaded_again(rows_of):
    manager = Manager("precip-eu", 1)
    manager.overlays["wind-barbs"] = SimpleNamespace(variant_index=1)
    rows = rows_of(manager)
    rows[title("precip-eu")].activate()
    pick(rows[title("precip-eu")], 1)
    pick(rows[title("wind-barbs")], 1)
    assert manager.calls == 0


# Shown Now


def groups(row):
    """The page's groups, *Shown Now* first."""
    page = row.get_ancestor(Adw.PreferencesPage)
    return descendants(page, Adw.PreferencesGroup)


def shown_now(rows):
    """*Shown Now*: its rows by title, in order."""
    group = groups(rows["Rain Radar"])[0]
    assert group.get_title() == "Shown Now"
    return {row.get_title(): row for row in descendants(group, Adw.ActionRow)}


def switch(row):
    return descendants(row, Gtk.Switch)[0]


def test_shown_now_comes_first_with_the_base_layer_and_the_overlays(rows_of):
    manager = Manager("precip-eu", 1)
    manager.set_overlay("wind-barbs", True, 1)
    manager.set_overlay("lightning", True)
    shown = shown_now(rows_of(manager))
    # The overlays in the list's order, not in the order of switching on.
    assert list(shown) == [title("precip-eu"), title("lightning"), title("wind-barbs")]
    assert shown[title("precip-eu")].get_subtitle() == "3 hours · Europe"
    assert switch(shown[title("wind-barbs")]).get_active()
    # The base layer can only be replaced, not turned off.
    assert not descendants(shown[title("precip-eu")], Gtk.CheckButton)


def test_an_overlay_is_turned_off_in_shown_now(rows_of):
    manager = Manager()
    manager.set_overlay("wind-barbs", True, 1)
    rows = rows_of(manager)
    shown_now(rows)[title("wind-barbs")].activate()
    assert manager.shown == {}
    assert list(shown_now(rows)) == ["Rain Radar"]
    row = rows[title("wind-barbs")]
    assert not switch(row).get_active()
    # On again in the list: with the variant it had.
    row.activate()
    assert manager.shown == {"wind-barbs": 1}


def test_shown_now_follows_the_list(rows_of):
    manager = Manager()
    rows = rows_of(manager)
    assert list(shown_now(rows)) == ["Rain Radar"]
    rows[title("wind-barbs")].activate()
    rows[title("lightning")].activate()
    assert list(shown_now(rows)) == ["Rain Radar", title("lightning"), title("wind-barbs")]
    pick(rows[title("precip-eu")], 2)
    pick(rows[title("wind-barbs")], 1)
    shown = shown_now(rows)
    assert list(shown) == [title("precip-eu"), title("lightning"), title("wind-barbs")]
    assert shown[title("precip-eu")].selected == 2
    assert shown[title("wind-barbs")].selected == 1
    rows[title("lightning")].activate()
    assert list(shown_now(rows)) == [title("precip-eu"), title("wind-barbs")]
    rows["Rain Radar"].activate()
    assert list(shown_now(rows)) == ["Rain Radar", title("wind-barbs")]


def test_a_variant_chosen_in_shown_now_is_the_lists_too(rows_of):
    manager = Manager("precip-eu", 1)
    manager.set_overlay("wind-barbs", True, 0)
    rows = rows_of(manager)
    shown = shown_now(rows)
    pick(shown[title("precip-eu")], 3)
    pick(shown[title("wind-barbs")], 1)
    assert (manager.base_id, manager.base_variant) == ("precip-eu", 3)
    assert manager.shown == {"wind-barbs": 1}
    assert rows[title("precip-eu")].selected == 3
    assert rows[title("wind-barbs")].selected == 1
    # The rows stay, so the focus does too.
    assert shown_now(rows) == shown


def wait(condition):
    context = GLib.MainContext.default()
    end = time.monotonic() + 5
    while not condition() and time.monotonic() < end:
        context.iteration(False)
    assert condition()


def test_the_tapped_row_stays_in_place(rows_of):
    """*Shown Now* grows above it: the next tap would hit another row."""
    manager = Manager()
    rows = rows_of(manager)
    row = rows[title("wind-barbs")]
    scroller = row.get_ancestor(Gtk.ScrolledWindow)
    place = scroller.get_vadjustment()
    wait(lambda: place.get_upper() > place.get_page_size() > 1)

    def top():
        return row.compute_point(scroller, Graphene.Point()).out_point.y

    group = groups(row)[0]
    place.set_value(place.get_value() + top() - 300)
    wait(lambda: abs(top() - 300) <= 1)
    for shown in (True, False):
        before, height = top(), group.get_height()
        row.activate()
        assert bool(manager.shown) == shown
        wait(lambda height=height: group.get_height() != height)
        assert abs(top() - before) <= 1
