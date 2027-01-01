"""The kinds of layer values (issue #212): what a station shows for each,
and that a wrong kind cannot get into the catalogue."""

import pytest

from cirro.geoserver.wfs import Station
from cirro.layers import catalogue
from cirro.layers.value_kinds import KINDS, Value


def station(value, direction=None):
    return Station("Leipzig", 51.3, 12.4, value, direction)


def test_an_unknown_kind_is_refused_when_the_catalogue_is_built():
    with pytest.raises(ValueError, match="unknown value kind 'presure'"):
        Value("presure", "hPa")


def test_every_kind_is_used_by_a_layer():
    assert {layer.value.kind for layer in catalogue.LAYERS if layer.value} == set(KINDS)


def test_every_station_layer_has_a_value_to_draw():
    stations = [layer for layer in catalogue.LAYERS if layer.source == "wfs"]
    assert stations and all(layer.value for layer in stations)


def test_a_number_is_drawn_with_its_unit_and_without_an_arrow():
    assert catalogue.TEMPERATURE.label(station(7.4)) == "7°C"
    assert catalogue.MM.label(station(1.25)) == "1.2mm"
    assert catalogue.TEMPERATURE.arrow(station(7.4, 90)) is None


@pytest.mark.parametrize(
    "speed, direction, label, arrow",
    [
        (7.0, 22.0, "4", 22.0),
        (7.0, 0.0, "4", 0.0),  # from the north, not "no direction"
        (7.0, None, "4", None),
        (0.1, 90.0, "0", None),  # calm
    ],
)
def test_wind_is_drawn_as_its_force_with_an_arrow(speed, direction, label, arrow):
    wind = Value("wind")
    assert wind.label(station(speed, direction)) == label
    assert wind.arrow(station(speed, direction)) == arrow


def test_only_vector_layers_ask_for_named_attributes():
    """Without them the answer carries every polygon."""
    assert {kind: KINDS[kind].fields for kind in KINDS if KINDS[kind].fields} == {
        "warning": ("EVENT", "SEVERITY"),
        "pollen": ("POLLENINT", "GEN"),
        "health": ("PARAMETER_VALUE", "GEN"),
    }
