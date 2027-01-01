"""What the value of a map layer means (`Layer.value` in the catalogue):
one class per kind, with everything that differs between kinds. No GTK.

A new kind is a class here and its line in `KINDS`; `info.py` (taps),
`station_layer.py` (drawing) and the request for a tapped value ask the
layer's `Value` and never compare the kind."""

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass

from cirro import wind

_SKIP = {"TIME", "REFERENCE_TIME", "ELEVATION", "ENSEMBLE_PRODUCT"}


class Kind(ABC):
    # Attributes to ask for. Vector layers otherwise send every polygon
    # along: 2.4 MB for pollen instead of 1.4 KB (2026-11-07).
    fields: tuple[str, ...] = ()

    @staticmethod
    @abstractmethod
    def describe(value, features):
        """Text for GetFeatureInfo `features`, None without a value."""

    # Station layers: a plain number with the layer's unit, unless the
    # kind says otherwise.

    @staticmethod
    def describe_station(value, station):
        """Text for a tap on a station."""
        return f"{station.value:.{value.decimals}f} {value.unit}".strip()

    @staticmethod
    def label(value, station):
        """The short text drawn at a station."""
        return f"{station.value:.{value.decimals}f}{value.unit}"

    @staticmethod
    def arrow(station):
        """Where the wind comes from, in degrees, when the station is
        drawn with an arrow, else None."""
        return None


class Number(Kind):
    @staticmethod
    def describe(value, features):
        for feature in features:
            for name, text in feature.get("properties", {}).items():
                if name in _SKIP:
                    continue
                try:
                    number = float(text)
                except (TypeError, ValueError):
                    continue
                if math.isnan(number):
                    continue
                return f"{number:.{value.decimals}f} {value.unit}".strip()
        return None


class Wind(Kind):
    @staticmethod
    def describe(value, features):
        for feature in features:
            p = feature.get("properties", {})
            try:
                u, v = float(p["u"]), float(p["v"])
            except (KeyError, TypeError, ValueError):
                continue
            speed = math.hypot(u, v)
            # u, v point where the wind blows to; direction is where it comes from.
            direction = (math.degrees(math.atan2(-u, -v)) + 360) % 360
            return f"{speed:.1f} m/s from {wind.compass(direction)}"
        return None

    @staticmethod
    def describe_station(value, station):
        return wind.describe(station.value, station.direction)

    @staticmethod
    def label(value, station):
        return f"{wind.beaufort(station.value)}"

    @staticmethod
    def arrow(station):
        return station.direction if wind.beaufort(station.value) > 0 else None


class Warnings(Kind):
    fields = ("EVENT", "SEVERITY")
    _SEVERITY = {
        "Minor": "level 1",
        "Moderate": "level 2",
        "Severe": "level 3",
        "Extreme": "level 4",
    }

    @staticmethod
    def describe(value, features):
        texts = []
        for feature in features:
            p = feature.get("properties", {})
            event = str(p.get("EVENT", "")).strip()
            if not event:
                continue
            level = Warnings._SEVERITY.get(p.get("SEVERITY"), "")
            text = event.capitalize() + (f", {level}" if level else "")
            if text not in texts:
                texts.append(text)
        return "; ".join(texts) if texts else "No warning"


class Pollen(Kind):
    fields = ("POLLENINT", "GEN")
    _LEVELS = (
        "none",
        "none to low",
        "low",
        "low to moderate",
        "moderate",
        "moderate to high",
        "high",
    )

    @staticmethod
    def describe(value, features):
        for feature in features:
            p = feature.get("properties", {})
            try:
                level = Pollen._LEVELS[int(p.get("POLLENINT"))]
            except (TypeError, ValueError, IndexError):
                continue
            region = str(p.get("GEN", "")).strip()
            return level.capitalize() + (f" · {region}" if region else "")
        return None


class Health(Kind):
    fields = ("PARAMETER_VALUE", "GEN")
    _EFFECTS = {
        "positiver Einfluss": "positive effect",
        "kein Einfluss": "no effect",
        "geringe Gefährdung": "low risk",
        "hohe Gefährdung": "high risk",
    }

    @staticmethod
    def describe(value, features):
        for feature in features:
            p = feature.get("properties", {})
            text = str(p.get("PARAMETER_VALUE", "")).strip()
            if text:
                return Health._EFFECTS.get(text, text).capitalize()
        return None


KINDS: dict[str, type[Kind]] = {
    "number": Number,
    "wind": Wind,
    "warning": Warnings,
    "pollen": Pollen,
    "health": Health,
}


@dataclass(frozen=True)
class Value:
    """How a layer's value is read and shown."""

    kind: str  # a key of KINDS
    unit: str = ""
    decimals: int = 0

    def __post_init__(self):
        # The catalogue is built at the start: a wrong kind shows there,
        # not at the first tap.
        if self.kind not in KINDS:
            raise ValueError(f"unknown value kind {self.kind!r}")

    @property
    def fields(self):
        return KINDS[self.kind].fields

    def describe(self, features):
        return KINDS[self.kind].describe(self, features)

    def describe_station(self, station):
        return KINDS[self.kind].describe_station(self, station)

    def label(self, station):
        return KINDS[self.kind].label(self, station)

    def arrow(self, station):
        return KINDS[self.kind].arrow(station)
