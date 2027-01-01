import logging
import os
from pathlib import Path

import gi

gi.require_version("Shumate", "1.0")
from gi.repository import Adw, Gio, GLib, GObject, Gtk, Shumate  # noqa: E402
from phosh_toolkit import closing  # noqa: E402
from phosh_toolkit.location import Location  # noqa: E402
from phosh_toolkit.place_search import SearchDialog  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro import locating, provider, radar_source, radar_status  # noqa: E402
from cirro.add_place_bar import add_place_bar  # noqa: E402
from cirro.back_to_now import Away  # noqa: E402
from cirro.banner_box import banner_box  # noqa: E402
from cirro.dmi_source import DmiSource  # noqa: E402
from cirro.forward_swipe import ForwardSwipe  # noqa: E402
from cirro.frames import FrameStore  # noqa: E402
from cirro.layers.control import LayerControl  # noqa: E402
from cirro.legend import Legend  # noqa: E402
from cirro.map_area import MapArea  # noqa: E402
from cirro.map_buttons import MapButtons  # noqa: E402
from cirro.map_press import MapPress  # noqa: E402
from cirro.namer import Namer  # noqa: E402
from cirro.nominatim import GEOCODER  # noqa: E402
from cirro.nowcast_view import NowcastView  # noqa: E402
from cirro.pins import PIN_SIZE, PLACE_ICON, PinLayer  # noqa: E402
from cirro.place_details import PlaceDetails  # noqa: E402
from cirro.place_zoom import PlaceZoom  # noqa: E402
from cirro.places import PlaceStore  # noqa: E402
from cirro.places_rain import PlacesRain  # noqa: E402
from cirro.places_view import PlacesView  # noqa: E402
from cirro.radar_layer import RadarLayer  # noqa: E402
from cirro.radar_source import RadarSource  # noqa: E402
from cirro.renderer import CAPACITY, FrameRenderer  # noqa: E402
from cirro.side_panel import LANDSCAPE_MAX_HEIGHT, SidePanel  # noqa: E402
from cirro.source_switch import ATTRIBUTION, SourceSwitch  # noqa: E402
from cirro.timebar import TimeBar, clock  # noqa: E402
from cirro.toasts import CHARS_WITH_BUTTON, PageToasts, set_text  # noqa: E402
from cirro.warnings import cap  # noqa: E402
from cirro.warnings import text as warning_text  # noqa: E402
from cirro.warnings.view import UnknownLine, WarningsButton  # noqa: E402

log = logging.getLogger(__name__)

# The own location is reported from moves of 200 m on; finer steps do
# not matter on the radar's 1 km grid.
LOCATION_DISTANCE_M = 200
# Initial view: all of Germany on a 360 px wide phone screen.
GERMANY = (51.2, 10.4, 5.8)
# Below this width the sidebar collapses into its own page.
SIDEBAR_MIN_WIDTH = 600
# Below this width the map scale would overlap the attribution, also
# next to the sidebar.
SCALE_MIN_WIDTH = 860
# Below this height the nowcast chart leaves too little map; the
# sentence stays.
CHART_MIN_HEIGHT = 560
# Below this height a bar under the map has no room for the legend and
# the sun and wind: the map would be too low for its buttons.
LEGEND_MIN_HEIGHT = 480
PICK_HINT = "Pan the map to the new place"


