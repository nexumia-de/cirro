"""Toasts on the page that is in front (issue #86).

The map page and the list of places each have their own toast overlay:
on the phone only one of the two pages is visible, and a toast on the
hidden page, such as the Undo after deleting a place, is never seen.
"""

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, GLib, Gtk, Pango  # noqa: E402

# Width of a toast's text at 360 px and the normal text size: next to its
# close button, and next to an action button as well.
CHARS, CHARS_WITH_BUTTON = 26, 15
# More lines than any of the texts needs, up to Large Text.
LINES = 6


def _chars_beside_button() -> int:
    """Fewer with larger text, which widens the button too: libadwaita 1.10
    gives the text all it asks for and cuts off the button's label instead
    (issue #220); 1.5 narrowed the text."""
    # In 1024ths of a dot per inch; 96 is the normal text size.
    scale = Gtk.Settings.get_default().props.gtk_xft_dpi / (96 * 1024)
    return int(CHARS_WITH_BUTTON / max(scale, 1))


def set_text(toast: Adw.Toast, text: str, detail: str = ""):
    """`text` and below it, smaller, `detail`, both wrapped. A toast's own
    title is one line, cut off at 360 px (issues #147, #151). Set the
    toast's button before: it leaves the text less room."""
    markup = GLib.markup_escape_text(text)
    if detail:
        markup += f"\n<small>{GLib.markup_escape_text(detail)}</small>"
    # A label asks for the width of its whole text unless that is limited.
    # Without `ellipsize` a wrapping label also insists on the width its
    # line count needs, and with a wide font or Large Text the button is
    # cut off instead; the text itself still wraps.
    toast.set_custom_title(
        Gtk.Label(
            label=markup,
            use_markup=True,
            xalign=0,
            max_width_chars=_chars_beside_button() if toast.get_button_label() else CHARS,
            wrap=True,
            wrap_mode=Pango.WrapMode.WORD_CHAR,
            ellipsize=Pango.EllipsizeMode.END,
            lines=LINES,
            css_classes=["heading"],
        )
    )


class PageToasts:
    """Sends a toast to the list's overlay while the list covers the map,
    and to the map's overlay otherwise, where it stays clear of the list
    and of the bar below the map.

    The overlay is chosen when the toast is added; a toast does not move
    when the page changes. The map layers' toasts go to the map's overlay
    directly."""

    def __init__(
        self,
        split: Adw.NavigationSplitView,
        map_overlay: Adw.ToastOverlay,
        list_overlay: Adw.ToastOverlay,
    ):
        self._split = split
        self._map = map_overlay
        self._list = list_overlay

    def overlay(self) -> Adw.ToastOverlay:
        covered = self._split.get_collapsed() and not self._split.get_show_content()
        return self._list if covered else self._map

    def add_toast(self, toast: Adw.Toast):
        self.overlay().add_toast(toast)
