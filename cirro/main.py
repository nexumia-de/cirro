import gc
import logging
import os
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Shumate", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Shumate  # noqa: E402
from phosh_toolkit import feedback, http, style, whats_new  # noqa: E402

from cirro import (  # noqa: E402
    APP_ID,
    NAME,
    NIGHTLY,
    REPO,
    USER_AGENT,
    VERSION_LABEL,
    about,
    decoding,
)
from cirro.data_saver import DataSaver, load_enabled, save_enabled  # noqa: E402
from cirro.notify import background  # noqa: E402
from cirro.notify.watcher import Watcher  # noqa: E402
from cirro.playback_speed import load_speed, save_speed  # noqa: E402
from cirro.preferences import STYLE_KEY, PreferencesDialog  # noqa: E402
from cirro.settings_file import load_bool, load_string, save_bool  # noqa: E402
from cirro.warnings.source import WarningSource  # noqa: E402
from cirro.window import Window  # noqa: E402

# The release notes of a run from the source tree; the installed app
# reads its installed metainfo.
SOURCE_METAINFO = Path(__file__).resolve().parent.parent / "data" / "de.nexumia.Cirro.metainfo.xml"


SHORTCUTS = {
    "app.quit": ["<Control>q"],
    "app.preferences": ["<Control>comma"],
    "app.step-time(1)": ["<Control>Right"],
    "app.step-time(-1)": ["<Control>Left"],
    "win.search": ["<Control>f"],
    "win.layers": ["<Control>l"],
    "win.reload": ["<Control>r", "F5"],
}


