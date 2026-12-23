"""The overlays shown, one line each below the legend (issue #104): the
layer and variant, then the model behind it. Overlays have no legend of
their own, so the model would be shown nowhere else. The button at the
end of a line takes the overlay off the map (issue #150)."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GObject, Gtk  # noqa: E402

from cirro.layers.legend import heading  # noqa: E402


class OverlayNotes(Gtk.Box):
    """`remove` with the overlay's id when its button was tapped."""

    __gsignals__ = {"remove": (GObject.SignalFlags.RUN_FIRST, None, (str,))}

    def __init__(self):
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            margin_start=12,
            margin_end=12,
            margin_bottom=2,
        )
        self.set_visible(False)

    def set_overlays(self, shown):
        """`shown`: (id, title, details) of each overlay on the map."""
        while child := self.get_first_child():
            self.remove(child)
        for layer_id, title, details in shown:
            self.append(heading(title, details, self._remover(layer_id, title)))
        self.set_visible(bool(shown))
        self.update_property(
            [Gtk.AccessibleProperty.LABEL],
            ["Overlays: " + ", ".join(title for _, title, _ in shown) if shown else "Overlays"],
        )

    def _remover(self, layer_id, title):
        button = Gtk.Button(
            icon_name="window-close-symbolic",
            tooltip_text="Remove from Map",
            css_classes=["circular", "flat", "cirro-touch"],
            valign=Gtk.Align.CENTER,
        )
        button.update_property([Gtk.AccessibleProperty.LABEL], [f"Remove {title} from Map"])
        button.connect("clicked", lambda *_: self.emit("remove", layer_id))
        return button
