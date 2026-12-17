"""Place search dialog (issue #132)."""

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk  # noqa: E402

from cirro.search import SearchDialog  # noqa: E402


def test_loading_uses_the_toolkit_spinner():
    Adw.init()
    spinner = SearchDialog()._spinner
    expected = Adw.Spinner if hasattr(Adw, "Spinner") else Gtk.Spinner
    assert isinstance(spinner, expected)
    assert spinner.get_halign() == Gtk.Align.CENTER
