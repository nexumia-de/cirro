"""The overlays shown, one line each below the legend (issue #104): the
layer and variant, then the model behind it. Overlays have no legend of
their own, so the model would be shown nowhere else."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402

from cirro.layers.legend import heading  # noqa: E402


class OverlayNotes(Gtk.Box):
    def __init__(self):
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            margin_start=12,
            margin_end=12,
            margin_top=2,
            margin_bottom=2,
            spacing=2,
        )
        self.set_visible(False)

    def set_overlays(self, shown):
        """`shown`: (title, details) of each overlay on the map."""
        while child := self.get_first_child():
            self.remove(child)
        for title, details in shown:
            self.append(heading(title, details))
        self.set_visible(bool(shown))
        self.update_property(
            [Gtk.AccessibleProperty.LABEL],
            ["Overlays: " + ", ".join(title for title, _ in shown) if shown else "Overlays"],
        )
