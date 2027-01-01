"""The source note on the map names every source shown, whichever of
the radar's provider and the map layers changed last."""

from cirro import attribution
from cirro.attribution import DMI, DWD, OSM, MapAttribution
from cirro.layers.catalogue import BKG


class License:
    def set_extra_text(self, text):
        self.text = text


def test_the_note_names_the_radar_and_the_layers():
    assert attribution.text("dwd", False, ()) == f"{OSM} · {DWD}"
    assert attribution.text("dwd", True, (BKG,)) == f"{OSM} · {DWD} · {BKG}"
    assert attribution.text("dmi", False, ()) == f"{OSM} · {DMI}"
    assert attribution.text("dmi", True, (BKG, BKG)) == f"{OSM} · {DMI} · {DWD} · {BKG}"


def test_a_layer_keeps_the_radar_of_denmark_named():
    note = License()
    owner = MapAttribution(note)
    assert note.text == f"{OSM} · {DWD}"
    owner.set_provider("dmi")
    owner.set_layers(True, (BKG,))
    assert note.text == f"{OSM} · {DMI} · {DWD} · {BKG}"
    owner.set_layers(False)
    assert note.text == f"{OSM} · {DMI}"


def test_another_radar_keeps_the_credits_of_the_layers():
    note = License()
    owner = MapAttribution(note)
    owner.set_layers(True, (BKG,))
    owner.set_provider("dmi")
    assert BKG in note.text and DMI in note.text
    owner.set_provider("dwd")
    assert note.text == f"{OSM} · {DWD} · {BKG}"
