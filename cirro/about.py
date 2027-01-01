"""The About dialog: version, links, what is new, and the central list of
references for the data and the bundled libraries (docs/data-sources.md,
licences and attribution; docs/dependencies.md)."""

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
from gi.repository import Adw, Gtk  # noqa: E402
from phosh_toolkit import feedback, release_notes  # noqa: E402

from cirro import APP_ID, NAME, REPO, REPO_URL, SUPPORT_URL, VERSION_LABEL  # noqa: E402


def present(window, metainfo):
    """Show the dialog on `window`; `metainfo`: the metainfo file of a
    run from the source tree."""
    dialog = Adw.AboutDialog(
        application_name=NAME,
        application_icon=APP_ID,
        version=VERSION_LABEL,
        developer_name="suitably",
        website=REPO_URL,
        issue_url=feedback.issue_url(REPO, VERSION_LABEL),
        license_type=Gtk.License.AGPL_3_0,
        comments="Rain radar with a 2-hour forecast. Not affiliated "
        "with the Deutscher Wetterdienst.",
    )
    # "What's New" from the metainfo, the same text GNOME Software shows.
    release_notes.add_to(dialog, APP_ID, metainfo)
    dialog.add_link("Support Development", SUPPORT_URL)
    dialog.add_legal_section(
        "Weather Data",
        "Based on data from Deutscher Wetterdienst, gridded data reproduced graphically",
        Gtk.License.CUSTOM,
        "Radar composites reprojected and coloured by Weather Radar "
        "(Cirro). Licensed "
        "under <a href='https://creativecommons.org/licenses/by/4.0/'>"
        "CC BY 4.0</a>.",
    )
    dialog.add_legal_section(
        "Radar for Denmark",
        "Based on data from DMI (Danmarks Meteorologiske Institut)",
        Gtk.License.CUSTOM,
        "Reflectivity composites converted to rain rates, reprojected "
        "and coloured by Weather Radar (Cirro). Licensed under "
        "<a href='https://creativecommons.org/licenses/by/4.0/'>"
        "CC BY 4.0</a>.",
    )
    dialog.add_legal_section(
        "Map Layers",
        "Based on data from Deutscher Wetterdienst",
        Gtk.License.CUSTOM,
        "Weather maps from the Deutscher Wetterdienst's map service, "
        "shown unchanged, under "
        "<a href='https://creativecommons.org/licenses/by/4.0/'>"
        "CC BY 4.0</a>. Warning, pollen and health weather areas: "
        "© GeoBasis-DE / BKG. Satellite images and lightning from "
        "satellite: © EUMETSAT.",
    )
    dialog.add_legal_section(
        "Map Data",
        "© OpenStreetMap contributors",
        Gtk.License.CUSTOM,
        "Available under the <a href='https://www.openstreetmap.org/"
        "copyright'>Open Database License</a>. Place names and search "
        "by Nominatim.",
    )
    # Bundled libraries (docs/dependencies.md); full licence texts are
    # in /app/share/licenses/de.nexumia.Cirro/.
    for name, holder, license_type, text in (
        ("libshumate", "© The libshumate authors", Gtk.License.LGPL_2_1, None),
        (
            "protobuf-c",
            "© Dave Benson and the protobuf-c authors",
            Gtk.License.CUSTOM,
            "BSD-2-Clause",
        ),
        (
            "NumPy",
            "© NumPy Developers",
            Gtk.License.CUSTOM,
            "BSD-3-Clause; includes code under 0BSD, MIT, Zlib and CC0-1.0.",
        ),
        ("h5py", "© Andrew Collette and contributors", Gtk.License.CUSTOM, "BSD-3-Clause"),
        ("HDF5", "© The HDF Group", Gtk.License.CUSTOM, "BSD-3-Clause"),
    ):
        dialog.add_legal_section(name, holder, license_type, text)
    dialog.present(window)
