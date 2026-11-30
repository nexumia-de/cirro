"""The banner above the map, inside the page's content (issue #99).

As a top bar of the `AdwToolbarView` the banner got the height of one
row; at 360 px its title and button take two rows, so it lay over the
top of the map and half of the zoom-in button. In a box the banner is
measured for the width it gets and the map takes the height that is
left (docs/radar-architecture.md, "Refresh cycle").
"""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gtk  # noqa: E402


def banner_box(banner: Gtk.Widget, content: Gtk.Widget) -> Gtk.Widget:
    """`banner` above `content`, which gets the remaining height."""
    content.set_vexpand(True)
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    box.append(banner)
    box.append(content)
    return box
