"""Toasts on the page that is in front (issue #86).

The map page and the list of places each have their own toast overlay:
on the phone only one of the two pages is visible, and a toast on the
hidden page, such as the Undo after deleting a place, is never seen.
"""

import gi

gi.require_version("Adw", "1")
from gi.repository import Adw  # noqa: E402


class PageToasts:
    """Sends a toast to the list's overlay while the list covers the map,
    and to the map's overlay otherwise, where it stays clear of the list
    and of the bar below the map.

    The overlay is chosen when the toast is added; a toast does not move
    when the page changes. Toasts about the map's data that do not time
    out (radar and map layer failures) go to the map's overlay directly."""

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
