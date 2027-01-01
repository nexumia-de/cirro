"""The text shown for a tap on the map: the layer's value at that point,
from GetFeatureInfo features (docs/map-layers.md). What the text says for
each kind of value is in value_kinds.py."""

from cirro import wind

compass = wind.compass


def describe(value, features):
    """Text for `features` read as `value` (catalogue.Value), or None."""
    if value is None:
        return None
    return value.describe(features)


def station_text(value, stations, latitude, longitude, within_km=30):
    """Text of the nearest station within `within_km` (station layers),
    or None."""
    from cirro.geoserver.wfs import nearest

    station, _ = nearest(stations, latitude, longitude, within_km)
    if station is None:
        return None
    return f"{value.describe_station(station)}, {station.name}"
