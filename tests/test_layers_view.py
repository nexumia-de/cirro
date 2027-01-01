"""One shown map layer and its worker threads."""

import gc
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Shumate", "1.0")
from gi.repository import Shumate  # noqa: E402

from cirro.geoserver import wms  # noqa: E402
from cirro.layers import catalogue  # noqa: E402
from cirro.layers import view as view_module  # noqa: E402
from cirro.layers.view import LayerView  # noqa: E402
from tests.blocked_request import BlockedRequest, check_freed  # noqa: E402
from tests.main_loop import run_pending, run_until  # noqa: E402

VIEW = SimpleNamespace(bbox=(0, 0, 1, 1), size=(10, 10), bounds=(1, 0, 0, 1))


@pytest.fixture
def blocked():
    with BlockedRequest() as request:
        yield request


@pytest.fixture
def executor():
    with ThreadPoolExecutor(1) as pool:
        yield pool
    run_pending()


def layer_view(executor):
    layer = catalogue.get("temperature")
    return LayerView(layer, 0, Shumate.Viewport(), None, executor)


def with_its_steps(executor):
    view = layer_view(executor)
    run_until(lambda: view.caps is not None)
    return view


def waiting_for_its_image(executor):
    view = with_its_steps(executor)
    view.set_view(VIEW)
    return view


def test_a_closed_view_is_freed_while_its_steps_load(monkeypatch, blocked, executor):
    monkeypatch.setattr(wms, "fetch_capabilities", blocked)
    check_freed(lambda: layer_view(executor), blocked)


def test_a_closed_view_is_freed_while_its_image_loads(monkeypatch, blocked, executor):
    monkeypatch.setattr(wms, "fetch_capabilities", lambda _name: wms.Capabilities(None))
    monkeypatch.setattr(view_module, "_load", blocked)
    check_freed(lambda: waiting_for_its_image(executor), blocked)


def test_a_closed_view_does_not_wait_for_the_garbage_collector(monkeypatch, executor):
    """Nothing the view owns holds it in turn, as its retries did."""
    monkeypatch.setattr(wms, "fetch_capabilities", lambda _name: wms.Capabilities(None))
    view = with_its_steps(executor)
    alive = {"view"}
    view.weak_ref(alive.discard, "view")
    gc.collect()
    gc.disable()
    try:
        view.close()
        del view
        run_pending()
        assert not alive
    finally:
        gc.enable()
