"""A layer picker row with an overlay's switch. The picker shows an
overlay that is on twice, in its own group and in *Shown Now*
(shown_now.py); `sync()` keeps the two alike."""

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro.layers.variant_row import VariantRow, subtitle  # noqa: E402


class OverlayRow:
    """`widget` is the row. `changed()` is called after the user switched
    the overlay on or off or chose another variant. Whoever makes one
    keeps it: its switch does not."""

    def __init__(self, manager, layer, changed):
        self._manager = manager
        self._layer = layer
        self._changed = changed
        view = manager.overlays.get(layer.id)
        self._switch = Gtk.Switch(active=view is not None, valign=Gtk.Align.CENTER)
        self._switch.update_property([Gtk.AccessibleProperty.LABEL], [layer.title])
        if layer.variants:
            self.widget = VariantRow(layer, view.variant_index if view else 0, self._switch)
            self.widget.connect("chosen", self._on_chosen)
        else:
            self.widget = Adw.ActionRow(
                title=layer.title, subtitle=subtitle(layer), activatable_widget=self._switch
            )
        self.widget.add_suffix(self._switch)
        self._switch.connect("notify::active", weakly(self._on_switched))

    def sync(self):
        """Show what the map shows. An overlay that is off keeps its
        row's variant."""
        view = self._manager.overlays.get(self._layer.id)
        if view is not None and self._layer.variants:
            self.widget.select(view.variant_index)
        self._switch.set_active(view is not None)

    def _on_chosen(self, _row, variant):
        shown = self._manager.overlays.get(self._layer.id)
        if shown is None:
            self._switch.set_active(True)  # adds it with this variant
        elif shown.variant_index != variant:
            self._manager.set_overlay(self._layer.id, True, variant)
            self._changed()

    def _on_switched(self, switch, _param):
        active = switch.get_active()
        if active == (self._layer.id in self._manager.overlays):
            return
        variant = self.widget.selected if self._layer.variants else 0
        self._manager.set_overlay(self._layer.id, active, variant)
        self._changed()
