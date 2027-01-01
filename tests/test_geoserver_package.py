"""`cirro.geoserver` stands below the map layers (issue #211): it and
the rain notifications load without `cirro.layers`. Each import runs in
its own process, because other tests load the layers into this one.
Imports inside functions are not seen."""

import os
import subprocess
import sys
from pathlib import Path

import pytest


@pytest.mark.parametrize(
    "module",
    [
        "cirro.geoserver.demo",
        "cirro.geoserver.timeaxis",
        "cirro.geoserver.wfs",
        "cirro.geoserver.wms",
        "cirro.notify.rain",
    ],
)
def test_loads_without_the_map_layers(module):
    if module == "cirro.notify.rain":
        pytest.importorskip("h5py")
    code = f"import sys, {module}; print(*(m for m in sys.modules if m.startswith('cirro.layers')))"
    result = subprocess.run(
        [sys.executable, "-c", code],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
        cwd=Path(__file__).parent.parent,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.split() == []