class Application(Adw.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        # --background: started at login for notifications, no window
        # until the user opens the app (issue #25).
        self.add_main_option(
            "background",
            0,
            GLib.OptionFlags.NONE,
            GLib.OptionArg.NONE,
            "Start without a window, for notifications",
            None,
        )
        self._background_start = False
        self._held = False
        self.warnings = None
        self.data_saver = None
        self.watcher = None
        about_ = Gio.SimpleAction.new("about", None)
        about_.connect("activate", self._on_about)
        self.add_action(about_)
        quit_ = Gio.SimpleAction.new("quit", None)
        quit_.connect("activate", lambda *_: self.quit())
        self.add_action(quit_)
        # app.step-time(n): show the radar n frames (of 5 min) later, or
        # earlier if n < 0. An app action rather than win.: GTK exports
        # only these on D-Bus, where screenshots activate them.
        step = Gio.SimpleAction.new("step-time", GLib.VariantType("i"))
        step.connect("activate", self._on_step_time)
        self.add_action(step)
        # app.playback-speed(f): radar playback speed factor (playback_speed.SPEEDS),
        # set in the preferences, kept across starts.
        speed = Gio.SimpleAction.new_stateful(
            "playback-speed", GLib.VariantType("d"), GLib.Variant("d", load_speed())
        )
        speed.connect("change-state", self._on_playback_speed)
        self.add_action(speed)
        # app.save-mobile-data(b): poll less often on metered connections.
        saver = Gio.SimpleAction.new_stateful(
            "save-mobile-data", None, GLib.Variant("b", load_enabled())
        )
        saver.connect("change-state", self._on_save_mobile_data)
        self.add_action(saver)
        # app.notifications(b): warnings and rain at the default place,
        # also with the window closed.
        notify = Gio.SimpleAction.new_stateful(
            "notifications", None, GLib.Variant("b", load_bool("notifications", "enabled", False))
        )
        notify.connect("change-state", self._on_notifications)
        self.add_action(notify)
        preferences = Gio.SimpleAction.new("preferences", None)
        preferences.connect("activate", self._on_preferences)
        self.add_action(preferences)
        # app.show-places: the list of places; on the phone its own page.
        places = Gio.SimpleAction.new("show-places", None)
        places.connect("activate", self._on_show_places)
        self.add_action(places)
        # app.layers: the layer picker; app.show-layer("id:variant"): show
        # a map layer (base or overlay, "radar" for the radar), for
        # screenshots and testing (docs/map-layers.md).
        layers = Gio.SimpleAction.new("layers", None)
        layers.connect("activate", lambda *_: self._window_call(lambda w: w.show_layer_picker()))
        self.add_action(layers)
        show_layer = Gio.SimpleAction.new("show-layer", GLib.VariantType("s"))
        show_layer.connect(
            "activate",
            lambda _, value: self._window_call(lambda w: w.show_layer(value.unpack())),
        )
        self.add_action(show_layer)
        # app.report-problem: issue through the user's token or GitHub's form
        # (phosh-toolkit docs/feedback.md); the token is kept in the keyring.
        feedback.install(
            self,
            repo=REPO,
            app_name=NAME,
            version=VERSION_LABEL,
            client=http.Client(USER_AGENT),
        )
        # app.whats-new: what the last updates brought; do_activate shows
        # a toast after an update (docs/release-channels.md).
        self.whats_new = whats_new.install(self, source=SOURCE_METAINFO)
        self.install_shortcuts()

    def install_shortcuts(self):
        """The window's as well: its main menu shows only the shortcuts
        set before the menu is built."""
        for action, keys in SHORTCUTS.items():
            self.set_accels_for_action(action, keys)

    def do_startup(self):
        Adw.Application.do_startup(self)
        # Map tile requests (OSM tile policy: identify the application).
        Shumate.set_user_agent(USER_AGENT)
        # Accent colour (docs/design.md) and pin sizes (docs/places.md, pins).
        css = Gtk.CssProvider()
        css.load_from_path(str(Path(__file__).with_name("style.css")))
        Gtk.StyleContext.add_provider_for_display(
            Gdk.Display.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        # Follow System, Light or Dark, chosen in the preferences.
        style.apply(load_string(*STYLE_KEY, "system"))
        # Running from the source tree: the icons are not installed.
        icons = Path(__file__).resolve().parent.parent / "data" / "icons"
        if icons.is_dir():
            Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(str(icons))

    def do_handle_local_options(self, options):
        self._background_start = options.contains("background")
        return -1

    def _shared(self):
        """Warnings and the data saver, shared by the window and the
        notifications."""
        if self.warnings is None:
            self.data_saver = DataSaver(load_enabled())
            self.warnings = WarningSource(live=not os.environ.get("CIRRO_DEMO_DATA"))
            self.watcher = Watcher(self, self.warnings, self.data_saver)
            if self.lookup_action("notifications").get_state().unpack():
                self._set_watching(True)

    def _set_watching(self, on):
        if on:
            self.watcher.start()
            if not self._held:
                self.hold()  # keep running after the window closes
                self._held = True
        else:
            self.watcher.stop()
            if self._held:
                self.release()
                self._held = False

    def _on_notifications(self, action, value):
        on = value.unpack()
        if not on:
            action.set_state(value)
            save_bool("notifications", "enabled", False)
            self._set_watching(False)
            background.request(self.props.active_window, False, lambda _: None)
            return

        def answered(allowed):
            action.set_state(GLib.Variant("b", allowed))
            save_bool("notifications", "enabled", allowed)
            self._set_watching(allowed)
            if not allowed and self.props.active_window:
                self.props.active_window.show_toast(
                    "Notifications need permission to run in the background"
                )

        background.request(self.props.active_window, True, answered)

    def do_activate(self):
        self._shared()
        if self._background_start:
            # Login start: wait in the background (the watcher holds the
            # app) until a notification or the launcher opens the window.
            self._background_start = False
            if self._held:
                return
        window = self.props.active_window
        if window is None:
            window = Window(self)
            window.set_speed(self.lookup_action("playback-speed").get_state().unpack())
            if NIGHTLY:
                # libadwaita's striped header bar for development builds.
                window.add_css_class("devel")
        window.present()
        # Not on a login start, which returns above: nobody would see it.
        self.whats_new.announce(window.add_toast)

    def _window_call(self, function):
        if self.props.active_window:
            function(self.props.active_window)

    def _on_step_time(self, action, frames):
        if self.props.active_window:
            self.props.active_window.step_time(frames.unpack())

    def _on_preferences(self, *_):
        window = self.props.active_window
        if window:
            PreferencesDialog(
                window.places,
                self.lookup_action("playback-speed"),
                self.lookup_action("save-mobile-data"),
                self.lookup_action("notifications"),
            ).present(window)

    def _on_show_places(self, *_):
        if self.props.active_window:
            self.props.active_window.show_places()

    def _on_save_mobile_data(self, action, value):
        action.set_state(value)
        save_enabled(value.unpack())
        # The application's own, which the windows and the notifications
        # share: also without a window.
        if self.data_saver is not None:
            self.data_saver.set_enabled(value.unpack())

    def _on_playback_speed(self, action, value):
        action.set_state(value)
        save_speed(value.unpack())
        if self.props.active_window:
            self.props.active_window.set_speed(value.unpack())

    def _on_about(self, *_):
        about.present(self.props.active_window, SOURCE_METAINFO)


def main(argv):
    # CIRRO_DEBUG=1 logs downloads, render timings, memory and CPU time
    # (docs/radar-architecture.md, measuring on the phone).
    logging.basicConfig(format="cirro: %(name)s: %(message)s")
    if os.environ.get("CIRRO_DEBUG"):
        for name in ("cirro", "phosh_toolkit.geocode", "phosh_toolkit.services"):
            logging.getLogger(name).setLevel(logging.DEBUG)
    status = Application().run(argv)
    # Also covers a quit while h5py is still being imported, before
    # cirro/radar.py has registered its exit handler.
    decoding.stop()
    # The window that was closed last is empty, but its Python objects still
    # refer to each other. Freed while Python shuts down, they make PyGObject
    # print "Error in sys.excepthook" (docs/radar-architecture.md).
    gc.collect()
    return status
