"""The layer picker (issue #60): one base layer (radio buttons, the
radar first) and any overlays (switches), grouped as in the catalogue.
A layer with variants is a combo row; choosing a variant also chooses
the layer. The chosen variant is the first part of the subtitle, which
wraps: next to the title it was cut to "…" at 360 px (issue #92).
Changes apply at once; there is nothing to confirm."""

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, GLib, Gtk  # noqa: E402

from cirro.layers import catalogue  # noqa: E402


def subtitle(layer, variant=None):
    """The chosen variant, then the layer's note. The switch says that a
    row is an overlay; the model is next to the legend."""
    label = layer.variant(variant).label if layer.variants and variant is not None else ""
    return GLib.markup_escape_text(" · ".join(part for part in (label, layer.note) if part))


def _variant_row(layer, selected):
    row = Adw.ComboRow(
        title=layer.title,
        use_subtitle=True,  # no value next to the title
        model=Gtk.StringList.new([v.label for v in layer.variants]),
        selected=selected,
    )

    def update(*_):
        text = subtitle(layer, row.get_selected())
        if row.get_subtitle() != text:
            row.set_subtitle(text)

    # libadwaita writes the variant alone into the subtitle, before
    # notify::selected up to 1.5 and after it in later versions: put the
    # note back whenever it does. Connected first: the row has the new
    # subtitle when the choice applies.
    row.connect("notify::selected", update)
    row.connect("notify::subtitle", update)
    update()
    return row


class LayerPicker(Adw.Dialog):
    def __init__(self, manager):
        super().__init__(title="Map Layers", content_width=440, content_height=640)
        self._manager = manager
        self._radios = {}
        self._group = None
        page = Adw.PreferencesPage()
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

    # Base layers

    def _base_row(self, layer):
        layer_id = layer.id if layer else catalogue.RADAR
        current = self._manager.base_id == layer_id
        radio = Gtk.CheckButton(active=current, valign=Gtk.Align.CENTER, group=self._group)
        self._group = self._group or radio
        self._radios[layer_id] = radio
        if layer is None:
            row = Adw.ActionRow(
                title="Rain Radar",
                subtitle="Measured and forecast, next 2 hours, Germany",
                activatable_widget=radio,
            )
        elif layer.variants:
            row = _variant_row(layer, self._manager.base_variant if current else 0)
            row.connect(
                "notify::selected",
                lambda r, _p, chosen=layer: self._choose_base(chosen.id, r.get_selected()),
            )
        else:
            row = Adw.ActionRow(
                title=layer.title, subtitle=subtitle(layer), activatable_widget=radio
            )
        row.add_prefix(radio)

        def toggled(button):
            if button.get_active() and self._manager.base_id != layer_id:
                variant = row.get_selected() if isinstance(row, Adw.ComboRow) else 0
                self._manager.set_base(layer_id, variant)

        radio.connect("toggled", toggled)
        return row

    def _choose_base(self, layer_id, variant):
        if self._manager.base_id == layer_id and self._manager.base_variant == variant:
            return
        self._manager.set_base(layer_id, variant)
        self._radios[layer_id].set_active(True)

    # Overlays

    def _overlay_row(self, layer):
        view = self._manager.overlays.get(layer.id)
        switch = Gtk.Switch(active=view is not None, valign=Gtk.Align.CENTER)
        switch.update_property([Gtk.AccessibleProperty.LABEL], [layer.title])
        if layer.variants:
            row = _variant_row(layer, view.variant_index if view else 0)
            row.add_suffix(switch)

            def chosen(r, _param):
                if switch.get_active():
                    self._manager.set_overlay(layer.id, True, r.get_selected())
                else:
                    switch.set_active(True)  # adds it with this variant

            row.connect("notify::selected", chosen)
        else:
            row = Adw.ActionRow(
                title=layer.title, subtitle=subtitle(layer), activatable_widget=switch
            )
            row.add_suffix(switch)

        def switched(button, _param):
            active = button.get_active()
            if active == (layer.id in self._manager.overlays):
                return
            variant = row.get_selected() if isinstance(row, Adw.ComboRow) else 0
            self._manager.set_overlay(layer.id, active, variant)

        switch.connect("notify::active", switched)
        return row
