"""The app's own icons, found the way the app finds them when it runs
from the source tree (docs/dev-environment.md, icons)."""

from pathlib import Path

import gi
import pytest

gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Gtk", "4.0")
from gi.repository import GdkPixbuf, Gtk  # noqa: E402

from cirro.layers.control import LAYERS_ICON  # noqa: E402

ICONS = Path(__file__).parent.parent / "data" / "icons"
SYMBOLIC = ICONS / "hicolor" / "symbolic" / "apps"


def lookup(name):
    Gtk.init()
    # A theme of its own with the checkout's folder first: in the Flatpak's
    # runtime the installed app's icons in /app come before added folders.
    theme = Gtk.IconTheme()
    theme.set_search_path([str(ICONS), *theme.get_search_path()])
    return theme.lookup_icon(name, None, 16, 1, Gtk.TextDirection.LTR, 0)


def loads_svg():
    return any(fmt.get_name() == "svg" for fmt in GdkPixbuf.Pixbuf.get_formats())


def test_layers_icon_is_recoloured():
    # Without the SVG loader (Ubuntu: librsvg2-common, installed in the CI
    # test job) GTK finds no SVG icon at all; the layout test below still
    # runs there.
    if not loads_svg():
        pytest.skip("no SVG loader for GdkPixbuf (librsvg2-common)")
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
