"""Legend of a DWD base layer below the map: the layer's name with the
way back to the rain radar next to it (issue #150), then a colour scale
with its lower bounds, or coloured classes with names
(cirro/layers/legend_data.py).
Data colours are fixed (docs/design.md allows them for data); the labels
use the theme."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GObject, Gtk, Pango  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro.layers.legend_data import thin  # noqa: E402

# A scale shows at most this many labels at 360 px.
LABELS = 8

_provider = None
_known = set()


def swatch_class(color):
    """CSS class with this background colour, defined once per colour."""
    global _provider
    name = "cirro-swatch-{:02x}{:02x}{:02x}".format(*color)
    if name not in _known:
        _known.add(name)
        if _provider is None:
            _provider = Gtk.CssProvider()
            Gtk.StyleContext.add_provider_for_display(
                Gdk.Display.get_default(), _provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        _provider.load_from_string(
            "\n".join(
                f".{n} {{ background-color: rgb({int(n[-6:-4], 16)}, {int(n[-4:-2], 16)}, "
                f"{int(n[-2:], 16)}); min-height: 10px; border-radius: 2px; }}"
                for n in sorted(_known)
            )
        )
    return name


def heading(title, details, button):
    """The layer and variant, the model behind it below in dim text, and
    `button` at the end. The title wraps and the details ellipsize, so
    the variant is never cut at 360 px. The two lines fit the button's
    44 px."""
    row = Gtk.Box(spacing=6)
    texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, hexpand=True)
    texts.append(Gtk.Label(label=title, xalign=0, wrap=True, css_classes=["caption-heading"]))
    if details:
        texts.append(
            Gtk.Label(
                label=details,
                xalign=0,
                ellipsize=Pango.EllipsizeMode.END,
                css_classes=["caption", "dimmed"],
            )
        )
    row.append(texts)
    row.append(button)
    return row


class LayerLegend(Gtk.Box):
    """`rain-radar` when the user wants the radar back."""

    __gsignals__ = {"rain-radar": (GObject.SignalFlags.RUN_FIRST, None, ())}

    def __init__(self):
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            margin_start=12,
            margin_end=12,
            margin_bottom=6,
            spacing=2,
        )
        self.set_visible(False)

    def set_legend(self, legend, title="", details=""):
        """`title` names the layer above the legend (also while there is
        no legend), `details` the model behind it."""
        while child := self.get_first_child():
            self.remove(child)
        self.set_visible(bool(legend or title))
        # Also while the legend loads: the heading is shown by then.
        self.update_property(
            [Gtk.AccessibleProperty.LABEL], [f"Legend of {title}" if title else "Legend"]
        )
        if title:
            self.append(heading(title, details, self._to_radar()))
        if legend is None:
            return
        if legend.kind == "scale":
            self._scale(legend)
        else:
            self._classes(legend)

    def _to_radar(self):
        button = Gtk.Button(
            label="Rain Radar",
            tooltip_text="Back to the Rain Radar",
            css_classes=["cirro-compact"],
            valign=Gtk.Align.CENTER,
        )
        button.connect("clicked", weakly(self._on_to_radar))
        return button

    def _on_to_radar(self, _button):
        self.emit("rain-radar")

    def _scale(self, legend):
        """Swatches in equal columns; each label spans the columns up to
        the next label, so long scales still fit 360 px."""
        row = Gtk.Box(spacing=6)
        grid = Gtk.Grid(column_homogeneous=True, column_spacing=2, row_spacing=2, hexpand=True)
        # About 40 caption characters fit next to each other at 360 px.
        longest = max(len(e.label) for e in legend.entries)
        labels = thin(legend.entries, max(2, min(LABELS, 40 // (longest + 1))))
        for column, entry in enumerate(legend.entries):
            grid.attach(Gtk.Box(css_classes=[swatch_class(entry.color)]), column, 0, 1, 1)
        starts = [i for i, label in enumerate(labels) if label] + [len(labels)]
        share = len(labels) / max(1, len(starts) - 1)
        for start, end in zip(starts, starts[1:], strict=False):
            # A label squeezed into fewer columns would widen them all.
            if end - start < share * 0.75:
                continue
            grid.attach(
                Gtk.Label(label=labels[start], xalign=0, css_classes=["caption", "numeric"]),
                start,
                1,
                end - start,
                1,
            )
        row.append(grid)
        if legend.unit:
            row.append(
                Gtk.Label(
                    label=legend.unit,
                    valign=Gtk.Align.END,
                    wrap=True,
                    max_width_chars=10,
                    css_classes=["caption", "dimmed"],
                )
            )
        self.append(row)

    def _classes(self, legend):
        flow = Gtk.FlowBox(
            selection_mode=Gtk.SelectionMode.NONE,
            max_children_per_line=4,
            min_children_per_line=2,
            column_spacing=12,
            row_spacing=2,
            homogeneous=False,
        )
        for entry in legend.entries:
            chip = Gtk.Box(spacing=4)
            chip.append(
                Gtk.Box(
                    css_classes=[swatch_class(entry.color), "cirro-legend-chip"],
                    valign=Gtk.Align.CENTER,
                )
            )
            chip.append(Gtk.Label(label=entry.label, xalign=0, css_classes=["caption"]))
            flow.append(chip)
        self.append(flow)
