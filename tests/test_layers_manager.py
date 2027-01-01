"""The layer manager's requests: the legend of the base layer and the
values under a tap. The server is stood in for; nothing is drawn."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Shumate", "1.0")
from gi.repository import Shumate  # noqa: E402

from cirro.geoserver import wfs, wms  # noqa: E402
from cirro.geoserver.timeaxis import Interval, TimeAxis  # noqa: E402
from cirro.layers import legend_data  # noqa: E402
from cirro.layers.manager import LayerManager  # noqa: E402
from cirro.radar_layer import RadarLayer  # noqa: E402
from cirro.time_text import clock  # noqa: E402
from tests.blocked_request import BlockedRequest, check_freed  # noqa: E402
from tests.main_loop import run_pending, run_until  # noqa: E402

HERE = (51.0, 10.0)
HOUR = timedelta(hours=1)


@pytest.fixture
def blocked():
    with BlockedRequest() as request:
        yield request


@pytest.fixture
def server(monkeypatch):
    """Answers at once; `legends` lists the legends asked for."""
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    axis = TimeAxis(intervals=(Interval(now - 3 * HOUR, now, HOUR),))
    server = SimpleNamespace(legends=[], now=now)

    def legend(name, _style):
        server.legends.append(name)
        return name

    monkeypatch.setattr(wms, "fetch_capabilities", lambda _name: wms.Capabilities(axis))
    monkeypatch.setattr(wms, "fetch_legend", legend)
    monkeypatch.setattr(
        legend_data, "parse", lambda data, _labels: legend_data.Legend(data, [], "")
    )
    monkeypatch.setattr(
        wms, "fetch_feature_info", lambda _url: [{"properties": {"GRAY_INDEX": 4.25}}]
    )
    station = wfs.Station("Erfurt", *HERE, 3.0)
    monkeypatch.setattr(wfs, "fetch", lambda *_args: [station])
    return server


def new_manager():
    simple_map = Shumate.SimpleMap()
    viewport = simple_map.get_viewport()
    radar, pins = RadarLayer(viewport), Shumate.MarkerLayer(viewport=viewport)
    simple_map.add_overlay_layer(radar)
    simple_map.add_overlay_layer(pins)
    return LayerManager(simple_map, radar, pins, persist=False)


@pytest.fixture
def layers(server):
    layers = new_manager()
    yield layers
    layers.close()
    run_pending()


class Toasts:
    """The receiver of the values, as `LayerControl` is."""

    def __init__(self, manager=None):
        self.manager = manager  # the control holds it, and with it the map
        self.shown = []

    def show(self, title, value):
        self.shown.append((title, value))


def with_steps(layers, layer_id):
    layers.set_base(layer_id)
    run_until(lambda: layers.base.steps)
    layers.show(len(layers.base.steps) - 1)
    return layers.base


# Freed while a request runs


def test_a_closed_manager_is_freed_while_its_legend_loads(monkeypatch, server, blocked):
    monkeypatch.setattr(wms, "fetch_legend", blocked)

    def loading():
        layers = new_manager()
        layers.set_base("temperature")
        return layers

    check_freed(loading, blocked)


def test_a_closed_manager_is_freed_while_a_value_loads(monkeypatch, server, blocked):
    monkeypatch.setattr(wms, "fetch_feature_info", blocked)

    def asking():
        layers = new_manager()
        with_steps(layers, "temperature")
        assert layers.value_at(*HERE, Toasts(layers).show)
        return layers

    check_freed(asking, blocked)


def test_a_value_that_arrives_after_closing_is_not_shown(monkeypatch, layers, blocked):
    monkeypatch.setattr(wms, "fetch_feature_info", blocked)
    with_steps(layers, "temperature")
    toasts = Toasts()
    assert layers.value_at(*HERE, toasts.show)
    assert blocked.started.wait(5)
    layers.close()
    blocked.go_on.set()
    layers._executor.shutdown(wait=True)
    run_pending()
    assert not toasts.shown


# Legend


def test_a_legend_is_asked_for_once(layers, server):
    shown = []
    layers.connect("legend", lambda _layers, legend: shown.append(legend))
    layers.set_base("temperature")
    run_until(lambda: shown and shown[-1])
    first = shown[-1]
    layers.set_base("radar")
    assert shown[-1] is None
    layers.set_base("temperature")
    assert shown[-1] is first
    assert len(server.legends) == 1


def test_a_late_legend_of_an_earlier_base_layer_is_not_shown(layers, server):
    shown = []
    layers.connect("legend", lambda _layers, legend: shown.append(legend))
    layers.set_base("temperature")
    layers.set_base("radar")
    layers._executor.submit(lambda: None).result(5)
    run_until(lambda: server.legends)
    layers._executor.shutdown(wait=True)
    run_pending()
    assert shown and not any(shown)


# Values


def test_a_tap_tells_the_value_and_its_time(layers, server):
    with_steps(layers, "temperature")
    toasts = Toasts()
    assert layers.value_at(*HERE, toasts.show)
    run_until(lambda: toasts.shown)
    ((title, value),) = toasts.shown
    assert title == layers.base.layer.title
    assert value.endswith(f" · {clock(layers.base.time)}")


def test_a_tap_asks_the_base_layer_first_and_no_more_than_the_limit(layers):
    base = with_steps(layers, "temperature")
    layers.set_overlay("stations-temperature", True)
    (stations,) = layers.overlays.values()
    run_until(lambda: stations.stations)
    both, one = Toasts(), Toasts()
    assert layers.value_at(*HERE, both.show)
    assert layers.value_at(*HERE, one.show, limit=1)
    run_until(lambda: len(both.shown) == 2 and one.shown)
    run_pending()
    assert {title for title, _ in both.shown} == {base.layer.title, stations.layer.title}
    assert f"3 °C, Erfurt · {clock(stations.time)}" in [value for _, value in both.shown]
    assert [title for title, _ in one.shown] == [base.layer.title]


def test_the_radar_alone_has_no_layer_to_ask(layers):
    assert not layers.value_at(*HERE, Toasts().show)
