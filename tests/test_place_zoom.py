"""How close the map goes to a place (issue #153), on a real map without
tiles and in the real window."""

from types import SimpleNamespace

import pytest

gi = pytest.importorskip("gi")
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Shumate", "1.0")
gi.require_version("Xdp", "1.0")

from gi.repository import GLib, Gtk, Shumate  # noqa: E402

from cirro.place_zoom import LOCATION_ZOOM, PlaceZoom  # noqa: E402

OVERVIEW = 5.8
BERLIN = (52.52, 13.4)
MUNICH = (48.14, 11.58)


def until(condition):
    """Run the main loop until `condition()`, 5 s at most."""
    loop = GLib.MainLoop()
    end = GLib.get_monotonic_time() + 5_000_000

    def check():
        if condition() or GLib.get_monotonic_time() > end:
            loop.quit()
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    GLib.timeout_add(5, check)
    loop.run()
    assert condition()


@pytest.fixture
def animated():
    Gtk.init()
    settings = Gtk.Settings.get_default().props
    before = settings.gtk_enable_animations
    settings.gtk_enable_animations = True
    yield settings
    settings.gtk_enable_animations = before


@pytest.fixture
def shown(animated):
    """(map, its viewport, PlaceZoom), animated as in the app."""
    simple_map = Shumate.SimpleMap()
    source = Shumate.MapSourceRegistry.new_with_defaults().get_by_id(Shumate.MAP_SOURCE_OSM_MAPNIK)
    viewport = simple_map.get_viewport()
    viewport.set_reference_map_source(source)
    viewport.set_min_zoom_level(4)
    viewport.set_max_zoom_level(12)
    shumate_map = simple_map.get_map()
    shumate_map.center_on(51.2, 10.4)
    shumate_map.set_go_to_duration(300)
    viewport.set_zoom_level(OVERVIEW)
    window = Gtk.Window(child=simple_map, default_width=360, default_height=400)
    window.present()
    until(lambda: shumate_map.get_width() > 0)
    yield shumate_map, viewport, PlaceZoom(simple_map, OVERVIEW)
    window.destroy()


def is_at(viewport, place, zoom):
    now = viewport.get_latitude(), viewport.get_longitude(), viewport.get_zoom_level()
    return now == pytest.approx((*place, zoom), abs=0.001)


def test_the_first_place_uses_the_default(shown):
    _, viewport, places = shown
    places.go_to(*BERLIN)
    until(lambda: is_at(viewport, BERLIN, LOCATION_ZOOM))


@pytest.mark.parametrize("chosen, kept", [(6.2, 6.2), (10, 10), (12, 12), (4.5, OVERVIEW)])
@pytest.mark.parametrize("start", [BERLIN, None])
def test_the_zoom_of_the_user_is_kept(shown, animated, start, chosen, kept):
    """Without animations, where no signal says that the map arrived."""
    animated.gtk_enable_animations = False
    _, viewport, places = shown
    if start:
        places.go_to(*start)
        assert is_at(viewport, start, LOCATION_ZOOM)
    viewport.set_zoom_level(chosen)
    for place in (MUNICH, BERLIN):
        places.go_to(*place)
        assert is_at(viewport, place, kept)


def test_a_zoom_half_way_is_not_the_users(shown):
    """Another place is chosen, or the map dragged, during the move."""
    shumate_map, viewport, places = shown
    places.go_to(*BERLIN)
    until(lambda: viewport.get_zoom_level() > OVERVIEW + 0.01)
    assert viewport.get_zoom_level() < LOCATION_ZOOM - 0.01
    places.go_to(*MUNICH)
    shumate_map.stop_go_to()  # what a drag does
    assert viewport.get_zoom_level() < LOCATION_ZOOM - 0.01
    places.go_to(*BERLIN)
    until(lambda: is_at(viewport, BERLIN, LOCATION_ZOOM))


def test_the_zoom_buttons_are_the_user(shown):
    shumate_map, viewport, places = shown
    arrived = []
    shumate_map.connect("animation-completed", arrived.append)
    places.go_to(*BERLIN)
    until(lambda: len(arrived) == 1)
    shumate_map.zoom_out()
    until(lambda: len(arrived) == 2)
    chosen = viewport.get_zoom_level()
    assert chosen < LOCATION_ZOOM - 0.01
    places.go_to(*MUNICH)
    until(lambda: is_at(viewport, MUNICH, chosen))


def test_the_window_uses_it_for_every_place(make, animated, monkeypatch, tmp_path):
    """Issue #153: the region at the start, then the user's own zoom."""
    from cirro import window as module

    animated.gtk_enable_animations = False
    # Start as with stored places: recorded ones keep the view of Germany.
    store = module.PlaceStore
    path = tmp_path / "places.json"
    monkeypatch.setattr(module, "PlaceStore", lambda: store(path, read_only=True))
    # They would be looked up at Nominatim, in a thread that outlives the test.
    namer = module.Namer
    monkeypatch.setattr(module, "Namer", lambda places, enabled: namer(places, enabled=False))
    monkeypatch.setattr(module, "os", SimpleNamespace(environ={"CIRRO_DEMO_DATA": str(tmp_path)}))
    stored = [
        {"id": name, "name": name, "latitude": at[0], "longitude": at[1]}
        for name, at in (("berlin", BERLIN), ("munich", MUNICH))
    ]
    window, _ = make(places=stored, default="berlin")
    viewport = window.map.get_viewport()
    assert is_at(viewport, BERLIN, 7.5)
    window.open_place("munich")
    assert is_at(viewport, MUNICH, 7.5)
    viewport.set_zoom_level(6.2)
    window.open_place("berlin")
    assert is_at(viewport, BERLIN, 6.2)
    # A search result and the own location keep it too.
    window.selection.show_point("Frankfurt", 50.1, 8.7, centre=True)
    assert is_at(viewport, (50.1, 8.7), 6.2)
    window.location.emit("changed", 48.8, 9.2, 20.0)
    window._map_buttons.locate.emit("clicked")
    assert is_at(viewport, (48.8, 9.2), 6.2)
