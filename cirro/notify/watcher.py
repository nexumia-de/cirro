"""Checks the default place for new warnings and rain starting soon and
sends notifications, while the app runs, with or without a window
(docs/notifications.md). Rain every 15 min (30 when saving mobile data),
warnings when the shared CAP source changes."""

import json
import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

from gi.repository import Gio, GLib, GObject

from cirro.notify import alerts, rain
from cirro.places import PlaceStore
from cirro.polling import Job, Timer
from cirro.set_aside import set_aside
from cirro.warnings import cap

log = logging.getLogger(__name__)

RAIN_EVERY = timedelta(minutes=15)
RAIN_EVERY_METERED = timedelta(minutes=30)
STATE = Path(GLib.get_user_cache_dir()) / "cirro" / "notified.json"
# Identifiers worth remembering: more than are ever in force at one place.
REMEMBERED = 500


def load_state(path=STATE):
    try:
        data = json.loads(path.read_text())
        if not isinstance(data, dict):
            raise ValueError("not an object")
    except FileNotFoundError:
        return alerts.State()
    except (OSError, ValueError, RecursionError) as error:
        log.warning("%s unreadable, starting without it: %s", path, error)
        set_aside(path)
        return alerts.State()
    identifiers = data.get("warnings", [])
    if not isinstance(identifiers, list):
        log.warning("%s: the notified warnings are not a list, forgetting them", path)
        set_aside(path, copy=True)
        identifiers = []
    return alerts.State(
        dict.fromkeys(item for item in identifiers if isinstance(item, str)),
        data.get("raining_soon") is True,
    )


def save_state(state, path=STATE):
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        warnings = list(state.warnings)[-REMEMBERED:]
        path.write_text(json.dumps({"warnings": warnings, "raining_soon": state.raining_soon}))
    except OSError as error:
        log.warning("cannot save %s: %s", path, error)


class Watcher(GObject.Object):
    def __init__(self, app, warnings, data_saver, places=None):
        """`warnings`: the application's WarningSource; `places()` returns
        the place store, read from disk on every check by default, so the
        window's changes count."""
        super().__init__()
        self._app = app
        self._places = places or (lambda: PlaceStore(read_only=True))
        self._warnings = warnings
        self._saver = data_saver
        self._state = load_state()
        self._running = False
        # Not GLib's function itself: the tests replace this module's GLib.
        self._timer = Timer(self._check_rain, add=lambda *args: GLib.timeout_add_seconds(*args))
        self._checking = Job("rain-check", self._rain_checked)
        warnings.connect("changed", lambda *_: self._check_warnings())

    @property
    def running(self):
        return self._running

    def start(self):
        if self._running:
            return
        self._running = True
        self._warnings.hold("notify", True)
        self._check_warnings()
        self._check_rain()

    def stop(self):
        self._running = False
        self._warnings.hold("notify", False)
        self._timer.cancel()

    def _place(self):
        """(name, latitude, longitude) of the default place, or None."""
        store = self._places()
        place = store.default
        if not place.has_position:
            place = store.own
        if not place.has_position:
            return None
        return place.title, place.latitude, place.longitude

    def _send(self, key, title, body):
        notification = Gio.Notification.new(title)
        notification.set_body(body)
        notification.set_default_action("app.activate")
        self._app.send_notification(key, notification)

    def _check_warnings(self):
        place = self._place()
        if not self._running or place is None:
            return
        name, latitude, longitude = place
        found = cap.at_point(self._warnings.warnings, latitude, longitude, datetime.now(UTC))
        for warning in alerts.new_warnings(found, self._state):
            title, body = alerts.warning_text(warning, name)
            self._send(f"warning-{warning.identifier}", title, body)
        save_state(self._state)

    def _check_rain(self):
        place = self._place()
        if place is not None:
            self._checking.start(_rain_at, *place)
        self._timer.start(RAIN_EVERY_METERED if self._saver.saving else RAIN_EVERY)

    def _rain_checked(self, answer):
        name, series = answer or (None, None)
        if series and self._running:  # not switched off meanwhile
            now = datetime.now(UTC)
            minutes = rain.starts_in(series, now)
            dry = all(rate < rain.RAIN for _, rate in series)
            if alerts.rain_due(minutes, dry, self._state):
                title, body = alerts.rain_text(minutes, name)
                self._send("rain", title, body)
            save_state(self._state)


def _rain_at(name, latitude, longitude):
    """(name, the series of rain there or None); runs in the worker."""
    try:
        return name, rain.fetch_series(latitude, longitude)
    except Exception as error:  # network, server
        log.warning("rain check: %s", error)
        return name, None
