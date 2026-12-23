"""The layer picker (issue #60): what is shown now (shown_now.py), then
one base layer (radio buttons, the radar first) and any overlays
(switches), grouped as in the catalogue. A tap on a row uses its radio
button or switch; a layer with variants has a button for them
(variant_row.py), and choosing a variant also chooses the layer. Changes
apply at once; there is nothing to confirm."""

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro.layers import catalogue  # noqa: E402
from cirro.layers.overlay_row import OverlayRow  # noqa: E402
from cirro.layers.shown_now import RADAR_SUBTITLE, RADAR_TITLE, ShownNow  # noqa: E402
from cirro.layers.variant_row import VariantRow, subtitle  # noqa: E402


class LayerPicker(Adw.Dialog):
    def __init__(self, manager):
        super().__init__(title="Map Layers", content_width=440, content_height=640)
        self._manager = manager
        self._radios = {}
        self._base_rows = {}
        self._overlay_rows = []
        self._group = None
        page = Adw.PreferencesPage()
        self._shown = ShownNow(manager, self._choose_base, self._sync)
        page.add(self._shown)
        for name in catalogue.GROUPS:
            group = Adw.PreferencesGroup(title=name)
            if name == "Precipitation":
                group.add(self._base_row(None))
            for layer in catalogue.in_group(name):
                group.add(
                    self._base_row(layer)
                    if layer.role == catalogue.BASE
                    else self._overlay_row(layer)
                )
            page.add(group)
        view = Adw.ToolbarView(content=page)
        view.add_top_bar(Adw.HeaderBar())
        self.set_child(view)

    # What is shown is in two places: both follow the map.

    def _sync(self):
        """After a change in *Shown Now*."""
        self._radios[self._manager.base_id].set_active(True)
        base = self._base_rows[self._manager.base_id]
        if isinstance(base, VariantRow):
            base.select(self._manager.base_variant)
        for row in self._overlay_rows:
            row.sync()
        self._shown.update()

    def _changed_in_list(self):
        """*Shown Now* above the list grows or shrinks: scroll by as much,
        so the row under the finger stays there."""
        before = self._shown_height()
        self._sync()
        moved = self._shown_height() - before
        scroller = self._shown.get_ancestor(Gtk.ScrolledWindow)
        if not moved or scroller is None:
            return
        place = scroller.get_vadjustment()
        # The new height is only allocated with the next frame.
        place.configure(
            place.get_value() + moved,
            place.get_lower(),
            place.get_upper() + moved,
            place.get_step_increment(),
            place.get_page_increment(),
            place.get_page_size(),
        )

    def _shown_height(self):
        width = self._shown.get_width()
        return self._shown.measure(Gtk.Orientation.VERTICAL, width)[1] if width else 0

    # Base layers

    def _base_row(self, layer):
        layer_id = layer.id if layer else catalogue.RADAR
        current = self._manager.base_id == layer_id
        radio = Gtk.CheckButton(active=current, valign=Gtk.Align.CENTER, group=self._group)
        self._group = self._group or radio
        self._radios[layer_id] = radio
        if layer is None:
            row = Adw.ActionRow(
                title=RADAR_TITLE, subtitle=RADAR_SUBTITLE, activatable_widget=radio
            )
        elif layer.variants:
            row = VariantRow(layer, self._manager.base_variant if current else 0, radio)
            row.connect(
                "chosen",
                lambda _r, variant: self._choose_base(layer_id, variant, self._changed_in_list),
            )
        else:
            row = Adw.ActionRow(
                title=layer.title, subtitle=subtitle(layer), activatable_widget=radio
            )
        row.add_prefix(radio)
        self._base_rows[layer_id] = row
        radio.connect("toggled", weakly(self._on_toggled), layer_id)
        return row

    def _on_toggled(self, radio, layer_id):
        if radio.get_active() and self._manager.base_id != layer_id:
            row = self._base_rows[layer_id]
            variant = row.selected if isinstance(row, VariantRow) else 0
            self._manager.set_base(layer_id, variant)
            self._changed_in_list()

    def _choose_base(self, layer_id, variant, changed=None):
        if self._manager.base_id == layer_id and self._manager.base_variant == variant:
            return
        self._manager.set_base(layer_id, variant)
        (changed or self._sync)()

    # Overlays

    def _overlay_row(self, layer):
        row = OverlayRow(self._manager, layer, self._changed_in_list)
        self._overlay_rows.append(row)
        return row.widget
