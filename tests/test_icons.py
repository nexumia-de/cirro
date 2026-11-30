"""The app's own icons, found the way the app finds them when it runs
from the source tree (docs/dev-environment.md, icons)."""

from pathlib import Path

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gtk  # noqa: E402

from cirro.layers.control import LAYERS_ICON  # noqa: E402

ICONS = Path(__file__).parent.parent / "data" / "icons"
SYMBOLIC = ICONS / "hicolor" / "symbolic" / "apps"


def lookup(name):
    Gtk.init()
    theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
    theme.add_search_path(str(ICONS))
    return theme.lookup_icon(name, None, 16, 1, Gtk.TextDirection.LTR, 0)


def test_layers_icon_is_recoloured():
    # GTK draws an icon in the text colour only when it knows it as
    # symbolic; otherwise the file's own dark fill stays, which is
    # invisible in dark style (issue #101).
    icon = lookup(LAYERS_ICON)
    assert icon.is_symbolic()
    assert Path(icon.get_file().get_path()) == SYMBOLIC / f"{LAYERS_ICON}.svg"


def test_symbolic_icons_are_in_the_symbolic_folder():
    found = sorted(path.relative_to(ICONS) for path in ICONS.rglob("*-symbolic.svg"))
    assert found
    assert all(path.parent == SYMBOLIC.relative_to(ICONS) for path in found)
