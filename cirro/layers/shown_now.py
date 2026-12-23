"""The first group of the layer picker (issue #150): the base layer and
every overlay that is on, so nothing has to be searched in the list
below to change it or turn it off."""

import gi

gi.require_version("Adw", "1")
from gi.repository import Adw  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro.layers import catalogue  # noqa: E402
from cirro.layers.overlay_row import OverlayRow  # noqa: E402
from cirro.layers.variant_row import VariantRow, subtitle  # noqa: E402

RADAR_TITLE = "Rain Radar"
RADAR_SUBTITLE = "Measured and forecast, next 2 hours, Germany"


class ShownNow(Adw.PreferencesGroup):
    """The base layer has no radio button here: it can only be replaced,
    by choosing another one in the list."""

    def __init__(self, manager, choose_base, changed):
        """`choose_base(layer_id, variant)` and `changed()`: the user
        chose here."""
        super().__init__(title="Shown Now")
        self._manager = manager
        self._choose_base = choose_base
        self._changed = changed
        self._base_id = None
        self._base = None
        self._overlays = {}  # id → OverlayRow, in the order shown
        self.update()

    def update(self):
        """Show what the map shows. Rows that stay are kept, with their
        focus and their open list."""
        manager = self._manager
        wanted = [
            layer
            for group in catalogue.GROUPS
            for layer in catalogue.in_group(group)
            if layer.id in manager.overlays
        ]
        same_base = self._base_id == manager.base_id
        added = [layer for layer in wanted if layer.id not in self._overlays]
        gone = self._overlays.keys() - {layer.id for layer in wanted}
        # A group only appends: put all rows in again for a new one.
        refill = bool(added) or not same_base
        for layer_id in list(self._overlays) if refill else gone:
            self.remove(self._overlays[layer_id].widget)
        if not same_base:
            if self._base is not None:
                self.remove(self._base)
            self._base_id = manager.base_id
            self._base = self._base_row(catalogue.get(manager.base_id))
            self.add(self._base)
        elif isinstance(self._base, VariantRow):
            self._base.select(manager.base_variant)
        rows = {}
        for layer in wanted:
            row = self._overlays.get(layer.id) or OverlayRow(manager, layer, self._changed)
            row.sync()
            rows[layer.id] = row
            if refill:
                self.add(row.widget)
        self._overlays = rows

    def _base_row(self, layer):
        if layer is None:
            return Adw.ActionRow(title=RADAR_TITLE, subtitle=RADAR_SUBTITLE)
        if not layer.variants:
            return Adw.ActionRow(title=layer.title, subtitle=subtitle(layer))
        row = VariantRow(layer, self._manager.base_variant)
        row.connect("chosen", weakly(self._on_chosen))
        return row

    def _on_chosen(self, _row, variant):
        self._choose_base(self._base_id, variant)
