"""The main window: the map with the radar, the bar below it and the
list of places (docs/radar-architecture.md, docs/places.md).

This file ties the window's parts together; each part has its own file:

- radar_view.py: the radar's frames on the map, and no data
- timeline.py: whether the time bar shows the radar or a map layer
- place_selection.py: which place the window is about
- place_actions.py: add, rename, delete, reorder places
- place_panel.py: the bar's part about the selected place
- actions.py: the `win.` actions
- place_pick.py: choosing a new place on the map
- own_location.py, own_state.py: the own location and its search
- widgets.py: the widgets and how they are packed
- breakpoints.py: what gives way on a small window"""

import logging
import os
from pathlib import Path

import gi

gi.require_version("Shumate", "1.0")
from gi.repository import Adw, GLib, GObject  # noqa: E402
from phosh_toolkit import closing  # noqa: E402
from phosh_toolkit.location import Location  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro import provider, radar_source  # noqa: E402
from cirro.attribution import MapAttribution  # noqa: E402
from cirro.back_to_now import Away  # noqa: E402
from cirro.dmi_source import DmiSource  # noqa: E402
from cirro.forward_swipe import ForwardSwipe  # noqa: E402
from cirro.frames import FrameStore  # noqa: E402
from cirro.layers.control import LayerControl  # noqa: E402
from cirro.map_press import MapPress  # noqa: E402
from cirro.namer import Namer  # noqa: E402
from cirro.places import PlaceStore  # noqa: E402
from cirro.places_rain import PlacesRain  # noqa: E402
from cirro.radar_source import RadarSource  # noqa: E402
from cirro.source_switch import SourceSwitch  # noqa: E402
from cirro.toasts import PageToasts  # noqa: E402
from cirro.window import actions, breakpoints, place_pick, widgets  # noqa: E402
from cirro.window.own_location import OwnLocation  # noqa: E402
from cirro.window.own_state import OwnState  # noqa: E402
from cirro.window.place_actions import PlaceActions  # noqa: E402
from cirro.window.place_selection import PlaceSelection  # noqa: E402
from cirro.window.radar_view import RadarView  # noqa: E402
from cirro.window.timeline import Timeline  # noqa: E402

log = logging.getLogger(__name__)

