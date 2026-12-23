"""Point nowcast below the map: a sentence and, with any rain, a 2-hour
bar chart of the rain rate at the selected place (docs/nowcast.md)."""

import threading
from datetime import timedelta

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, GLib, Graphene, Gtk  # noqa: E402

from cirro import colors, nowcast  # noqa: E402
from cirro.radar_status import NO_DATA  # noqa: E402
from cirro.time_axis import Axis  # noqa: E402
from cirro.timebar import clock  # noqa: E402

# Time axis of the chart, in minutes relative to the analysis time.
FIRST, LAST, STEP = -60, 120, 5
# Guide lines with their rate in mm/h.
GUIDES = (1, 10)
UNIT = "mm/h"
# Width of the cursor at the selected time; the "Now" line is 1 px.
CURSOR = 2
NO_PLACE = "Add a place to see its rain"
NO_DATA_YET = "Waiting for radar data"
# Least height of the row's text button: a touch target (a stock
# button is 34 px high).
TOUCH_HEIGHT = 44


def _rgba(rgb):
    colour = Gdk.RGBA()
    colour.red, colour.green, colour.blue = (c / 255 for c in rgb)
    colour.alpha = 1.0
    return colour


class NowcastChart(Gtk.Widget):
    """One bar per 5-min frame, height on a log scale of the rain rate,
    coloured like the map. Chrome (axis, labels, "Now" line, cursor)
    uses the widget's foreground colour, so it follows light, dark and
    high contrast. Drawn with GtkSnapshot, which needs no pycairo.

    The time axis is the time bar's (`set_axis`): a bar sits right
    above its slider position, and a cursor marks the selected time."""

    HEIGHT = 72

    def __init__(self):
        super().__init__(
            hexpand=True, accessible_role=Gtk.AccessibleRole.IMG, css_classes=["caption", "numeric"]
        )
        self.update_property(
            [Gtk.AccessibleProperty.LABEL],
            ["Rain rate in mm/h from one hour ago to two hours ahead"],
        )
        self._values = []
        self._axis = lambda: None
        self._selected = None

    def set_values(self, values):
        self._values = values or []
        self.queue_draw()

    def set_axis(self, axis):
        """`axis()` returns the time bar's `Axis` in this widget's
        coordinates, or None while the time bar shows another timeline;
        the chart then spans its own width."""
        self._axis = axis
        self.queue_draw()

    def set_selected(self, time_):
        """Draw the cursor at `time_`; None hides it."""
        if time_ != self._selected:
            self._selected = time_
            self.queue_draw()

    def do_measure(self, orientation, for_size):
        if orientation == Gtk.Orientation.VERTICAL:
            return self.HEIGHT, self.HEIGHT, -1, -1
        return 0, 0, -1, -1

    def _layout(self, text):
        layout = self.create_pango_layout(text)
        width, height = layout.get_pixel_size()
        return layout, width, height

    def _own_axis(self, gutter, width):
        """Without the time bar's axis: all values across the widget,
        right of a gutter for the guide labels."""
        t0 = next((v.valid_time - timedelta(minutes=v.minutes) for v in self._values), None)
        if t0 is None:
            return None
        slot = (width - gutter) / ((LAST - FIRST) // STEP + 1)
        return Axis(
            t0 + timedelta(minutes=FIRST),
            t0 + timedelta(minutes=LAST),
            gutter + slot / 2,
            width - slot / 2,
        )

    def do_snapshot(self, snapshot):
        width, height = self.get_width(), self.get_height()
        fg = self.get_color()

        def ink(alpha):
            colour = fg.copy()
            colour.alpha = fg.alpha * alpha
            return colour

        def rect(colour, x, y, w, h):
            snapshot.append_color(colour, Graphene.Rect().init(x, y, w, h))

        def text(layout, colour, x, y):
            snapshot.save()
            snapshot.translate(Graphene.Point().init(x, y))
            snapshot.append_layout(layout, colour)
            snapshot.restore()

        # Left of the plot: the guide labels and, in the axis row, their
        # unit. Bottom row: the time axis.
        labels = [self._layout(str(g)) for g in GUIDES]
        unit, unit_w, axis_h = self._layout(UNIT)
        gutter = max([unit_w] + [w for _, w, _ in labels]) + 4
        axis = self._axis()
        shared = axis is not None
        if not shared:
            axis = self._own_axis(gutter, width)
        if axis is None:
            return
        top, bottom = 1, height - axis_h - 2
        plot = bottom - top
        slot = axis.slot(STEP)
        left, right = axis.x0 - slot / 2, axis.x1 + slot / 2

        for (layout, w, h), rate in zip(labels, GUIDES, strict=False):
            y = round(bottom - nowcast.bar_height(rate) * plot)
            rect(ink(0.15), left, y, right - left, 1)
            text(layout, ink(0.55), left - 4 - w, y - h / 2)
        text(unit, ink(0.55), left - 4 - unit_w, bottom + 2)

        bar = max(1.0, slot * 0.7)
        for value in self._values:
            colour = colors.rgb(value.rate)
            if colour is None or not axis.covers(value.valid_time):
                continue
            h = max(1.0, nowcast.bar_height(value.rate) * plot)
            rect(_rgba(colour), axis.x(value.valid_time) - bar / 2, bottom - h, bar, h)

        rect(ink(0.35), left, bottom, right - left, 1)

        # "Now" line and label, then the full local hours where they fit.
        # With a cursor the "Now" line is the fainter reference.
        cursor = self._selected if shared else None
        if cursor is not None and not axis.covers(cursor):
            cursor = None
        taken = []
        ticks: list[tuple[float, str]] = []
        for value in self._values:
            if not axis.covers(value.valid_time):
                continue
            x = axis.x(value.valid_time)
            if value.minutes == 0:
                rect(ink(0.8 if cursor is None else 0.35), round(x), top, 1, bottom + 2 - top)
                ticks.insert(0, (x, "Now"))
            elif value.valid_time.astimezone().minute == 0:
                ticks.append((x, clock(value.valid_time)))
        for x, label in ticks:
            # Every hour gets its tick, like the slider's marks below;
            # only labels that would collide are left out.
            if label != "Now":
                rect(ink(0.35), round(x), bottom, 1, 3)
            layout, w, _ = self._layout(label)
            start = min(max(x - w / 2, left), width - w)
            if any(start < end + 6 and start + w + 6 > begin for begin, end in taken):
                continue
            taken.append((start, start + w))
            text(layout, ink(1.0 if label == "Now" else 0.55), start, bottom + 2)

        if cursor is not None:
            rect(ink(0.9), round(axis.x(cursor)) - 1, top, CURSOR, bottom + 2 - top)


class NowcastView(Gtk.Box):
    """Samples the frames at the place in a worker thread (decoding a
    member costs 12–55 ms) and shows the result. `actions` is a widget
    shown next to the place, e.g. its menu."""

    def __init__(self, actions=None):
        super().__init__(
            orientation=Gtk.Orientation.VERTICAL,
            spacing=6,
            margin_start=12,
            margin_end=12,
            margin_top=6,
        )
        row = Gtk.Box(spacing=6)
        self._sentence = Gtk.Label(xalign=0, hexpand=True, wrap=True, css_classes=["heading"])
        self._place = Gtk.Label(
            xalign=1, valign=Gtk.Align.BASELINE, css_classes=["caption", "dimmed"]
        )
        row.append(self._sentence)
        row.append(self._place)
        # Saves an unsaved point (a search result); shown instead of the
        # actions menu (issue #93).
        self._add = Gtk.Button(
            label="_Add",
            use_underline=True,
            action_name="win.add-place",
            valign=Gtk.Align.CENTER,
            tooltip_text="Add Place",
            height_request=TOUCH_HEIGHT,
            visible=False,
        )
        row.append(self._add)
        if actions:
            actions.set_valign(Gtk.Align.CENTER)
            row.append(actions)
        self.append(row)
        # The window's breakpoint hides the chart itself; this box hides
        # it while there is nothing to show: no place, or no rain in the
        # whole series, which the sentence says (issue #148).
        self.chart = NowcastChart()
        self._chart_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, visible=False)
        self._chart_box.append(self.chart)
        self.append(self._chart_box)

        self._entries = []
        self._analysis_time = None
        self._point = None
        self._cache = {}
        self._generation = 0
        self._failed = False
        self.set_place(None)

    def set_frames(self, entries, analysis_time):
        self._entries = list(entries)
        self._analysis_time = analysis_time
        names = {e.name for e in self._entries}
        self._cache = {k: v for k, v in list(self._cache.items()) if k[0] in names}
        self._say_no_data()
        self._start()

    def set_failed(self, failed):
        """Whether loading failed and there is nothing to show, as the
        banner and the time bar say it (issue #151)."""
        self._failed = failed
        self._say_no_data()

    def _say_no_data(self):
        """Without frames there is nothing to sample: say so instead of
        leaving a hint or another radar's sentence standing."""
        if self._entries or self._point is None:
            return
        self._sentence.set_label(NO_DATA if self._failed else NO_DATA_YET)
        self._chart_box.set_visible(False)

    def set_place(self, position, label="", unsaved=False, hint=None):
        """Sample at (latitude, longitude), or show a hint without one:
        `hint`, or else how to get a place. `label` says
        what the place is, e.g. "My location"; `unsaved` offers to add
        it."""
        self._place.set_label(label)
        self._place.set_visible(bool(label))
        self._add.set_visible(bool(position) and unsaved)
        if not position:
            self._sentence.set_label(hint or NO_PLACE)
        point = position and (round(position[0], 3), round(position[1], 3))
        if point == self._point and point:
            return
        self._point = point
        if not point:
            self._generation += 1
            self._chart_box.set_visible(False)
            return
        self._say_no_data()
        self._start()

    def _start(self):
        self._generation += 1
        if not self._entries or self._point is None:
            return
        generation = self._generation
        entries, analysis_time = self._entries, self._analysis_time
        latitude, longitude = self._point
        cache = self._cache

        def work():
            values = nowcast.series(
                entries,
                analysis_time,
                latitude,
                longitude,
                cache,
                cancelled=lambda: generation != self._generation,
            )
            if values is not None:
                GLib.idle_add(self._show, generation, values, priority=GLib.PRIORITY_DEFAULT)

        threading.Thread(target=work, name="nowcast", daemon=True).start()

    def _show(self, generation, values):
        if generation != self._generation:
            return GLib.SOURCE_REMOVE
        text = nowcast.summary(values) or "No radar data for this place"
        self._sentence.set_label(text)
        self.chart.set_values(values)
        self.chart.update_property([Gtk.AccessibleProperty.DESCRIPTION], [text])
        # Only here and without a place, so the map keeps its size while
        # the time bar plays or is dragged.
        self._chart_box.set_visible(nowcast.any_rain(values))
        return GLib.SOURCE_REMOVE