class Window(Adw.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="Weather Radar")
        self.set_default_size(800, 600)
        self.set_size_request(360, 294)
        # Closed dialogs are emptied, else they stay in memory (issue #172).
        closer = closing.Closer("cirro")
        closer.follow(self)
        # The app runs on without a window for notifications: a closed one
        # is freed too (issue #174). Late answers ask closing.closed(self).
        closer.free_window(self)
        # After the closer's own handler, so that the window is closed()
        # when _on_unrealize's callback runs.
        self.connect("unrealize", self._on_unrealize)
        self._entries = []
        self._centre_on_fix = False
        self._selected = None  # id of the selected place
        self._point = None  # unsaved point: (name, latitude, longitude)
        self._picking = False  # choosing a new place on the map
        self._add_on_fix = False  # "Current Location" waits for a fix
        self._live = False  # own location has a fix from this session
        self._position = None  # (latitude, longitude) of the selection

        # Places (docs/places.md). Recorded places for screenshots are
        # read only and never looked up.
        demo_places = os.environ.get("CIRRO_DEMO_PLACES")
        if demo_places:
            self.places = PlaceStore(demo_places, read_only=True)
        else:
            self.places = PlaceStore()
        self.namer = Namer(self.places, enabled=not demo_places)
        self.places.connect("changed", self._on_places_changed)
        self._install_actions()

        menu = Gio.Menu()
        menu.append("_Map Layers", "win.layers")
        menu.append("_Reload", "win.reload")
        menu.append("_Preferences", "app.preferences")
        menu.append("_Report a Problem…", "app.report-problem")
        menu.append("_What's New", "app.whats-new")
        menu.append("_About Weather Radar", "app.about")
        self._title = Adw.WindowTitle(title="Weather Radar")
        header = Adw.HeaderBar(title_widget=self._title)
        main_menu = Gtk.MenuButton(
            icon_name="open-menu-symbolic",
            menu_model=menu,
            primary=True,
            tooltip_text="Main Menu",
        )
        main_menu.update_property([Gtk.AccessibleProperty.LABEL], ["Main Menu"])
        header.pack_end(main_menu)
        self._header = header

        # Header while a new place is chosen on the map: the map pans
        # under a fixed pin.
        cancel = Gtk.Button(label="_Cancel", use_underline=True)
        cancel.connect("clicked", lambda *_: self._end_pick())
        save = Gtk.Button(label="_Save", use_underline=True, css_classes=["suggested-action"])
        save.connect("clicked", lambda *_: self._finish_pick())
        self._pick_header = Adw.HeaderBar(
            title_widget=Adw.WindowTitle(title="Add Place", subtitle="Pan the map"),
            # "Cancel" is the one way out: no back arrow to the list next
            # to it on the phone.
            show_back_button=False,
            show_start_title_buttons=False,
            show_end_title_buttons=False,
            visible=False,
        )
        self._pick_header.pack_start(cancel)
        self._pick_header.pack_end(save)

        self._banner = Adw.Banner(button_label="Reload")
        self._banner.connect("button-clicked", self._on_banner_clicked)
        self._failed = False

        self.map = Shumate.SimpleMap()
        registry = Shumate.MapSourceRegistry.new_with_defaults()
        self.map.set_map_source(registry.get_by_id(Shumate.MAP_SOURCE_OSM_MAPNIK))
        # DWD source note at the data; the full alteration note is in the
        # About dialog (docs/data-sources.md, licences and attribution).
        self.map.get_license().set_extra_text("Based on data from Deutscher Wetterdienst")
        # Kilometres only (Germany). Narrow maps have no room for the
        # scale next to the attribution, which has to stay readable, so
        # it is hidden there (breakpoints below).
        scale = self.map.get_scale()
        scale.set_unit(Shumate.Unit.METRIC)
        viewport = self.map.get_viewport()
        viewport.set_min_zoom_level(4)
        viewport.set_max_zoom_level(12)
        lat, lon, zoom = GERMANY
        self.map.get_map().center_on(lat, lon)
        viewport.set_zoom_level(zoom)
        self._place_zoom = PlaceZoom(self.map, zoom)
        self.radar_layer = RadarLayer(viewport)
        self.map.add_overlay_layer(self.radar_layer)
        self.pins = PinLayer(viewport, self.places)
        self.pins.connect("activated", lambda _, place_id: self._select(place_id))
        self.map.add_overlay_layer(self.pins)
        # Long press or right click: add a place there, or show its rain
        # (issue #51).
        self._press = MapPress(self.map.get_map(), viewport, lambda: not self._picking)
        self._press.connect("add", lambda _, lat, lon: self._add_at(lat, lon))
        self._press.connect("show", lambda _, lat, lon: self._show_point(None, lat, lon))
        # The fixed pin for choosing a place, at the centre of the map.
        # Styled like the selected pin, so it stands out from the saved ones.
        self._crosshair = Gtk.Button(
            icon_name=PLACE_ICON,
            can_focus=False,
            css_classes=["circular", "suggested-action", "cirro-pin"],
            halign=Gtk.Align.CENTER,
            valign=Gtk.Align.CENTER,
            # Like the pins: the lower edge is on the point, the map centre.
            margin_bottom=PIN_SIZE,
            can_target=False,
            visible=False,
        )
        self._crosshair.update_property([Gtk.AccessibleProperty.LABEL], ["New place"])
        # Locate and Search within thumb reach (issue #89).
        self._map_buttons = MapButtons()
        self._map_buttons.connect("locate", self._on_locate)
        # The zoom buttons need room above them on the map.
        map_area = MapArea(self.map, self._crosshair, self._map_buttons)

        self.timebar = TimeBar(ready=self._is_rendered)
        self.timebar.connect("selected", self._on_selected)
        self.timebar.connect("blend", self._on_blend)
        bottom = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        bottom.append(self.timebar)
        # The legends, apart from the bar: a short window hides them all.
        legends = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        radar_legend = Legend()
        legends.append(radar_legend)
        bottom.append(legends)

        self._toasts = Adw.ToastOverlay(child=map_area)
        # DWD map layers besides the radar (docs/map-layers.md).
        self.layers = LayerControl(
            self,
            self.map,
            self.radar_layer,
            self.pins,
            self.timebar,
            radar_legend,
            legends,
            self._toasts,
            lambda: (
                self._entries,
                self.source.store.analysis_time if hasattr(self, "source") else None,
            ),
            persist=not os.environ.get("CIRRO_DEMO_DATA"),
        )
        # The banner is content, not a top bar: at 360 px it has two rows
        # and lay over the map (issue #99).
        view = Adw.ToolbarView()
        # Under the map, or next to it on a short window (issue #107).
        self._side = SidePanel(
            Adw.Clamp(maximum_size=560, child=bottom),
            banner_box(self._banner, self._toasts),
        )
        view.set_content(self._side)
        view.add_top_bar(header)
        view.add_top_bar(self._pick_header)

        # Sidebar with the list of places (issue #18).
        self.sidebar = PlacesView(self.places)
        self.places_rain = PlacesRain(self.places, self.sidebar.set_rain)
        self.sidebar.connect("activated", lambda _, place_id: self._open(place_id))
        sidebar_header = Adw.HeaderBar()
        # On the phone the list is a page below the map: back to the map
        # with this button, a right-to-left swipe or Alt+→ (issue #50).
        to_map = Gtk.Button(icon_name="go-next-symbolic", tooltip_text="Back to Map", visible=False)
        to_map.update_property([Gtk.AccessibleProperty.LABEL], ["Back to Map"])
        to_map.connect("clicked", lambda *_: self.split.set_show_content(True))
        sidebar_header.pack_end(to_map)
        # The list has its own toast overlay: on the phone it covers the
        # map, and with it the map's toasts (issue #86).
        list_toasts = Adw.ToastOverlay(child=self.sidebar)
        sidebar_view = Adw.ToolbarView(content=list_toasts)
        sidebar_view.add_top_bar(sidebar_header)
        sidebar_view.add_bottom_bar(add_place_bar())
        self._content = Adw.NavigationPage(title="Weather Radar", child=view)
        self.split = Adw.NavigationSplitView(
            sidebar=Adw.NavigationPage(title="Places", child=sidebar_view),
            content=self._content,
            show_content=True,
        )
        self._page_toasts = PageToasts(self.split, self._toasts, list_toasts)
        self._forward = ForwardSwipe(self.split)
        self.set_content(self.split)

        demo = os.environ.get("CIRRO_DEMO_DATA")
        if demo:
            # Recorded data, e.g. tests/data/demo for screenshots.
            self.source = radar_source.demo(demo)
            # Start at the screen size, as Phosh does: resizing the full
            # window under Broadway can crash gtk4-broadwayd
            # (docs/dev-environment.md, store screenshots).
            self.maximize()
        else:
            cache = Path(GLib.get_user_cache_dir()) / "cirro" / "frames"
            # DWD, or DMI for places in Denmark (issue #11).
            self.source = SourceSwitch({"dwd": RadarSource(FrameStore(cache)), "dmi": DmiSource})
            self.source.connect("notify::provider", self._on_provider)
        self.source.connect("changed", self._on_frames_changed)
        self.source.connect("failed", self._on_failed)
        self.layers.manager.connect("changed", lambda *_: self._set_failed(self._failed))
        self.layers.manager.connect("changed", self._update_subtitle)
        self.source.connect("notify::stale", self._update_banner)
        # Reload is in the main menu: the header has no room for it on
        # the phone next to the places' buttons.
        self.source.bind_property(
            "loading",
            self.lookup_action("reload"),
            "enabled",
            GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.INVERT_BOOLEAN,
        )
        self.renderer = FrameRenderer(self._on_rendered)

        self.location = Location(LOCATION_DISTANCE_M)
        self.location.connect("changed", self._on_location)
        self.location.connect("failed", self._on_location_failed)
        # Once the portal gave a fix, follow the own location from the
        # start (issue #41).
        self._location_wanted = self.places.location_enabled

        # Point nowcast at the selected place, with its actions.
        self._place_menu = Gio.Menu()
        self._place_actions = Gtk.MenuButton(
            icon_name="view-more-symbolic",
            menu_model=self._place_menu,
            css_classes=["flat", "cirro-touch"],
            tooltip_text="Place Actions",
        )
        self._place_actions.update_property([Gtk.AccessibleProperty.LABEL], ["Place Actions"])
        self.nowcast = NowcastView(self._place_actions)
        bottom.prepend(self.nowcast)
        # The chart shares the time bar's axis while that shows the radar.
        chart = self.nowcast.chart
        chart.set_axis(lambda: self.timebar.axis(chart) if self.layers.radar else None)
        # A switch to a timeless or still loading layer emits no
        # "selected", but the chart has to drop the radar's axis.
        self.layers.manager.connect("changed", lambda *_: chart.queue_draw())
        # Sunrise, sunset and wind at the place (issues #54, #59).
        self.details = PlaceDetails(live=not os.environ.get("CIRRO_DEMO_DATA"))
        self.nowcast.append(self.details)
        # The chart comes and goes with the rain and changes the map's
        # height, which the map does not report: the images of the other
        # layers would leave a strip empty.
        for signal in ("map", "unmap"):
            chart.connect(signal, self.layers.manager.resized)
        # Official warnings at the place (issue #21, docs/warnings.md).
        self.warning_line = WarningsButton()
        self.nowcast.append(self.warning_line)
        self.unknown_line = UnknownLine()
        self.nowcast.append(self.unknown_line)
        self.warnings = app.warnings
        self.warnings.connect("changed", self._on_warnings_changed)
        self.warnings.connect("notify::outdated", self._update_warnings)
        # Poll less often on a metered connection (issue #34).
        self.data_saver = app.data_saver
        self.data_saver.connect("notify::saving", self._on_data_saver)
        self._on_data_saver()

        # Breakpoints: only the last matching one applies.
        def breakpoint(condition, *setters, on_apply=None, on_unapply=None):
            point = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(condition))
            for widget, name, value in setters:
                point.add_setter(widget, name, value)
            if on_apply:
                point.connect("apply", on_apply)
            if on_unapply:
                point.connect("unapply", on_unapply)
            self.add_breakpoint(point)

        no_scale = (scale, "visible", False)
        no_chart = (self.nowcast.chart, "visible", False)
        collapsed = (self.split, "collapsed", True)
        to_map_shown = (to_map, "visible", True)
        # Short phone windows, portrait (360×500) and landscape (720×360).
        phone_short = (no_scale, no_chart, collapsed, to_map_shown)
        breakpoint(f"max-width: {SCALE_MIN_WIDTH}sp", no_scale)
        breakpoint(f"max-height: {CHART_MIN_HEIGHT}sp", no_scale, no_chart)
        breakpoint(f"max-width: {SIDEBAR_MIN_WIDTH}sp", no_scale, collapsed, to_map_shown)
        breakpoint(
            f"max-width: {SIDEBAR_MIN_WIDTH}sp and max-height: {CHART_MIN_HEIGHT}sp", *phone_short
        )
        # Phone in landscape (issue #107): the list is a page of its own
        # and the nowcast sits next to the map.
        breakpoint(
            f"max-height: {LANDSCAPE_MAX_HEIGHT}sp",
            *phone_short,
            on_apply=weakly(self._side.to_side),
            on_unapply=weakly(self._side.to_bar),
        )
        # Narrow and short, e.g. 360×400: the bar stays under the map (the
        # last matching breakpoint wins), without the legend and the sun
        # and wind, or the time bar would lie below the window's edge
        # (issue #151).
        breakpoint(
            f"max-width: {SIDEBAR_MIN_WIDTH}sp and max-height: {LEGEND_MIN_HEIGHT}sp",
            *phone_short,
            (legends, "visible", False),
            (self.details, "fits", False),
        )

        # Start with the default place (issue #40); recorded screenshots
        # keep the view of Germany.
        start = self.places.default
        if not start.has_position:
            start = self.places.own
        if start.has_position:
            self._select(start.id, centre=not demo_places, show=False)
        else:
            self._update_place()
        self.namer.request_unnamed()

        # Poll and animate only while the window can be seen.
        self._away = Away()
        self.connect("notify::suspended", self._update_active)
        self.connect("map", self._update_active)
        self.connect("unmap", self._update_active)
        self.source.start()

    def _on_unrealize(self, *_):
        # Not "destroy": GTK 4 emits it only when nothing holds the window.
        # The closer takes the nowcast from the window before that.
        GLib.idle_add(self._release, self.nowcast, priority=GLib.PRIORITY_DEFAULT)

    def _release(self, nowcast):
        """Let go of what outlives the closed window or would keep it: the
        application's warnings and data saver (notifications, issue #25),
        the workers, the portal and the helpers that hold its widgets."""
        if not closing.closed(self):
            return GLib.SOURCE_REMOVE
        # No warnings.hold(): "unmap" did it, and the next window may
        # already want them.
        self.warnings.disconnect_by_func(self._on_warnings_changed)
        self.warnings.disconnect_by_func(self._update_warnings)
        self.data_saver.disconnect_by_func(self._on_data_saver)
        self.source.set_active(False)
        for handler in (self._on_frames_changed, self._on_failed, self._update_banner):
            self.source.disconnect_by_func(handler)
        if isinstance(self.source, SourceSwitch):
            self.source.disconnect_by_func(self._on_provider)
        self.location.stop()
        self.location.disconnect_by_func(self._on_location)
        self.location.disconnect_by_func(self._on_location_failed)
        self.renderer.stop()
        nowcast.stop()
        self.places_rain.stop()
        self.namer.stop()
        self.layers.close()
        self._press.close()
        # The map holds handlers of the window, and these hold the map.
        del self.layers, self.places_rain
        del self._place_zoom, self._press, self._forward, self._page_toasts
        return GLib.SOURCE_REMOVE

    def _on_warnings_changed(self, *_):
        self._update_warnings()

    def _on_provider(self, source, _):
        self.map.get_license().set_extra_text(ATTRIBUTION[source.provider])

    def _on_data_saver(self, *_):
        saving = self.data_saver.saving
        self.source.set_metered(saving)
        self.warnings.set_metered(saving)

    def _update_active(self, *_):
        if closing.closed(self):
            return
        active = self.get_mapped() and not self.get_property("suspended")
        self.source.set_active(active)
        self.layers.set_active(active)
        self.warnings.hold("window", active)
        if active:
            self.details.refresh()
        # A forecast chosen a while ago would be read as the current rain.
        if self._away.update(active):
            self.layers.catch_up()
            self.timebar.show_now()
        if not active:
            self.timebar.set_playing(False)
            self.location.stop()
        elif self._location_wanted:
            self.location.start(self)

    # Radar frames

    def _on_frames_changed(self, source):
        self._entries = source.store.timeline()
        t0 = source.store.analysis_time
        self._update_subtitle()
        if self.layers.radar:
            self.timebar.set_frames(self._entries, t0)
        self.nowcast.set_frames(self._entries, t0)
        self.places_rain.set_frames(self._entries, t0)
        self.details.refresh()
        # Without data here the radar was switched to a source that has
        # none yet: that failed before, or its first request runs.
        self._set_failed(t0 is None and not self.source.loading)

    def _update_subtitle(self, *_):
        """ "Updated …" is about the layer the map shows (issue #92)."""
        if self.layers.radar:
            t0 = self.source.store.analysis_time
            text = f"Updated {clock(t0)}" if t0 else ""
        else:
            text = self.layers.updated_text()
        self._title.set_subtitle(text)

    def _is_rendered(self, index):
        if not self.layers.radar:
            return self.layers.ready(index)
        return self.renderer.get(self._entries[index]) is not None

    def _on_selected(self, timebar, index):
        if not self.layers.radar:
            self.nowcast.chart.set_selected(None)
            self.layers.selected(index, None)
            return
        self.nowcast.chart.set_selected(timebar.selected_time)
        self.layers.selected(index, self._entries[index].valid_time)
        rendered = self.renderer.get(self._entries[index])
        if rendered:
            self.radar_layer.set_frame(rendered.texture, rendered.bounds)
        # Render the selected frame first, then the ones playback needs next.
        n = len(self._entries)
        ahead = [(index + k) % n for k in range(CAPACITY - 1)]
        behind = [(index - 1) % n]
        self.renderer.request([self._entries[i] for i in ahead + behind])

    def _on_blend(self, timebar, index, fraction):
        if not self.layers.radar:
            return
        self.nowcast.chart.set_selected(timebar.selected_time)
        # Playback between two frames: crossfade their textures.
        rendered = self.renderer.get(self._entries[index])
        if not rendered:
            return
        following = None
        if fraction and index + 1 < len(self._entries):
            following = self.renderer.get(self._entries[index + 1])
        if following and following.bounds != rendered.bounds:
            following = None
        self.radar_layer.set_frame(
            rendered.texture, rendered.bounds, following and following.texture, fraction
        )

    def _on_rendered(self, name):
        if self.layers.radar and self._entries and self._entries[self.timebar.index].name == name:
            rendered = self.renderer.get(self._entries[self.timebar.index])
            self.radar_layer.set_frame(rendered.texture, rendered.bounds)
        return GLib.SOURCE_REMOVE

    def _update_banner(self, *_):
        state = radar_status.banner(
            self.source.store.analysis_time, self.source.stale, self._failed
        )
        self._banner.set_revealed(state is not None)
        if state:
            self._banner.set_title(state[0])
            self._banner.set_button_label(state[1])

    def _on_banner_clicked(self, *_):
        # Retry without data: back to "Loading" until the answer is in.
        self._set_failed(False)
        self._reload()

    def _reload(self, _=None):
        self.source.refresh()
        self.warnings.refresh()

    def _set_failed(self, failed):
        self._failed = failed and self.source.store.analysis_time is None
        if self.layers.radar and self.source.store.analysis_time is None:
            self.timebar.set_empty(radar_status.NO_DATA if self._failed else None)
        self.nowcast.set_failed(self._failed)
        self._update_banner()

    def add_toast(self, toast):
        """Show `toast` on the page in front (cirro/toasts.py)."""
        if not closing.closed(self):
            self._page_toasts.add_toast(toast)

    def show_toast(self, title):
        self.add_toast(Adw.Toast(title=title))

    def _on_failed(self, source, message, show):
        # No data at all is a state: banner and time bar, not a toast
        # that blocks the queue (Undo, "Location unavailable").
        self._set_failed(True)
        if show and not self._failed:
            self.show_toast(radar_status.RELOAD_FAILED)

    # Places: selection, pins and the nowcast (docs/places.md)

    def _install_actions(self):
        def add(name, callback, parameter="s"):
            action = Gio.SimpleAction.new(name, GLib.VariantType(parameter) if parameter else None)
            action.connect(
                "activate", lambda _, value: callback(value.unpack() if value is not None else None)
            )
            self.add_action(action)

        add("select-place", self._open)
        add("rename-place", self._rename)
        add("delete-place", self._delete)
        add("set-default-place", self._set_default)
        add("place-up", lambda place_id: self._reorder(place_id, -1))
        add("place-down", lambda place_id: self._reorder(place_id, 1))
        add("add-place", self._add_point, None)
        add("search", self._search, None)
        add("layers", lambda _: self.layers.present_picker(), None)
        add("add-place-search", self._add_from_search, None)
        add("add-current-location", self._add_current_location, None)
        add("add-place-on-map", self._start_pick, None)
        add("reload", self._reload, None)
        app = self.get_application()
        app.set_accels_for_action("win.search", ["<Control>f"])
        app.set_accels_for_action("win.layers", ["<Control>l"])
        app.set_accels_for_action("win.reload", ["<Control>r", "F5"])

    def _place(self, place_id):
        return self.places.get(place_id) if place_id else None

    def _select(self, place_id, centre=False, show=True):
        place = self._place(place_id)
        # While choosing a new place, pins and rows don't change the
        # selection.
        if place is None or self._picking:
            return
        self._point = None
        self.pins.show_point(None)
        self._selected = place.id
        self.pins.select(place.id)
        self.sidebar.select(place.id)
        if centre and place.has_position:
            self._place_zoom.go_to(place.latitude, place.longitude)
        if show:
            self.split.set_show_content(True)
        self._update_place()

    def _open(self, place_id):
        """A row of the list: the place on the map; the own location is
        searched for if it has no position yet."""
        self._select(place_id, centre=True)
        place = self._place(place_id)
        if place and place.own and not place.has_position and not self._picking:
            # After the page switch, so a failure's toast is on the map.
            self._find_own()

    def _show_point(self, name, latitude, longitude, centre=False):
        """An unsaved point: a search result."""
        self._point = (name, latitude, longitude)
        self._selected = None
        self.pins.select(None)
        self.sidebar.select(None)
        self.pins.show_point((latitude, longitude))
        if centre:
            self._place_zoom.go_to(latitude, longitude)
        self.split.set_show_content(True)
        self._update_place()

    def _on_places_changed(self, store):
        if self._selected and not self.places.get(self._selected):
            # The selected place was deleted.
            self._selected = None
            start = self.places.default
            if start.has_position:
                self._select(start.id, show=False)
                return
        self._update_place()

    def _update_place(self):
        """Header title, nowcast place and the place's actions."""
        menu = self._place_menu
        menu.remove_all()
        hint = None
        place = self._place(self._selected)
        if self._point:
            name, latitude, longitude = self._point
            title, label, position = name or "Selected Point", "Not saved", (latitude, longitude)
        elif place:
            title, position = place.title, place.position
            label = locating.label(place, self._live) if place.own else ""
            if place.own and not position:
                hint = locating.hint(self._searching)
            target = GLib.Variant("s", place.id)
            items = [("_Rename…", "win.rename-place")]
            if place is not self.places.default:
                items.append(("Set as _Default", "win.set-default-place"))
            if not place.own:
                items.append(("_Delete", "win.delete-place"))
            for text, action in items:
                item = Gio.MenuItem.new(text, None)
                item.set_action_and_target_value(action, target)
                menu.append_item(item)
        else:
            title, label, position = "Weather Radar", "", None
        if self._picking:
            # The nowcast of the place selected before says nothing
            # about the one being chosen.
            label, position, hint = "", None, PICK_HINT
        self._place_actions.set_visible(menu.get_n_items() > 0 and not self._picking)
        self._title.set_title(title)
        self._content.set_title(title)
        self.nowcast.set_place(position, label, unsaved=bool(self._point), hint=hint)
        self.details.set_place(position)
        if position and isinstance(self.source, SourceSwitch):
            self.source.set_provider(provider.for_point(*position))
        self._position = position
        self._update_warnings()

    def _update_warnings(self, *_):
        """Warnings at the selected position and in the places list."""
        if not hasattr(self, "warnings"):
            return
        source, now = self.warnings, warning_text.now()
        found = cap.at_point(source.warnings, *self._position, now) if self._position else []
        as_of = unknown = ""
        if source.outdated:
            if source.checked:
                as_of = warning_text.as_of(source.checked, now)
            # DWD warns for Germany: nothing is missing in Denmark.
            if self._position and not found and provider.for_point(*self._position) == "dwd":
                lat, lon = self._position
                checked = source.checked
                expired = bool(checked and cap.at_point(source.warnings, lat, lon, checked))
                unknown = warning_text.none_known(checked, now, expired)
        self.warning_line.set_warnings(found, self._position, as_of)
        self.unknown_line.set_text_or_hide(unknown)
        self.sidebar.set_warnings(cap.per_place(source.warnings, self.places, now))

    # Place actions

    def _add_point(self, _):
        if not self._point:
            return
        name, latitude, longitude = self._point
        place = self.places.add(latitude, longitude, default_name=name)
        if not name:
            self.namer.request(place)
        self._select(place.id)

    def _add_at(self, latitude, longitude):
        place = self.places.add(latitude, longitude)
        self.namer.request(place)
        self._select(place.id)

    def _search(self, _=None, title="Search Places", chosen=None):
        dialog = SearchDialog(
            GEOCODER,
            title=title,
            placeholder="City or town",
            hint="Enter a city or town and press Enter",
        )
        dialog.connect(
            "chosen",
            chosen or (lambda _, name, lat, lon: self._show_point(name, lat, lon, centre=True)),
        )
        dialog.present(self)

    def _add_from_search(self, _):
        def chosen(dialog, name, latitude, longitude):
            place = self.places.add(latitude, longitude, default_name=name)
            self._select(place.id, centre=True)

        self._search(title="Add Place", chosen=chosen)

    def _add_current_location(self, _):
        """A saved place at the own location; waits for a fix if there is
        none from this session."""
        if self._live:
            self._add_own_position()
        else:
            self._add_on_fix = True
            self._start_location()

    def _add_own_position(self):
        own = self.places.own
        place = self.places.add(own.latitude, own.longitude, default_name=own.default_name)
        if not place.default_name:
            self.namer.request(place)
        self._select(place.id, centre=True)

    def _start_pick(self, _):
        """Choose a new place: the map pans under a fixed pin."""
        self._picking = True
        self._update_place()
        self.pins.select(None)
        self.split.set_show_content(True)
        self._crosshair.set_visible(True)
        self._header.set_visible(False)
        self._map_buttons.set_visible(False)
        self._pick_header.set_visible(True)

    def _finish_pick(self):
        viewport = self.map.get_viewport()
        place = self.places.add(viewport.get_latitude(), viewport.get_longitude())
        self.namer.request(place)
        self._end_pick()
        self._select(place.id)

    def _end_pick(self):
        self._picking = False
        self._update_place()
        self.pins.select(self._selected)
        self._crosshair.set_visible(False)
        self._pick_header.set_visible(False)
        self._header.set_visible(True)
        self._map_buttons.set_visible(True)

    def _rename(self, place_id):
        place = self._place(place_id)
        if place is None:
            return
        entry = Adw.EntryRow(
            title="Name", text=place.custom_name or place.title, activates_default=True
        )
        names = Gtk.ListBox(css_classes=["boxed-list"], selection_mode=Gtk.SelectionMode.NONE)
        names.append(entry)
        dialog = Adw.AlertDialog(
            heading="Rename Place",
            extra_child=names,
            default_response="rename",
            close_response="cancel",
        )
        dialog.add_response("cancel", "_Cancel")
        if place.custom_name:
            dialog.add_response("reset", "_Use Default Name")
        dialog.add_response("rename", "_Rename")
        dialog.set_response_appearance("rename", Adw.ResponseAppearance.SUGGESTED)
        dialog.connect("response", lambda _, response: self._renamed(place, response, entry))
        dialog.present(self)
        entry.grab_focus()

    def _renamed(self, place, response, entry):
        if response == "rename":
            name = " ".join(entry.get_text().split())
            # The default name itself is no custom name.
            place.custom_name = "" if name == place.default_name else name
        elif response == "reset":
            place.custom_name = ""

    def _delete(self, place_id):
        place = self._place(place_id)
        if place is None or place.own:
            return
        title = place.title
        position = self.places.remove(place)
        toast = Adw.Toast(button_label="_Undo")
        set_text(toast, f"“{title}” deleted", chars=CHARS_WITH_BUTTON)
        toast.connect("button-clicked", lambda *_: self.places.restore(place, position))
        self._page_toasts.add_toast(toast)

    def _set_default(self, place_id):
        place = self._place(place_id)
        if place:
            self.places.default = place

    def _reorder(self, place_id, step):
        place = self._place(place_id)
        if place:
            self.places.reorder(place, self.places.index(place) + step)

    # Own location

    def _on_locate(self, *_):
        own = self.places.own
        nothing_selected = self._selected is None and self._point is None
        if own.has_position or nothing_selected:
            # The last known position until the fix arrives; without one
            # a place selected before stays until then.
            self._select(own.id, centre=True)
        self._find_own()

    def _find_own(self):
        """Go to the own location on the first fix of this session."""
        if not self._live:
            self._centre_on_fix = True
        self._start_location()

    def _start_location(self):
        self._location_wanted = True
        # Before the start, which may fail at once.
        self._show_searching()
        self.location.start(self)

    @property
    def _searching(self):
        """Whether the user waits for the first fix. Following the own
        location from launch on is no search."""
        return self._centre_on_fix or self._add_on_fix

    def _show_searching(self):
        self._map_buttons.set_searching(self._searching)
        self.sidebar.set_searching(self._searching)
        self._update_place()

    def _on_location(self, location, latitude, longitude, accuracy):
        own = self.places.own
        if self.places.update_own(latitude, longitude):
            self.namer.request(own)
        if not self._live:
            self._live = True
            self.pins.set_live(True)
        if self._selected is None and self._point is None:
            self._select(own.id, show=False)
        if self._centre_on_fix:
            self._centre_on_fix = False
            self._select(own.id, centre=True)
        if self._add_on_fix:
            self._add_on_fix = False
            self._add_own_position()
        self._show_searching()

    def _on_location_failed(self, location, message):
        # The own pin keeps its last known position.
        self._location_wanted = False
        if self._searching:
            self._centre_on_fix = self._add_on_fix = False
            self._show_searching()
            self._page_toasts.add_toast(locating.failed_toast(message))
