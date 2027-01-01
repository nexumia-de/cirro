"""Time bar below the map: scrub through the frames, play/pause and
forecast labelling (docs/radar-architecture.md, TimeBar).

Playback moves a fractional playhead at the display's frame rate; the
map crossfades between the two frames on either side of it
(docs/decisions/smooth-playback.md)."""

import logging
import math

import gi

gi.require_version("Graphene", "1.0")
gi.require_version("Gsk", "4.0")
from gi.repository import Gdk, GLib, GObject, Graphene, Gsk, Gtk, Pango  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro.back_to_now import now_index, snap  # noqa: E402
from cirro.playback import (  # noqa: E402
    FPS,
    SOFTWARE_FPS,
    advance,
    blend,
    due,
    fps_override,
    step_frames,
)
from cirro.time_axis import Axis, between, track  # noqa: E402
from cirro.time_text import describe, mark, when  # noqa: E402

log = logging.getLogger(__name__)

LOADING = "Loading radar…"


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

    def set_ready(self, ready):
        """`ready(index)`: whether playback may move on to that entry."""
        self._ready = ready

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
            else:
                # Selected again: what shows it asks again for the next
                # frames, should they have failed to load while paused.
                self._update(emit=True)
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
