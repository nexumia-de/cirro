"""The layer catalogue matches DWD's GeoServer (layer names recorded
from GetCapabilities on 2026-11-07)."""

from datetime import timedelta
from pathlib import Path

from cirro.geoserver.timeaxis import parse_time, usable
from cirro.layers import catalogue

NAMES = set((Path(__file__).parent / "data" / "wms" / "layer-names.txt").read_text().split())


def test_ids_are_unique_and_groups_known():
    ids = [layer.id for layer in catalogue.LAYERS]
    assert len(ids) == len(set(ids))
    assert catalogue.RADAR not in ids
    assert {layer.group for layer in catalogue.LAYERS} <= set(catalogue.GROUPS)
    assert all(catalogue.in_group(group) for group in catalogue.GROUPS)


def test_every_wms_name_exists():
    for layer in catalogue.LAYERS:
        for i in range(max(1, len(layer.variants))):
            for name in layer.variant(i).wms:
                assert name in NAMES, f"{layer.id}[{i}]: {name}"


def test_roles_and_titles():
    for layer in catalogue.LAYERS:
        assert layer.role in (catalogue.BASE, catalogue.OVERLAY)
        assert layer.title and layer.title[0].isupper()
        assert 0 < layer.alpha <= 1


def test_variant_inherits_and_overrides():
    isobars = catalogue.get("isobars")
    assert isobars.variant(0).style == "icon-eu_reg00625_fd_sl_qff_isolines"
    assert isobars.variant(2).style == ""
    assert isobars.variant(2).wms == ("Icon_reg025_fd_sl_PMSL",)
    assert catalogue.get("pollen").variant(0).cql == "EC_II=1"
    # Out of range: the last one, not an error.
    assert catalogue.get("pollen").variant(99).label == "Ragweed"


def test_attributions():
    assert catalogue.BKG in catalogue.get("warnings").credits
    assert catalogue.EUMETSAT in catalogue.get("satellite").credits


def test_forecast_sums_skip_steps_without_data():
    run = "2026-11-07T06:00:00.000Z"
    start = parse_time(run)
    steps = [start + timedelta(hours=h) for h in range(0, 31, 3)]
    twelve = catalogue.get("precip-eu").variant(2)
    kept = usable(steps, run, twelve.lead, twelve.every)
    assert [(s - start).total_seconds() / 3600 for s in kept] == [12, 18, 24, 30]
    hourly = catalogue.get("precip-eu").variant(0)
    assert usable(steps, run, hourly.lead, hourly.every) == steps
    assert usable(steps, "", twelve.lead, twelve.every) == steps


def test_notes_are_plain_words():
    """Model names belong in `details`, shown next to the legend (issue #92)."""
    jargon = ("ICON", "AICON", "NowCastMIX", "ensemble", "EPS", "km", "model start")
    for layer in catalogue.LAYERS:
        for word in jargon:
            assert word not in layer.note, f"{layer.id}: {word}"
        assert "overlay" not in layer.note.lower()


def test_details_name_the_model_of_the_variant_shown():
    """A variant from another model does not carry the layer's model."""
    temperature = catalogue.get("temperature")
    assert temperature.variant(0).details == "ICON-EU model, ~7 km"
    assert temperature.variant(1).details == "ICON global model, ~28 km"
    assert temperature.variant(2).details == "AICON model, ~28 km"
    assert catalogue.get("uv").variant(2).details == ""
    assert catalogue.get("satellite").variant(0).details == "Meteosat"
    assert catalogue.get("satellite").variant(1).details == ""  # world mosaic
    assert catalogue.get("gust-risk").variant(0).details == "ICON-D2 ensemble"
    assert catalogue.get("gust-risk").variant(1).details == "ICON-EU ensemble"
    assert catalogue.get("lightning").variant(0).details == ""
    for layer in catalogue.LAYERS:
        for index, variant in enumerate(layer.variants):
            wms = layer.variant(index).wms[0].lower()
            if wms.startswith("aicon"):
                assert "AICON" in layer.variant(index).details, f"{layer.id}: {variant.label}"
            elif wms.startswith("icon_"):
                assert "ICON global" in layer.variant(index).details, f"{layer.id}: {variant.label}"
            elif wms.startswith("icon-eu-eps"):
                assert "ICON-EU ensemble" in layer.variant(index).details, f"{layer.id}"
            elif wms.startswith("icon-d2-eps"):
                assert "ICON-D2 ensemble" in layer.variant(index).details, f"{layer.id}"
