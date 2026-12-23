"""A layer picker row with variants (issue #145): the row itself belongs
to the layer, as in rows without variants; the button at its end opens
the list of variants. Not an `AdwComboRow`: there the whole row opens the
list, and choosing the ticked variant is not reported."""

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, GLib, GObject, Gtk, Pango  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

# The list of variants scrolls beyond this height.
LIST_HEIGHT = 320


def subtitle(layer, variant=None):
    """The chosen variant, then the layer's note. The switch says that a
    row is an overlay; the model is next to the legend."""
    label = layer.variant(variant).label if layer.variants and variant is not None else ""
    return GLib.markup_escape_text(" · ".join(part for part in (label, layer.note) if part))


class VariantRow(Adw.ActionRow):
    """`chosen` with the index each time the user picks a variant, also
    the one already ticked."""

    __gsignals__ = {"chosen": (GObject.SignalFlags.RUN_FIRST, None, (int,))}

    def __init__(self, layer, selected, toggle=None):
        """`toggle`: the radio button or switch a tap on the row uses, if
        it has one."""
        super().__init__(title=layer.title, activatable_widget=toggle)
        self._layer = layer
        self._ticks = []
        self.variants = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        for variant in layer.variants:
            self.variants.append(self._variant(variant.label))
        self.variants.connect("row-activated", weakly(self._on_activated))
        self._popover = Gtk.Popover(
            css_classes=["menu"],
            child=Gtk.ScrolledWindow(
                child=self.variants,
                hscrollbar_policy=Gtk.PolicyType.NEVER,
                propagate_natural_height=True,
                propagate_natural_width=True,
                max_content_height=LIST_HEIGHT,
            ),
        )
        button = Gtk.MenuButton(
            icon_name="pan-down-symbolic",
            tooltip_text="Choose Variant",
            css_classes=["flat", "cirro-variants"],
            valign=Gtk.Align.CENTER,
            popover=self._popover,
        )
        button.update_property([Gtk.AccessibleProperty.LABEL], [f"Choose Variant of {layer.title}"])
        self.add_suffix(button)
        self.select(selected)
        self._popover.connect("map", weakly(self._on_opened))

    def _variant(self, label):
        box = Gtk.Box(spacing=12)
        box.append(
            Gtk.Label(label=label, xalign=0, hexpand=True, wrap=True, wrap_mode=Pango.WrapMode.WORD)
        )
        tick = Gtk.Image(icon_name="object-select-symbolic")
        self._ticks.append(tick)
        box.append(tick)
        return Gtk.ListBoxRow(child=box, css_classes=["cirro-variant"])

    def select(self, index):
        """Tick a variant without telling it was chosen."""
        # A saved index can be past the end after a variant was removed.
        index = min(max(index, 0), len(self._ticks) - 1)
        self.selected = index
        self.set_subtitle(subtitle(self._layer, index))
        for i, tick in enumerate(self._ticks):
            # Opacity keeps the width of the list when the tick moves.
            tick.set_opacity(1 if i == index else 0)
            row = self.variants.get_row_at_index(i)
            row.update_state([Gtk.AccessibleState.SELECTED], [int(i == index)])

    def _on_opened(self, _popover):
        """Focus the ticked variant, which also scrolls to it."""
        self.variants.get_row_at_index(self.selected).grab_focus()

    def _on_activated(self, _list, row):
        self.select(row.get_index())
        self._popover.popdown()
        self.emit("chosen", self.selected)
