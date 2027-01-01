"""Map layers in the window: the "Layers" button on the map, the time
bar while a DWD base layer is shown, the legend below the map and the
value under a tap. The window keeps the radar; this switches between
the radar's timeline and a layer's (docs/map-layers.md)."""

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro import toasts as toast_text  # noqa: E402
from cirro.layers import catalogue, demo  # noqa: E402
from cirro.layers.legend import LayerLegend  # noqa: E402
from cirro.layers.manager import LayerManager  # noqa: E402
from cirro.layers.overlay_notes import OverlayNotes  # noqa: E402
from cirro.layers.picker import LayerPicker  # noqa: E402
from cirro.radar_status import LAYER_FAILED, LAYER_LOADING, LAYER_NO_DATA  # noqa: E402
from cirro.timebar import updated  # noqa: E402

LAYERS_ICON = "de.nexumia.Cirro-layers-symbolic"


def shown_title(layer, variant):
    """What the map shows, above the legend: "Pollen · Birch"."""
    if not layer.variants:
        return layer.title
    return f"{layer.title} · {layer.variant(variant).label}"


class LayerControl:
    def __init__(
        self,
        window,
        simple_map,
        radar_layer,
        pins,
        timebar,
        radar_legend,
        legend_box,
        toasts,
        radar_timeline,
        persist=True,
    ):
        """`radar_timeline()` gives (entries, analysis time) of the radar,
        to put back on the time bar when the radar is chosen again."""
        self._window = window
        self._timebar = timebar
        self._radar_legend = radar_legend
        self._legend_box = legend_box
        self._toasts = toasts
        self._radar_timeline = radar_timeline
        self._map = simple_map
        self._failed_toast = None
        self.manager = LayerManager(simple_map, radar_layer, pins, persist)
        self.manager.connect("changed", self._on_changed)
        self.manager.connect("legend", self._on_legend)
        self.manager.connect("overlays", self._on_overlays)
        self.manager.connect("failed", self._on_failed)
        self.legend = LayerLegend()
        self.legend.connect("rain-radar", weakly(self._on_to_radar))
        legend_box.append(self.legend)
        self.overlay_notes = OverlayNotes()
        self.overlay_notes.connect("remove", weakly(self._on_remove))
        legend_box.append(self.overlay_notes)
        for prop in ("default-width", "default-height", "maximized", "fullscreened"):
            window.connect(f"notify::{prop}", weakly(self.manager.resized))
        window.connect("map", weakly(self.manager.resized))

        # Thumb reach: at the end of the time bar, in the bottom bar.
        button = Gtk.Button(
            icon_name=LAYERS_ICON,
            tooltip_text="Map Layers",
            css_classes=["circular", "flat", "cirro-touch"],
            valign=Gtk.Align.CENTER,
            action_name="win.layers",
        )
        button.update_property([Gtk.AccessibleProperty.LABEL], ["Map Layers"])
        timebar.append(button)

        click = Gtk.GestureClick()
        click.connect("released", weakly(self._on_tap))
        simple_map.get_map().add_controller(click)
        self._on_changed(self.manager)
        self._on_overlays(self.manager)

    def close(self):
        """The window is closed for good."""
        self.manager.close()

    @property
    def radar(self):
        return self.manager.radar

    def _on_to_radar(self, _legend):
        self.manager.set_base(catalogue.RADAR)

    def _on_remove(self, _notes, layer_id):
        self.manager.set_overlay(layer_id, False)

    def present_picker(self):
        LayerPicker(self.manager).present(self._window)

    def show_layer(self, spec):
        """`id` or `id:variant`: as base layer, or switch an overlay on."""
        layer_id, _, variant = spec.partition(":")
        variant = int(variant) if variant.isdigit() else 0
        layer = catalogue.get(layer_id)
        if layer_id == catalogue.RADAR or (layer and layer.role == catalogue.BASE):
            self.manager.set_base(layer_id, variant)
        elif layer:
            self.manager.set_overlay(layer_id, True, variant)

    # Time bar

    def _on_changed(self, manager):
        self._radar_legend.set_visible(manager.radar)
        if manager.radar:
            self.legend.set_legend(None)
            entries, t0 = self._radar_timeline()
            if entries:
                self._timebar.set_frames(entries, t0)
            return
        steps, current = manager.steps()
        if steps:
            self._timebar.set_frames(steps, current, daily=manager.daily, now=demo.now())
        elif manager.base is not None and manager.base.timeless:
            self._timebar.set_timeless(manager.base.layer.note or "No time steps")
            manager.follow(None)
        else:
            self._set_layer_empty(manager)

    def set_active(self, active):
        """Whether the window can be seen."""
        self.manager.set_active(active)

    def catch_up(self):
        """The window was away for long: which step is "Now" follows the
        clock at once, new steps follow from the server."""
        if self.manager.radar:
            return
        self._on_changed(self.manager)
        self.manager.refresh_soon()

    def _set_layer_empty(self, manager):
        """A DWD base layer without time steps yet (or after a failed
        request) says so, not "Loading radar…" (issue #112)."""
        base = manager.base
        if base is None or manager.steps()[0] or base.timeless:
            return
        failed = base.failed or base.caps is not None
        self._timebar.set_timeless(LAYER_NO_DATA if failed else LAYER_LOADING)

    def selected(self, index, valid_time):
        """The time bar selected an entry."""
        if self.manager.radar:
            self.manager.follow(valid_time)
        else:
            self.manager.show(index)

    def ready(self, index):
        return self.manager.ready(index)

    def updated_text(self):
        """ "Updated 09:00" for the DWD base layer shown, "Updated Sat 21:00"
        when that is not today and "Updated Sat 7 Nov" for a daily one;
        "" while that is not known."""
        time_ = self.manager.updated
        if time_ is None:
            return ""
        return updated(time_, demo.now(), self.manager.daily)

    def _on_legend(self, manager, legend):
        manager.resized()  # the legend changes the map's height
        if manager.base is None:
            self.legend.set_legend(legend)
            return
        title = shown_title(manager.base.layer, manager.base_variant)
        self.legend.set_legend(legend, title, manager.base.variant.details)

    def _on_overlays(self, manager):
        """Overlays have no legend: name each one below it, with its model
        and a button that removes it."""
        self.overlay_notes.set_overlays(
            [
                (layer_id, shown_title(view.layer, view.variant_index), view.variant.details)
                for layer_id, view in manager.overlays.items()
            ]
        )
        # The lines change the map's height.
        manager.resized()

    # Failures and taps

    def _on_failed(self, manager, title):
        self._set_layer_empty(manager)
        if self._failed_toast is not None:
            return
        # Default timeout: an endless toast would block the queue.
        toast = Adw.Toast(title=LAYER_FAILED, button_label="_Retry")
        toast.connect("button-clicked", weakly(self._retry))
        toast.connect("dismissed", weakly(self._on_failed_dismissed))
        self._failed_toast = toast
        self._toasts.add_toast(toast)

    def _on_failed_dismissed(self, _toast):
        self._failed_toast = None

    def _retry(self, *_):
        self.manager.retry()
        self._set_layer_empty(self.manager)

    def _on_tap(self, gesture, n_press, x, y):
        if n_press != 1:
            return
        widget = gesture.get_widget()
        viewport = self._map.get_viewport()
        latitude, longitude = viewport.widget_coords_to_location(widget, x, y)
        self.manager.value_at(latitude, longitude, self._show_value)

    def _show_value(self, title, value):
        """The value first; the layer is named below the map already, so
        its name is only needed here with several layers on the map, or
        on a short window, which hides the legends."""
        named = len(self.manager.views()) == 1 and self._legend_box.get_visible()
        toast = Adw.Toast(timeout=4)
        toast_text.set_text(toast, value, "" if named else title)
        self._toasts.add_toast(toast)