# The own location is reported from moves of 200 m on; finer steps do
# not matter on the radar's 1 km grid.
LOCATION_DISTANCE_M = 200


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

        # What the window shows comes first; the widgets and the parts
        # below are built around it.
        # Official warnings (issue #21, docs/warnings.md) and the data
        # saver (issue #34) are the application's.
        self.warnings = app.warnings
        self.data_saver = app.data_saver
        # Places (docs/places.md). Recorded places for screenshots are
        # read only and never looked up.
        demo_places = os.environ.get("CIRRO_DEMO_PLACES")
        if demo_places:
            self.places = PlaceStore(demo_places, read_only=True)
        else:
            self.places = PlaceStore()
        self.namer = Namer(self.places, enabled=not demo_places)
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
        self.location = Location(LOCATION_DISTANCE_M)

        built = widgets.build(self.places, live=not demo)
        self._take(built, live=not demo)
        self._build_parts()
        actions.install(self)
        breakpoints.install(
            self,
            self.map.get_scale(),
            self.map.get_license(),
            self.nowcast.chart,
            self.split,
            built.to_map,
            self._side,
            built.legends,
            self.details,
        )

        self.source.connect("notify::provider", self._on_provider)
        # Reload is in the main menu: the header has no room for it on
        # the phone next to the places' buttons.
        self.source.bind_property(
            "loading",
            self.lookup_action("reload"),
            "enabled",
            GObject.BindingFlags.SYNC_CREATE | GObject.BindingFlags.INVERT_BOOLEAN,
        )
        self._warning_handlers = [
            self.warnings.connect(signal, self._update_warnings)
            for signal in ("changed", "notify::outdated")
        ]
        # Poll less often on a metered connection (issue #34).
        self.data_saver.connect("notify::saving", self._on_data_saver)
        self._on_data_saver()

        # Start with the default place (issue #40); recorded screenshots
        # keep the view of Germany.
        start = self.places.default
        if not start.has_position:
            start = self.places.own
        if start.has_position:
            self.selection.select(start.id, centre=not demo_places, show=False)
        else:
            self.selection.update()
        self.namer.request_unnamed()

        # Poll and animate only while the window can be seen.
        self._away = Away()
        self.connect("notify::suspended", self._update_active)
        self.connect("map", self._update_active)
        self.connect("unmap", self._update_active)
        self.source.start()

    # Widgets and parts

    def _take(self, widgets, live):
        """Keep the widgets the window works on (cirro/window/widgets.py)
        and make what is no widget but belongs to them."""
        self._title = widgets.title
        self._header = widgets.header
        self._banner = widgets.banner
        self.map = widgets.map
        self._place_zoom = widgets.place_zoom
        self.radar_layer = widgets.radar_layer
        self.pins = widgets.pins
        self._map_buttons = widgets.map_buttons
        self._crosshair = widgets.crosshair
        self._toasts = widgets.map_toasts
        self.timebar = widgets.timebar
        self._place_panel = widgets.place_panel
        self.nowcast = widgets.place_panel.nowcast
        self.details = widgets.place_panel.details
        self.warning_line = widgets.place_panel.warning_line
        self.unknown_line = widgets.place_panel.unknown_line
        self._view = widgets.view
        self._side = widgets.side
        self.sidebar = widgets.sidebar
        self._content = widgets.content
        self.split = widgets.split
        self.set_content(self.split)
        widgets.to_map.connect("clicked", weakly(self._show_map))
        self.sidebar.connect("activated", lambda _, place_id: self.open_place(place_id))
        self.places_rain = PlacesRain(self.places, self.sidebar.set_rain)
        self._page_toasts = PageToasts(self.split, self._toasts, widgets.list_toasts)
        self._forward = ForwardSwipe(self.split)

        # Source note at the data; the full alteration note is in the
        # About dialog (docs/data-sources.md, licences and attribution).
        self._attribution = MapAttribution(self.map.get_license())
        # DWD map layers besides the radar (docs/map-layers.md).
        self.layers = LayerControl(
            self.map,
            self.radar_layer,
            self.pins,
            self.timebar,
            widgets.radar_legend,
            widgets.legends,
            self._toasts,
            persist=live,
            attribution=self._attribution,
        )
        # Thumb reach: at the end of the time bar, in the bottom bar.
        self.timebar.append(self.layers.button)
        # GTK widgets don't notify their own size: the images of the
        # layers follow the window's.
        resized = self.layers.manager.resized
        for prop in ("default-width", "default-height", "maximized", "fullscreened"):
            self.connect(f"notify::{prop}", weakly(resized))
        self.connect("map", weakly(resized))
        # The chart comes and goes with the rain and changes the map's
        # height, which the map does not report: the images of the other
        # layers would leave a strip empty.
        for signal in ("map", "unmap"):
            self.nowcast.chart.connect(signal, resized)

    def _build_parts(self):
        """The window's parts, each with what it works on."""
        show_map = weakly(self._show_map)
        self.radar = RadarView(
            self.source,
            self.timebar,
            self.radar_layer,
            self.nowcast,
            self.places_rain,
            self.details,
            self._banner,
            weakly(self.reload),
            weakly(self.show_toast),
        )
        self.timeline = Timeline(
            self.timebar, self.radar, self.layers, self.nowcast.chart, self._title
        )
        self._own_state = OwnState()
        self.selection = PlaceSelection(
            self.places,
            self.pins,
            self.sidebar,
            self._place_zoom,
            self._own_state,
            show_map,
            weakly(self._show_place),
        )
        self.pick = place_pick.PlacePick(
            self.map.get_viewport(),
            self.places,
            self.namer,
            self.selection,
            self.pins,
            self._crosshair,
            self._header,
            self._map_buttons,
            show_map,
        )
        self._view.add_top_bar(self.pick.header)
        self.place_actions = PlaceActions(
            self, self.places, self.namer, self.selection, self._page_toasts
        )
        self.own_location = OwnLocation(
            self.location,
            self,
            self.places,
            self.namer,
            self.pins,
            self.selection,
            self._own_state,
            self._map_buttons,
            self.sidebar,
            self._page_toasts,
            self.place_actions.add_here,
        )
        # Long press or right click: add a place there, or show its rain
        # (issue #51).
        selection, actions = self.selection, self.place_actions
        self._press = MapPress(
            self.map.get_map(), self.map.get_viewport(), lambda: not selection.picking
        )
        self._press.connect("add", lambda _, lat, lon: actions.add_at(lat, lon))
        self._press.connect("show", lambda _, lat, lon: selection.show_point(None, lat, lon))

    # What the application asks for

    def reload(self, _=None):
        """The radar and the warnings, now."""
        self.source.refresh()
        self.warnings.refresh()

    def set_speed(self, speed):
        """The radar's playback speed factor."""
        self.timebar.set_speed(speed)

    def step_time(self, frames):
        """`frames` entries later on the time bar, earlier if negative."""
        self.timebar.step(frames)

    def show_places(self):
        """The list of places; on the phone its own page."""
        self.split.set_show_content(False)

    def show_layer_picker(self):
        self.layers.present_picker(self)

    def show_layer(self, spec):
        """`id` or `id:variant` of a map layer, "radar" for the radar."""
        self.layers.show_layer(spec)

    def add_toast(self, toast):
        """Show `toast` on the page in front (cirro/toasts.py)."""
        if not closing.closed(self):
            self._page_toasts.add_toast(toast)

    def show_toast(self, title):
        self.add_toast(Adw.Toast(title=title))

    # While the window is open, and after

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
        self.own_location.set_active(active)

    def _on_unrealize(self, *_):
        # Not "destroy": GTK 4 emits it only when nothing holds the window.
        # The closer takes the widgets from the window before that.
        GLib.idle_add(self._release, self.nowcast, self.details, priority=GLib.PRIORITY_DEFAULT)

    def _release(self, nowcast, details):
        """Let go of what outlives the closed window or would keep it: the
        application's warnings and data saver (notifications, issue #25),
        the workers, the portal and the parts that hold its widgets."""
        if not closing.closed(self):
            return GLib.SOURCE_REMOVE
        # No warnings.hold(): "unmap" did it, and the next window may
        # already want them.
        for handler in self._warning_handlers:
            self.warnings.disconnect(handler)
        self.data_saver.disconnect_by_func(self._on_data_saver)
        self.source.set_active(False)
        self.source.disconnect_by_func(self._on_provider)
        for part in (self.timeline, self.radar, self.own_location, self.selection):
            part.release()
        nowcast.stop()
        details.stop()
        self.places_rain.stop()
        self.namer.stop()
        self.layers.close()
        self._press.close()
        # The map holds handlers of the window, and these hold the map.
        del self.layers, self.places_rain
        del self._place_zoom, self._press, self._forward, self._page_toasts
        del self.timeline, self.radar, self.own_location, self.selection
        del self.pick, self.place_actions, self._place_panel
        return GLib.SOURCE_REMOVE

    def _on_provider(self, source, _):
        self._attribution.set_provider(source.provider)

    def _on_data_saver(self, *_):
        saving = self.data_saver.saving
        self.source.set_metered(saving)
        self.warnings.set_metered(saving)

    # The selected place (cirro/window/place_selection.py)

    def _show_map(self, *_):
        self.split.set_show_content(True)

    def open_place(self, place_id):
        """A row of the list: the place on the map; the own location is
        searched for if it has no position yet."""
        self.selection.select(place_id, centre=True)
        place = self.selection.place(place_id)
        if place and place.own and not place.has_position and not self.selection.picking:
            # After the page switch, so a failure's toast is on the map.
            self.own_location.find()

    def _show_place(self, shown):
        """Header title, nowcast place and the place's actions."""
        self._title.set_title(shown.title)
        self._content.set_title(shown.title)
        self._place_panel.show(shown)
        if shown.position:
            self.source.set_provider(provider.for_point(*shown.position))
        self._update_warnings()

    def _update_warnings(self, *_):
        """Warnings at the selected position and in the places list."""
        self._place_panel.show_warnings(self.warnings, self.sidebar)
