"""The radar legend's swatch colours in style.css against the colour scale."""

import re
from pathlib import Path

from cirro import colors

CSS = (Path(__file__).parent.parent / "cirro" / "style.css").read_text()
RULE = re.compile(r"\.cirro-radar-swatch-(\d+)\s*\{\s*background-color:\s*#([0-9a-f]{6});\s*\}")


def test_swatches_match_the_colour_scale():
    swatches = {int(index): colour for index, colour in RULE.findall(CSS)}
    scale = {i: "{:02x}{:02x}{:02x}".format(*rgb) for i, (_, rgb) in enumerate(colors.SCALE)}
    assert swatches == scale


def test_swatches_are_opaque():
    bodies = re.findall(r"\.cirro-radar-swatch[^{]*\{([^}]*)\}", CSS)
    assert len(bodies) == len(colors.SCALE) + 1
    for body in bodies:
        assert "rgba" not in body and "alpha(" not in body and "opacity" not in body


def test_no_swatch_css_in_python():
    source = (Path(__file__).parent.parent / "cirro" / "legend.py").read_text()
    assert "CssProvider" not in source
