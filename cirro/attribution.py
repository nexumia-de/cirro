"""The source note on the map, next to the data (docs/data-sources.md,
licences and attribution): one owner composes it from the radar's
provider and the credits of the DWD map layers shown. No GTK."""

# The base map's credit, first in the note. libshumate would show its own
# on separate lines, "Map Data ODBL OpenStreetMap Contributors, Map
# Imagery CC-BY-SA 2.0 OpenStreetMap": longer, and out of date. One text
# wraps into fewer lines, and a low map has room for few (issue #215).
OSM = "© OpenStreetMap contributors"
DWD = "Based on data from Deutscher Wetterdienst"
DMI = "Radar: DMI, converted to rain rates (CC BY 4.0)"


def text(provider, layers, credits):
    """The note for the radar of `provider` ("dwd" or "dmi") and, with
    `layers`, DWD map layers on the map, whose extra `credits` follow."""
    parts = [OSM]
    if provider == "dmi":
        parts.append(DMI)
    if provider != "dmi" or layers:
        parts.append(DWD)
        parts.extend(credit for credit in credits if credit not in parts)
    return " · ".join(parts)


class MapAttribution:
    """Writes the note into the map's licence widget. The window reports
    the radar's provider, the layer manager its layers."""

    def __init__(self, license_):
        self._license = license_
        self._provider = "dwd"
        self._layers = False
        self._credits: tuple[str, ...] = ()
        self._update()

    def set_provider(self, provider):
        self._provider = provider
        self._update()

    def set_layers(self, layers, credits=()):
        """`layers`: DWD map layers are shown; `credits`: theirs."""
        self._layers = bool(layers)
        self._credits = tuple(credits)
        self._update()

    def _update(self):
        self._license.set_extra_text(text(self._provider, self._layers, self._credits))
