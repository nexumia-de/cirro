"""Closed dialogs are freed (issue #172, phosh-toolkit
docs/closed-pages.md): each one is opened, used and closed as the user
does, and then nothing may hold it. What this does not show: the memory
of a phone, and the GTK of the GNOME runtime."""

import gc
import time
from pathlib import Path

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Adw", "1")
gi.require_version("Shumate", "1.0")
gi.require_version("Xdp", "1.0")

from gi.repository import Adw, GLib, Gtk  # noqa: E402

from cirro.layers import catalogue  # noqa: E402
from cirro.layers.variant_row import VariantRow  # noqa: E402
from cirro.warnings import cap  # noqa: E402
from tests.widgets import descendants  # noqa: E402

BERLIN = {"id": "berlin", "latitude": 52.52, "longitude": 13.4, "name": "Berlin"}
CAP = next((Path(__file__).parent / "data" / "cap").glob("*.zip"))
TIMES = 3


def run_until(condition, seconds=5):
    context = GLib.MainContext.default()
    end = time.monotonic() + seconds
    while not condition():
        assert time.monotonic() < end, "timed out"
        if not context.iteration(False):
            time.sleep(0.005)


@pytest.fixture
def window(make):
    settings = Gtk.Settings.get_default()
    animations = settings.props.gtk_enable_animations
    settings.props.gtk_enable_animations = False
    window, _ = make(places=[BERLIN], default="berlin")
    window.present()
    yield window
    settings.props.gtk_enable_animations = animations


def warnings(count):
    found = cap.parse_zip(CAP.read_bytes())
    return [next(w for w in found if w.event == event) for event in ("frost", "fog")[:count]]


def warning_list(window):
    window.warning_line.set_warnings(warnings(2), None)
    window.warning_line.emit("clicked")


def warning_detail(window):
    warning_list(window)
    dialog = window.get_visible_dialog()
    descendants(dialog, Adw.ActionRow)[0].emit("activated")
    assert len(dialog._nav.get_navigation_stack()) == 2


def warning_detail_and_back(window):
    warning_detail(window)
    assert window.get_visible_dialog()._nav.pop()


def only_warning(window):
    window.warning_line.set_warnings(warnings(1), None)
    window.warning_line.emit("clicked")


def preferences(window):
    window.props.application.lookup_action("preferences").activate(None)


def layers(window):
    window.lookup_action("layers").activate(None)


def layers_changed(window):
    """Every kind of row used: *Shown Now* gets and loses rows."""
    layers(window)
    picker = window.get_visible_dialog()
    overlay = next(row for row in picker._overlay_rows if row._layer.variants)
    overlay._switch.set_active(True)
    base = next(row for row in picker._base_rows.values() if isinstance(row, VariantRow))
    base.variants.emit("row-activated", base.variants.get_row_at_index(1))
    assert not window.layers.radar and window.layers.manager.overlays
    overlay._switch.set_active(False)
    picker._radios[catalogue.RADAR].set_active(True)
    assert window.layers.radar and not window.layers.manager.overlays


def rename(window):
    window.place_actions.rename("berlin")


def search(window):
    window.place_actions.search()


def add_from_search(window):
    window.place_actions.add_from_search(None)


def about(window):
    window.props.application.lookup_action("about").activate(None)


def whats_new(window):
    window.props.application.lookup_action("whats-new").activate(None)


def report(window):
    window.props.application.lookup_action("report-problem").activate(None)


OPEN = [
    warning_list,
    warning_detail,
    warning_detail_and_back,
    only_warning,
    preferences,
    layers,
    layers_changed,
    rename,
    search,
    add_from_search,
    about,
    whats_new,
    report,
]


def close(window, dialog):
    """As the close button does. libadwaita 1.5.0 forgets close() while
    the dialog still opens."""

    def gone():
        if window.get_visible_dialog() is dialog:
            dialog.close()
        return dialog.get_parent() is None

    run_until(gone)


def open_and_close(window, show, freed):
    """`freed` gets an entry when GTK has let go of the dialog. Not
    Python's weakref: of a class without Python code (the rename dialog)
    only the wrapper would be watched."""
    show(window)
    run_until(lambda: window.get_visible_dialog() is not None)
    dialog = window.get_visible_dialog()
    dialog.weak_ref(freed.append, True)
    run_until(dialog.get_mapped)
    close(window, dialog)


@pytest.mark.parametrize("show", OPEN, ids=lambda show: show.__name__)
def test_a_closed_dialog_is_freed(window, show):
    freed = []
    for _ in range(TIMES):
        open_and_close(window, show, freed)
    end = time.monotonic() + 2
    while len(freed) < TIMES and time.monotonic() < end:
        GLib.MainContext.default().iteration(False)
        gc.collect()
    assert len(freed) == TIMES


def test_the_rows_of_an_open_picker_act(window):
    """Only the window holds the picker, as in the app: handlers
    connected with weakly() still run."""
    layers(window)
    manager = window.layers.manager

    def row(layer_id, kind):
        """The first row: in *Shown Now* once the map shows the layer."""
        gc.collect()
        title = GLib.markup_escape_text(catalogue.get(layer_id).title)
        rows = descendants(window.get_visible_dialog(), Adw.ActionRow)
        return descendants(next(r for r in rows if r.get_title() == title), kind)[0]

    def choose(layer_id, index):
        variants = row(layer_id, Gtk.MenuButton).get_popover().get_child()
        variants = descendants(variants, Gtk.ListBox)[0]
        variants.emit("row-activated", variants.get_row_at_index(index))

    row("precip-eu", Gtk.CheckButton).set_active(True)
    assert (manager.base_id, manager.base_variant) == ("precip-eu", 0)
    choose("precip-eu", 2)
    assert (manager.base_id, manager.base_variant) == ("precip-eu", 2)
    row("wind-barbs", Gtk.Switch).set_active(True)
    assert list(manager.overlays) == ["wind-barbs"]
    choose("wind-barbs", 1)
    assert manager.overlays["wind-barbs"].variant_index == 1
    row("wind-barbs", Gtk.Switch).set_active(False)
    assert not manager.overlays
    close(window, window.get_visible_dialog())


def test_closing_the_preferences_changes_no_setting(window):
    """Emptying the dialog takes its rows apart; that is no choice."""
    app = window.props.application
    names = ("playback-speed", "save-mobile-data", "notifications")

    def settings():
        states = [app.lookup_action(name).get_state().unpack() for name in names]
        return window.places.default.id, *states

    before = settings()
    assert before[0] == "berlin"
    freed = []
    open_and_close(window, preferences, freed)
    run_until(lambda: gc.collect() is not None and freed)
    assert settings() == before
