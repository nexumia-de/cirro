"""Time bar below the map: scrub through the frames, play/pause and
forecast labelling (docs/radar-architecture.md, TimeBar).

Playback moves a fractional playhead at the display's frame rate; the
map crossfades between the two frames on either side of it
(docs/decisions/smooth-playback.md)."""

import contextlib
import logging
import math
import os
from datetime import date
from pathlib import Path

import gi

gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
from gi.repository import Gdk, GLib, GObject, Graphene, Gsk, Gtk, Pango  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro.back_to_now import now_index, snap  # noqa: E402
from cirro.time_axis import Axis, between, track  # noqa: E402

log = logging.getLogger(__name__)

# Seconds per 5-min step at normal speed, and the pause at the end (in
# steps) before playback loops.
STEP_SECONDS = 0.4
END_PAUSE_FRAMES = 3
# Playback speeds offered in the main menu: (label, factor).
SPEEDS = (("Slow", 0.5), ("Normal", 1.0), ("Fast", 2.0))
# Playback redraws the radar at most this often. 30 per second looks
# smooth for a crossfade and halves the drawing work of a 60 Hz display.
FPS = 30
# With GTK's software renderer (cairo: no usable GPU) every crossfade is
# blended by the CPU, so update less often (docs/radar-architecture.md,
# measurements).
SOFTWARE_FPS = 10


def fps_override(environ=os.environ):
    """`CIRRO_FPS=<n>` (1–60) sets the update rate for measurements on
    the phone (issue #33); None without a valid value."""
    try:
        value = int(environ.get("CIRRO_FPS", ""))
    except ValueError:
        return None
    return value if 1 <= value <= 60 else None


# A longer gap between two frame clock ticks (a stall, a hidden window)
# does not make the playhead jump.
MAX_TICK_SECONDS = 0.1
LOADING = "Loading radar…"


def advance(position, frames, count, ready, hold=END_PAUSE_FRAMES):
    """The playhead `frames` (fractional) later on a timeline of `count`
    frames. Past the last frame it holds that frame for `hold` steps, then
    loops to 0. It does not move into a frame that `ready(index)` says is
    not rendered yet: it waits on the frame before it instead."""
    last = count - 1
    target = position + frames
    if target >= last + hold:
        return 0.0
    # Showing a position between i and i + 1 needs frame i + 1.
    for i in range(math.floor(position) + 1, min(math.floor(target) + 1, last) + 1):
        if not ready(i):
            return max(position, float(i - 1))
    return target


def blend(position, count):
    """(index, fraction) to draw for a playhead: frame `index` crossfaded
    into the next one by `fraction` (0 shows `index` alone)."""
    last = count - 1
    index = min(math.floor(position), last)
    return index, (position - index if index < last else 0.0)


def due(elapsed_us, fps=FPS):
    """Whether a frame clock tick `elapsed_us` µs after the last update
    should update again. The 20 % tolerance absorbs tick jitter, so a
    60 Hz clock updates on every second tick, a 120 Hz one on every
    fourth."""
    return elapsed_us >= 0.8e6 / fps


def step_frames(seconds, speed):
    """Frames the playhead moves in `seconds` of frame clock time."""
    return min(seconds, MAX_TICK_SECONDS) * speed / STEP_SECONDS


# Small user preferences (playback speed), a key file in the config
# directory (in the Flatpak: ~/.var/app/<app id>/config/cirro/).
SETTINGS = Path(GLib.get_user_config_dir()) / "cirro" / "settings.ini"


def load_speed(path=SETTINGS):
    keyfile = GLib.KeyFile()
    try:
        keyfile.load_from_file(str(path), GLib.KeyFileFlags.NONE)
        speed = keyfile.get_double("playback", "speed")
    except GLib.Error:
        return 1.0
    return speed if speed in (factor for _, factor in SPEEDS) else 1.0


def save_speed(speed, path=SETTINGS):
    keyfile = GLib.KeyFile()
    with contextlib.suppress(GLib.Error):
        keyfile.load_from_file(str(path), GLib.KeyFileFlags.KEEP_COMMENTS)
    keyfile.set_double("playback", "speed", speed)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        keyfile.save_to_file(str(path))
    except (OSError, GLib.Error) as error:
        log.warning("cannot save %s: %s", path, error)


def _local(time_):
    return GLib.DateTime.new_from_unix_utc(int(time_.timestamp())).to_local()


def _date(time_):
    local = _local(time_)
    return date(local.get_year(), local.get_month(), local.get_day_of_month())


def clock(time_):
    return _local(time_).format("%H:%M")


def day(time_):
    """ "Sat 7 Nov", for daily layers."""
    return _local(time_).format("%a %-d %b")


