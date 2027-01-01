"""The window's widgets and how they are packed: the header with the
main menu, the map, the bar below it and the list of places in a split
view (docs/radar-architecture.md, "Layout"). Who works on them:
cirro/window/__init__.py."""

from dataclasses import dataclass

import gi

gi.require_version("Adw", "1")
gi.require_version("Gtk", "4.0")
gi.require_version("Shumate", "1.0")
from gi.repository import Adw, Gio, Gtk, Shumate  # noqa: E402

from cirro.add_place_bar import add_place_bar  # noqa: E402
from cirro.banner_box import banner_box  # noqa: E402
from cirro.legend import Legend  # noqa: E402
from cirro.map_area import SCALE_MAX_WIDTH, MapArea  # noqa: E402
from cirro.map_buttons import MapButtons  # noqa: E402
from cirro.pins import PinLayer  # noqa: E402
from cirro.place_zoom import PlaceZoom  # noqa: E402
from cirro.places_view import PlacesView  # noqa: E402
from cirro.radar_layer import RadarLayer  # noqa: E402
from cirro.side_panel import SidePanel  # noqa: E402
from cirro.timebar import TimeBar  # noqa: E402
from cirro.window import place_pick  # noqa: E402
from cirro.window.place_panel import PlacePanel  # noqa: E402

# Initial view: all of Germany on a 360 px wide phone screen.
GERMANY = (51.2, 10.4, 5.8)


@dataclass
class Widgets:
    title: Adw.WindowTitle
    header: Adw.HeaderBar
    banner: Adw.Banner
    map: Shumate.SimpleMap
    place_zoom: PlaceZoom
    radar_layer: RadarLayer
    pins: PinLayer
    map_buttons: MapButtons
    crosshair: Gtk.Button  # the pin for choosing a place
    map_toasts: Adw.ToastOverlay
    timebar: TimeBar
    place_panel: PlacePanel
    radar_legend: Legend
    legends: Gtk.Box
    view: Adw.ToolbarView  # the map's page
    side: SidePanel
    sidebar: PlacesView
    to_map: Gtk.Button  # the list's "Back to Map"
    list_toasts: Adw.ToastOverlay
    content: Adw.NavigationPage
    split: Adw.NavigationSplitView


def _header():
    menu = Gio.Menu()
    menu.append("_Map Layers", "win.layers")
    menu.append("_Reload", "win.reload")
    menu.append("_Preferences", "app.preferences")
    menu.append("_Report a Problem…", "app.report-problem")
    menu.append("_What's New", "app.whats-new")
    menu.append("_About Weather Radar", "app.about")
    title = Adw.WindowTitle(title="Weather Radar")
    header = Adw.HeaderBar(title_widget=title)
    main_menu = Gtk.MenuButton(
        icon_name="open-menu-symbolic",
        menu_model=menu,
        primary=True,
        tooltip_text="Main Menu",
    )
    main_menu.update_property([Gtk.AccessibleProperty.LABEL], ["Main Menu"])
    header.pack_end(main_menu)
    return title, header


def _map(places):
    """The map with the radar and the pins."""
    simple_map = Shumate.SimpleMap()
    registry = Shumate.MapSourceRegistry.new_with_defaults()
    source = registry.get_by_id(Shumate.MAP_SOURCE_OSM_MAPNIK)
    simple_map.set_map_source(source)
    # Its credit is in the one source note (cirro/attribution.py).
    # libshumate's own label for it, the first of its two, would stay as
    # an empty line.
    note = simple_map.get_license()
    note.remove_map_source(source)
    note.get_first_child().set_visible(False)
    # Kilometres only (Germany). Narrow maps have no room for the scale
    # next to the attribution, which has to stay readable, so it is
    # hidden there (cirro/window/breakpoints.py).
    scale = simple_map.get_scale()
    scale.set_unit(Shumate.Unit.METRIC)
    # libshumate's default, set all the same: a long attribution ends
    # SCALE_ROOM from the edge, which follows from this width
    # (cirro/map_area.py), also if the default changes.
    scale.set_max_width(SCALE_MAX_WIDTH)
    viewport = simple_map.get_viewport()
    viewport.set_min_zoom_level(4)
    viewport.set_max_zoom_level(12)
    lat, lon, zoom = GERMANY
    simple_map.get_map().center_on(lat, lon)
    viewport.set_zoom_level(zoom)
    place_zoom = PlaceZoom(simple_map, zoom)
    radar_layer = RadarLayer(viewport)
    simple_map.add_overlay_layer(radar_layer)
    pins = PinLayer(viewport, places)
    simple_map.add_overlay_layer(pins)
    return simple_map, place_zoom, radar_layer, pins


def build(places, live):
    """`places`: the PlaceStore; `live`: not with recorded data."""
    title, header = _header()
    banner = Adw.Banner(button_label="Reload")
    simple_map, place_zoom, radar_layer, pins = _map(places)
    # Locate and Search within thumb reach (issue #89); the zoom buttons
    # need room above them on the map.
    map_buttons = MapButtons()
    crosshair = place_pick.pin()
    map_toasts = Adw.ToastOverlay(child=MapArea(simple_map, crosshair, map_buttons))

    # Below the map: about the selected place, the time bar, the legends.
    timebar = TimeBar()
    place_panel = PlacePanel(places, live)
    bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    bottom.append(place_panel.nowcast)
    bottom.append(timebar)
    # The legends, apart from the bar: a short window hides them all.
    legends = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
    radar_legend = Legend()
    legends.append(radar_legend)
    bottom.append(legends)

    # The banner is content, not a top bar: at 360 px it has two rows
    # and lay over the map (issue #99).
    view = Adw.ToolbarView()
    # Under the map, or next to it on a short window (issue #107).
    side = SidePanel(Adw.Clamp(maximum_size=560, child=bottom), banner_box(banner, map_toasts))
    view.set_content(side)
    view.add_top_bar(header)

    # Sidebar with the list of places (issue #18).
    sidebar = PlacesView(places)
    sidebar_header = Adw.HeaderBar()
    # On the phone the list is a page below the map: back to the map
    # with this button, a right-to-left swipe or Alt+→ (issue #50).
    to_map = Gtk.Button(icon_name="go-next-symbolic", tooltip_text="Back to Map", visible=False)
    to_map.update_property([Gtk.AccessibleProperty.LABEL], ["Back to Map"])
    sidebar_header.pack_end(to_map)
    # The list has its own toast overlay: on the phone it covers the
    # map, and with it the map's toasts (issue #86).
    list_toasts = Adw.ToastOverlay(child=sidebar)
    sidebar_view = Adw.ToolbarView(content=list_toasts)
    sidebar_view.add_top_bar(sidebar_header)
    sidebar_view.add_bottom_bar(add_place_bar())
    content = Adw.NavigationPage(title="Weather Radar", child=view)
    split = Adw.NavigationSplitView(
        sidebar=Adw.NavigationPage(title="Places", child=sidebar_view),
        content=content,
        show_content=True,
    )
    return Widgets(
        title=title,
        header=header,
        banner=banner,
        map=simple_map,
        place_zoom=place_zoom,
        radar_layer=radar_layer,
        pins=pins,
        map_buttons=map_buttons,
        crosshair=crosshair,
        map_toasts=map_toasts,
        timebar=timebar,
        place_panel=place_panel,
        radar_legend=radar_legend,
        legends=legends,
        view=view,
        side=side,
        sidebar=sidebar,
        to_map=to_map,
        list_toasts=list_toasts,
        content=content,
        split=split,
    )
