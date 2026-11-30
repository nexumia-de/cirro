from gi.repository import Gtk

from cirro.colors import SCALE


def _number(value):
    return f"{value:g}"


class Legend(Gtk.Box):
    """Colour scale of the radar overlay: one swatch per class, labelled
    with its lower bound in mm/h. Fits 360 px. The swatch colours are in
    style.css (`.cirro-radar-swatch-N`), opaque in both styles."""

    def __init__(self):
        super().__init__(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=6,
            margin_start=12,
            margin_end=12,
            margin_top=6,
            margin_bottom=6,
        )
        scale = Gtk.Box(spacing=2, homogeneous=True, hexpand=True)
        for i, (bound, _) in enumerate(SCALE):
            cell = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            cell.append(Gtk.Box(css_classes=["cirro-radar-swatch", f"cirro-radar-swatch-{i}"]))
            cell.append(
                Gtk.Label(label=_number(bound), xalign=0, css_classes=["caption", "numeric"])
            )
            scale.append(cell)
        self.append(scale)
        self.append(
            Gtk.Label(label="mm/h", valign=Gtk.Align.END, css_classes=["caption", "dim-label"])
        )
        self.update_property(
            [Gtk.AccessibleProperty.LABEL], ["Rain rate legend in millimetres per hour"]
        )