def when(time_, now, daily=False):
    """First line of the label: the clock time, with the weekday when it
    is not on the date of `now` (and the day of the month six or more
    days away); the date alone for daily layers."""
    if daily:
        return day(time_)
    days = abs((_date(time_) - _date(now)).days)
    if days == 0:
        return clock(time_)
    # A week away the weekday alone reads as this week's.
    return _local(time_).format("%a %-d %H:%M" if days >= 6 else "%a %H:%M")


def updated(time_, now, daily=False):
    """The header's "Updated 09:00"; with the weekday ("Updated Sat 21:00")
    when the time is not on today's date, so it is not read as today's."""
    return f"Updated {when(time_, now, daily)}"


def _span(minutes):
    minutes = abs(minutes)
    if minutes < 180:
        return f"{minutes // 60} h" if minutes and minutes % 60 == 0 else f"{minutes} min"
    hours = round(minutes / 60)
    if hours < 48:
        return f"{hours} h"
    return f"{round(hours / 24)} days"


def describe(entry, analysis_time, daily=False):
    """Second line of the label: what the selected frame is."""
    minutes = round((entry.valid_time - analysis_time).total_seconds() / 60)
    if daily:
        days = round(minutes / 1440)
        names = {0: "Today", 1: "Tomorrow", -1: "Yesterday"}
        text = names.get(days, f"In {days} days" if days > 0 else f"{-days} days ago")
        return f"Forecast, {text.lower()}" if entry.forecast and days > 0 else text
    if entry.forecast:
        return f"Forecast +{_span(minutes)}"
    if minutes == 0:
        return "Now"
    return f"{_span(minutes)} ago"


def mark(entry, previous, step_minutes):
    """Whether the time bar marks this entry: full hours for steps below
    an hour, midnight for hourly steps, none for daily ones."""
    local = _local(entry.valid_time)
    if step_minutes < 60:
        return local.get_minute() == 0
    if step_minutes < 1440:
        return (
            previous is not None
            and _local(previous.valid_time).get_day_of_year() != local.get_day_of_year()
        )
    return False


