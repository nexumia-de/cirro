"""The overlays shown, one line each below the legend (issue #104): the
layer and variant, then the model behind it. Overlays have no legend of
their own, so the model would be shown nowhere else. The button at the
end of a line takes the overlay off the map (issue #150). More than two
lines scroll: at 44 px each they would push the bottom bar off a phone's
screen."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GObject, Gtk  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro.layers.legend import heading  # noqa: E402

LINE_HEIGHT = 44
# The half line shows that there is more to scroll to.
MAX_HEIGHT = LINE_HEIGHT * 5 // 2


class OverlayNotes(Gtk.ScrolledWindow):
    """`remove` with the overlay's id when its button was tapped."""

    __gsignals__ = {"remove": (GObject.SignalFlags.RUN_FIRST, None, (str,))}

    def __init__(self):
        self._lines = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL,
            margin_start=12,
            margin_end=12,
            margin_bottom=2,
        )
        super().__init__(
            child=self._lines,
            hscrollbar_policy=Gtk.PolicyType.NEVER,
            propagate_natural_height=True,
            min_content_height=LINE_HEIGHT,
            max_content_height=MAX_HEIGHT,
            visible=False,
        )
        self._rows = {}  # (id, title, details) → line

    def set_overlays(self, shown):
        """`shown`: (id, title, details) of each overlay on the map. Lines
        that stay are kept, so the list does not scroll back to its start
        when one is removed."""
        for line in self._rows.keys() - set(shown):
            row = self._rows.pop(line)
            self._pass_focus_on(row)
            self._lines.remove(row)
        last = None
        for line in shown:
            row = self._rows.get(line)
            if row is None:
                layer_id, title, details = line
                row = self._rows[line] = heading(title, details, self._remover(layer_id, title))
                self._lines.append(row)
            self._lines.reorder_child_after(row, last)
            last = row
        self.set_visible(bool(shown))
        self.update_property(
            [Gtk.AccessibleProperty.LABEL],
            ["Overlays: " + ", ".join(title for _, title, _ in shown) if shown else "Overlays"],
        )

    def _pass_focus_on(self, row):
        """From a line about to go to its neighbour, without scrolling:
        GTK would focus the first line and scroll there."""
        neighbour = row.get_next_sibling() or row.get_prev_sibling()
        if row.get_focus_child() is None or neighbour is None:
            return
        viewport = self.get_child()
        viewport.set_scroll_to_focus(False)
        neighbour.child_focus(Gtk.DirectionType.TAB_FORWARD)
        viewport.set_scroll_to_focus(True)

    def _remover(self, layer_id, title):
        button = Gtk.Button(
            icon_name="window-close-symbolic",
            tooltip_text="Remove from Map",
            css_classes=["circular", "flat", "cirro-touch"],
            valign=Gtk.Align.CENTER,
        )
        button.update_property([Gtk.AccessibleProperty.LABEL], [f"Remove {title} from Map"])
        button.connect("clicked", weakly(self._on_remove), layer_id)
        return button

    def _on_remove(self, _button, layer_id):
        self.emit("remove", layer_id)
