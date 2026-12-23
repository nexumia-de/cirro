"""A line below the nowcast about the selected place: sunrise and
sunset (computed locally, issue #54) and the wind measured at the
nearest DWD station within 50 km (issue #59). It stays one line, so the
map keeps its size; a tap shows the details (issue #148)."""

import logging
import threading
from datetime import UTC, datetime, timedelta

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import GLib, GObject, Gtk, Pango  # noqa: E402

from cirro import sun, wind  # noqa: E402
from cirro.layers import wfs, wms  # noqa: E402
from cirro.timebar import clock  # noqa: E402

log = logging.getLogger(__name__)

WIND_LAYER, WIND_FIELD = "RBSN_FF", "SPEED"
WITHIN_KM = 50
# An older measurement is not the wind of now: only the popover, which
# says when it was measured, still shows it.
CURRENT = timedelta(hours=3)
# Measurements are hourly; look again this often, and after a failure.
REFRESH = timedelta(minutes=20)
RETRY = timedelta(minutes=5)


def sun_text(latitude, longitude, day):
    rise, set_ = sun.sun_times(latitude, longitude, day)
    if rise == "day":
        return "No sunset today"
    if rise == "night":
        return "No sunrise today"
    return f"Sunrise {clock(rise)} · Sunset {clock(set_)}"


def sun_short(latitude, longitude, day):
    rise, set_ = sun.sun_times(latitude, longitude, day)
    if set_ is None:
        return sun_text(latitude, longitude, day)
    return f"Sun ↑ {clock(rise)} ↓ {clock(set_)}"


def wind_text(stations, latitude, longitude, measured):
    """The wind in words and, on a second line, where and when it was
    measured; None without a station nearby."""
    station, km = wfs.nearest(stations, latitude, longitude, WITHIN_KM)
    if station is None:
        return None
    where = f"{station.name}, {km:.0f} km away" if km >= 1 else station.name
    return (
        f"Wind {wind.describe(station.value, station.direction)}\n"
        f"Measured at {clock(measured)} in {where}"
    )


def wind_short(stations, latitude, longitude):
    station, _ = wfs.nearest(stations, latitude, longitude, WITHIN_KM)
    return station and f"Wind {wind.short(station.value, station.direction)}"


def latest_wind():
    """(stations, measurement time) of the newest hour."""
    caps = wms.fetch_capabilities(WIND_LAYER)
    measured = caps.axis.last
    return wfs.fetch(WIND_LAYER, WIND_FIELD, measured), measured


class PlaceDetails(Gtk.MenuButton):
    # False hides the line on a short window, whatever the place.
    fits = GObject.Property(type=bool, default=True)

    def __init__(self, live=True):
        """`live`: fetch the wind (not with recorded demo data)."""
        self._line = Gtk.Label(
            xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["caption", "dimmed"]
        )
        self._words = Gtk.Label(
            xalign=0,
            wrap=True,
            max_width_chars=36,
            margin_top=6,
            margin_bottom=6,
            margin_start=6,
            margin_end=6,
        )
        super().__init__(
            child=self._line,
            popover=Gtk.Popover(child=self._words),
            always_show_arrow=True,
            direction=Gtk.ArrowType.UP,
            has_frame=False,
            halign=Gtk.Align.START,
            css_classes=["cirro-details"],
            tooltip_text="Sun and Wind",
            visible=False,
        )
        self._live = live
        self._position = None
        self._wind = None  # (stations, measured, fetched at)
        self._loading = False
        self._tried = None  # start of the last fetch
        self.connect("notify::fits", lambda *_: self._update())

    def set_place(self, position):
        self._position = position
        self._update()
        if self._outdated():
            self._load()

    def refresh(self):
        """Keep the line current while the place stays the same. Called
        often (each radar frame): a failed fetch waits for `RETRY`."""
        self._update()
        if self._outdated() and (self._tried is None or datetime.now(UTC) - self._tried > RETRY):
            self._load()

    def _outdated(self):
        return (
            self._live
            and self._position
            and not self._loading
            and (self._wind is None or datetime.now(UTC) - self._wind[2] > REFRESH)
        )

    def _load(self):
        self._loading = True
        self._tried = datetime.now(UTC)

        def work():
            try:
                stations, measured = latest_wind()
                result = (stations, measured, datetime.now(UTC))
            except Exception as error:  # network, server
                log.warning("wind: %s", error)
                result = None
            GLib.idle_add(self._loaded, result, priority=GLib.PRIORITY_DEFAULT)

        threading.Thread(target=work, name="wind", daemon=True).start()

    def _loaded(self, result):
        self._loading = False
        if result is not None:
            self._wind = result
        self._update()
        return GLib.SOURCE_REMOVE

    def _update(self):
        if not self._position or not self.fits:
            self.set_visible(False)
            return
        latitude, longitude = self._position
        today = datetime.now().astimezone().date()
        line = [sun_short(latitude, longitude, today)]
        words = [sun_text(latitude, longitude, today)]
        if self._wind:
            stations, measured, _ = self._wind
            text = wind_text(stations, latitude, longitude, measured)
            if text:
                if datetime.now(UTC) - measured <= CURRENT:
                    line.append(wind_short(stations, latitude, longitude))
                words.append(text)
        self._line.set_label(" · ".join(line))
        self._words.set_label("\n".join(words))
        # A screen reader gets words instead of the arrows.
        self.update_property([Gtk.AccessibleProperty.LABEL], [", ".join(words).replace("\n", ", ")])
        self.set_visible(True)