class TimeBar(Gtk.Box):
    """Emits `selected` with the index of the frame to show, and while
    playing `blend` with that index and how far (0 … 1) it has faded
    into the next frame."""

    __gsignals__ = {
        "selected": (GObject.SignalFlags.RUN_FIRST, None, (int,)),
        "blend": (GObject.SignalFlags.RUN_FIRST, None, (int, float)),
    }

    def __init__(self, ready=lambda index: True):
        """`ready(index)` tells playback whether the next frame can be
        shown yet; playback waits for it instead of skipping frames."""
        super().__init__(
            orientation=Gtk.Orientation.HORIZONTAL,
            spacing=6,
            margin_start=6,
            margin_end=12,
        )
        self._ready = ready
        self._entries = []
        self._analysis_time = None
        self._now = None
        self._tick = 0
        self._last_tick = 0
        self._position = 0.0  # playhead in frames, past the end while holding
        self._speed = 1.0
        self._fps = FPS
        self._daily = False
        self._now_index = None  # the "Now" step, None on layers without one

        self._play = Gtk.Button(
            icon_name="media-playback-start-symbolic",
            valign=Gtk.Align.CENTER,
            css_classes=["circular", "flat", "cirro-touch"],
        )
        self._play.connect("clicked", weakly(self._on_play))
        self._set_play_button(False)
        self.append(self._play)

        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True)
        self._column = column
        # The button's transparent border is its distance to the text.
        labels = Gtk.Box(margin_start=10, margin_end=4, css_classes=["cirro-time-label"])
        # Two lines, so that "Forecast +80 min" fits next to the button.
        lines = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, hexpand=True, valign=Gtk.Align.CENTER)
        self._time = Gtk.Label(xalign=0, css_classes=["heading", "numeric"])
        self._kind = Gtk.Label(
            xalign=0, ellipsize=Pango.EllipsizeMode.END, css_classes=["caption", "dimmed"]
        )
        lines.append(self._time)
        lines.append(self._kind)
        labels.append(lines)
        # Its place stays free while it is hidden (`.cirro-time-label`), so
        # the map above keeps its size when it comes and goes.
        self._to_now = Gtk.Button(
            label="Now",
            tooltip_text="Back to Now",
            css_classes=["cirro-now"],
            visible=False,
        )
        self._to_now.update_property([Gtk.AccessibleProperty.LABEL], ["Back to Now"])
        self._to_now.connect("clicked", weakly(self._on_to_now))
        labels.append(self._to_now)
        column.append(labels)

        self._adjustment = Gtk.Adjustment(lower=0, upper=0, step_increment=1, page_increment=6)
        self._scale = Gtk.Scale(
            adjustment=self._adjustment,
            draw_value=False,
            digits=0,
            round_digits=0,
            hexpand=True,
            show_fill_level=True,
            has_origin=False,
            restrict_to_fill_level=False,
        )
        self._scale.update_property([Gtk.AccessibleProperty.LABEL], ["Time"])
        self._changed = self._adjustment.connect("value-changed", weakly(self._on_value_changed))
        release = Gtk.EventControllerLegacy(propagation_phase=Gtk.PropagationPhase.CAPTURE)
        release.connect("event", weakly(self._on_scale_event))
        self._scale.add_controller(release)
        column.append(self._scale)
        self.append(column)
        self.set_empty()

    def _on_play(self, _button):
        self.set_playing(not self.playing)

    def _on_to_now(self, _button):
        self.show_now()

    @property
    def index(self):
        # Fractional while playing; the frame being faded out.
        return math.floor(self._adjustment.get_value() + 1e-9)

    @property
    def playing(self):
        return self._tick != 0

    @property
    def selected_time(self):
        """The time shown: between two frames while playing. None
        without frames."""
        if not self._entries:
            return None
        index, fraction = blend(self._position, len(self._entries))
        time_ = self._entries[index].valid_time
        if not fraction:
            return time_
        return between(time_, self._entries[index + 1].valid_time, fraction)

    def axis(self, widget):
        """The slider's time axis in `widget`'s coordinates, so that
        `widget` can draw a time right above its slider position; None
        without a timeline of clock times or before the first layout."""
        if len(self._entries) < 2 or self._daily or not self._scale.get_width():
            return None
        trough = self._scale.get_range_rect()
        x0, x1 = track(trough.x, trough.width, self._slider_width())
        points = []
        for x in (x0, x1):
            ok, point = self._scale.compute_point(widget, Graphene.Point().init(x, 0))
            if not ok:
                return None
            points.append(point.x)
        if points[1] <= points[0]:
            return None
        return Axis(self._entries[0].valid_time, self._entries[-1].valid_time, *points)

    def _slider_width(self):
        # GtkScale has no getter for it: scale > trough > slider.
        trough = self._scale.get_first_child()
        while trough and trough.get_css_name() != "trough":
            trough = trough.get_next_sibling()
        slider = trough and trough.get_first_child()
        while slider and slider.get_css_name() != "slider":
            slider = slider.get_next_sibling()
        return slider.measure(Gtk.Orientation.HORIZONTAL, -1)[0] if slider else 0

    def set_speed(self, speed):
        """Playback speed factor, 1 = one 5-min step per STEP_SECONDS."""
        self._speed = speed

    def set_frames(self, entries, analysis_time, daily=False, now=None):
        """New timeline; keeps the selected time if it is still there,
        otherwise, or if "Now" was selected, selects the current analysis.
        `daily` labels the entries with dates (daily map layers).
        `analysis_time` None: every entry is a forecast, measured from
        `now`, the clock (default: the analysis time), which also decides
        which labels need a weekday."""
        self._daily = daily
        self._now = now or analysis_time or (entries[0].valid_time if entries else None)
        selected = self._entries[self.index].valid_time if self._entries else None
        if selected == self._analysis_time:
            selected = analysis_time
        self._entries = entries
        self._analysis_time = analysis_time
        times = [e.valid_time for e in entries]
        self._now_index = now_index(times, analysis_time, daily)
        now = times.index(analysis_time) if analysis_time in times else 0
        index = times.index(selected) if selected in times else now

        self._set_usable(bool(entries))
        self._scale.clear_marks()
        step = round((times[1] - times[0]).total_seconds() / 60) if len(times) > 1 else 5
        for i, entry in enumerate(entries):
            # No mark for "Now": the label above says it, the filled part
            # of the bar ends there and the nowcast chart draws its line.
            if mark(entry, entries[i - 1] if i else None, step):
                self._scale.add_mark(i, Gtk.PositionType.BOTTOM, None)
        # The measured part of the bar is filled, the forecast is not.
        self._scale.set_fill_level(now)
        with GObject.signal_handler_block(self._adjustment, self._changed):
            self._adjustment.set_upper(max(0, len(entries) - 1))
            self._adjustment.set_value(index)
        self._position = float(index)
        self._update(emit=True)

    def set_empty(self, text=None):
        """No radar frames: still loading, or `text` says why not."""
        self.set_timeless(text or LOADING)
        self._time.set_label("--:--")

    def set_timeless(self, text):
        """A map layer without time steps (climate maps, warnings only)."""
        self.set_playing(False)
        self._entries = []
        self._analysis_time = None
        self._now_index = None
        self._scale.clear_marks()
        self._set_usable(False)
        self._update_to_now()
        self._time.set_label("–")
        self._kind.set_label(text)

    def _set_usable(self, usable):
        # Only the bar's own controls: what others append to it (the Map
        # Layers button) stays usable without frames (issue #98).
        self._play.set_sensitive(usable)
        self._column.set_sensitive(usable)

    @property
    def usable(self):
        """Whether there are frames to play and scrub through."""
        return self._play.get_sensitive()

    def step(self, frames):
        """Select the frame `frames` later (earlier if negative), stopping
        at the ends, and pause playback."""
        if not self._entries:
            return
        self.set_playing(False)
        index = min(max(self.index + frames, 0), len(self._entries) - 1)
        self._adjustment.set_value(index)

    def show_now(self):
        """Pause on "Now"; nothing on a layer without such a step."""
        if self._now_index is None:
            return
        # The button is about to hide: keep the focus in the time bar.
        if self._to_now.has_focus():
            self._scale.grab_focus()
        self.set_playing(False)
        self._adjustment.set_value(self._now_index)

    def _update_to_now(self):
        # Also shown while playback passes "Now", so that it does not
        # blink away under the thumb.
        self._to_now.set_visible(
            self._now_index is not None and (self.playing or self.index != self._now_index)
        )

    def _on_scale_event(self, controller, _event):
        """The end of a drag (or a tap) on the slider: near "Now" it
        snaps there. Keys and `step()` still reach every step."""
        event = controller.get_current_event()
        ended = event and event.get_event_type() in (
            Gdk.EventType.BUTTON_RELEASE,
            Gdk.EventType.TOUCH_END,
        )
        if ended and not self.playing and len(self._entries) > 1:
            trough = self._scale.get_range_rect()
            x0, x1 = track(trough.x, trough.width, self._slider_width())
            step_px = (x1 - x0) / (len(self._entries) - 1)
            self._adjustment.set_value(snap(self.index, self._now_index, step_px))
        return Gdk.EVENT_PROPAGATE

    def set_playing(self, playing):
        if playing == self.playing or (playing and len(self._entries) < 2):
            return
        if playing:
            if self.index == len(self._entries) - 1:
                self._adjustment.set_value(0)
            self._last_tick = 0
            renderer = self.get_native().get_renderer() if self.get_native() else None
            self._fps = fps_override() or (
                SOFTWARE_FPS if isinstance(renderer, Gsk.CairoRenderer) else FPS
            )
            log.debug("playing at up to %d updates/s (%s)", self._fps, type(renderer).__name__)
            # Driven by the frame clock, at most self._fps updates per second.
            self._tick = self.add_tick_callback(self._on_tick)
        else:
            self.remove_tick_callback(self._tick)
            self._tick = 0
            # Stop on a whole frame.
            self._adjustment.set_value(round(self._adjustment.get_value()))
        self._set_play_button(playing)
        self._update_to_now()

    def _set_play_button(self, playing):
        label = "Pause" if playing else "Play"
        self._play.set_icon_name(
            "media-playback-pause-symbolic" if playing else "media-playback-start-symbolic"
        )
        self._play.set_tooltip_text(label)
        self._play.update_property([Gtk.AccessibleProperty.LABEL], [label])

    def _on_tick(self, widget, clock):
        now = clock.get_frame_time()
        if self._last_tick and not due(now - self._last_tick, self._fps):
            return GLib.SOURCE_CONTINUE
        seconds = (now - self._last_tick) / 1e6 if self._last_tick else 0.0
        self._last_tick = now
        count = len(self._entries)
        position = advance(self._position, step_frames(seconds, self._speed), count, self._ready)
        if position != self._position:
            previous = self.index
            self._position = position
            with GObject.signal_handler_block(self._adjustment, self._changed):
                self._adjustment.set_value(min(position, count - 1))
            index, fraction = blend(position, count)
            if index != previous:
                self._update(emit=True)
            self.emit("blend", index, fraction)
        return GLib.SOURCE_CONTINUE

    def _on_value_changed(self, adjustment):
        # Snap to whole frames while dragging (and when playback stops).
        value = adjustment.get_value()
        if value != round(value):
            adjustment.set_value(round(value))
            return
        self._position = value
        self._update(emit=True)

    def _update(self, emit):
        self._update_to_now()
        if not self._entries:
            return
        entry = self._entries[self.index]
        text = describe(entry, self._analysis_time or self._now, self._daily)
        label = when(entry.valid_time, self._now, self._daily)
        self._time.set_label(label)
        self._kind.set_label(text)
        self._scale.update_property([Gtk.AccessibleProperty.VALUE_TEXT], [f"{label}, {text}"])
        if emit:
            self.emit("selected", self.index)
