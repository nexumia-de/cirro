"""The radar formats behind cirro/radar.py (issue #212): one module each,
picked once per file."""

from pathlib import Path

import pytest

pytest.importorskip("h5py")

from cirro import dmi, dwd, radar  # noqa: E402

DATA = Path(__file__).parent / "data"
FILES = {
    dwd: (DATA / "composite_rv_20261024_2110_000-hd5").read_bytes(),
    dmi: (DATA / "dmi" / "dk.com.202611220530.500_max.h5").read_bytes(),
}
BERLIN = (52.52, 13.4)
READERS = {
    "peek": radar.peek,
    "decode": radar.decode,
    "sample_points": lambda data: radar.sample_points(data, [BERLIN]),
    "sample": lambda data: radar.sample(data, *BERLIN),
}


@pytest.mark.parametrize("name", READERS)
@pytest.mark.parametrize("module", FILES, ids=lambda module: module.__name__)
def test_each_file_is_read_by_the_module_of_its_format(module, name, monkeypatch):
    asked, used = [], []
    is_dmi = dmi.is_dmi
    monkeypatch.setattr(dmi, "is_dmi", lambda f: asked.append(f) or is_dmi(f))
    function = "sample_points" if name == "sample" else name
    for other in FILES:
        original = getattr(other, function)
        monkeypatch.setattr(
            other, function, lambda *a, m=other, call=original: used.append(m) or call(*a)
        )
    READERS[name](FILES[module])
    assert used == [module]
    assert len(asked) == 1
