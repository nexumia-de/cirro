---
type: Concept
title: Point nowcast
description: Rain rate at the selected place from −60 to +120 min, the 2-hour bar chart below the map and the "Rain starts in N min" sentence.
tags: [radar, nowcast, chart, location]
generated: { by: claude-code/2.1.310, at: 2026-10-26T10:00:00Z }
---

# What it shows

Below the map, above the time bar: one sentence about rain at the
selected place, what the place is ("My location", "Not saved"), its
actions menu (for an unsaved point an "Add" button instead), and a bar chart with one bar per 5-min frame from −60 min
to +120 min. The place is the selected pin or a search result
([places](places.md)); its name is the header title. Without any, the
row reads "Add a place to see its rain" and the chart is hidden (the
map's Search Places and Show My Location buttons are the way to a
place); while a place is chosen on the map it reads "Pan the map to the new place"
([places](places.md)). A place selected before the first radar frames
are in reads "Waiting for radar data"; My Location before its first fix
reads "Finding your location…" or "Your location is not known yet". No extra download: the
values come from the [FrameStore](radar-architecture.md) frames the map
animates.

# Value series

`cirro/nowcast.py` (no GTK) turns the timeline into `Value`s (valid
time, minutes relative to the analysis time *t0*, forecast flag, rate
in mm/h, NaN outside the coverage). `radar.sample()` reads the rate of
the grid cell containing the point (`radar.cell()`, the forward
stereographic projection) without building the float array of the
whole frame; HDF5 still decompresses the member, which is one chunk.
37 members cost 0.23–0.33 s on the x86_64 dev container (recorded
19:40 UTC analysis, 2026-10-26), against about 2 s for full decodes.
Values are cached per member and point, so a new analysis only samples
its 25 new members; the worker thread drops a computation when the
place or the timeline changed in the meantime.

# Sentence

Thresholds:

- **Rain** is a rate of at least 0.1 mm/h, the lowest class of the
  [colour scale](decisions/colour-scale.md): what the map shows as rain
  is what the sentence calls rain.
- Rain **stops** when it stays dry for 2 frames (10 min) or until the
  end of the forecast, so one dry frame inside a shower is no stop.
  Rain **starts** at the first frame with rain, to warn early.
- N is the lead of that frame relative to *t0*, the time the time bar
  calls "Now", so both agree; the frame's valid time is the end of its
  5-min interval.

| Now | Later | Sentence |
|---|---|---|
| dry | rain at +35 min | Rain starts in 35 min |
| dry | dry | No rain expected in the next 2 hours |
| rain | dry from +25 min | Rain stops in 25 min |
| rain | rain throughout | Rain for the next 2 hours |
| rain / dry | no forecast frames | Raining now / No rain now |
| no data | | No radar data for this place |

Durations of an hour or more read "1 h 25 min".

# Chart

`cirro/nowcast_view.py`: `NowcastChart` is a `Gtk.Widget` drawn with
`GtkSnapshot` (`append_color`, `append_layout`), because PyGObject's
cairo draw functions need pycairo, which the dev host lacks. Bar height
is logarithmic between 0.05 and 50 mm/h (0.1 mm/h → 10 %, 1 → 43 %,
10 → 77 %), bars use the radar scale's colours (data colours), and
the guides at 1 and 10 mm/h, the axis, the "Now" line, the cursor and
the labels use the widget's foreground colour, so they follow dark and
high-contrast styles. Colour is not the only carrier: bar height, the
guide labels, the legend below and the sentence carry the same
information; the chart is an accessible image whose description is the
sentence. The guide labels "1" and "10" have their unit "mm/h" below
them, left of the time labels. Time labels: "Now" and every full local
hour that does not collide with it; every full hour keeps its tick, like
the slider's marks below.

Time axis (issue #91): the chart has no axis of its own while the time
bar shows the radar. `TimeBar.axis(chart)` returns the slider's
`time_axis.Axis` in the chart's coordinates: the times of the first and
last frame and the x of the slider's centre on them
(`Gtk.Range.get_range_rect()`, inset by half the slider's measured
width, which is how GtkRange places the slider and its marks). So a bar
is right above the slider position of its time, and the hour labels are
above the slider's hour marks; `tests/test_time_axis.py` compares the
axis with the slider GTK draws. A 2 px cursor marks the selected time
(`set_selected`, also between two frames during playback); the "Now"
line is 1 px and fainter while the cursor is shown. While the time bar
shows another map layer's timeline (or none), the chart spans its own
width from −60 to +120 min as before, without a cursor; the window
redraws the chart on every layer change, because a switch to a timeless
or still loading layer emits no `selected`. The time bar
has no "Now" mark: its label says "Now", the filled part of the bar ends
there, and the chart's "Now" line is above it.

Layout: 72 px high; fits 360 px (37 slots of about 6 px between the
play button and the layers button). An
`AdwBreakpoint` hides the chart below 560 sp of window height (phone in
landscape), where the map would get too small; the sentence stays. Below 400 sp the whole row moves next to the map ([layout](radar-architecture.md)).
Checked at 360×720 (light and dark) and 1000×700 with the recorded demo
data and `app.step-time(12)` / `app.step-time(-8)`.

# Open points

- Sampling time on the phone is not measured yet.

# Sunrise, sunset and wind (issues #54, #59)

Below the chart, a caption line about the selected place
(`cirro/place_details.py`):

- "Sunrise 07:23 · Sunset 16:54" for today, computed locally from the
  date and position (`cirro/sun.py`, NOAA solar position equations,
  within 2 min of published times for Berlin); "No sunset today" or
  "No sunrise today" beyond the polar circles.
- "Wind 1 Bft (3 km/h) from S · Offenbach-Wetterpark, 8 km · 13:00":
  the newest hour of DWD's station measurements (WFS `RBSN_FF`, the
  time from its capabilities), the nearest station within 50 km,
  fetched again after 20 min. No line further away or outside Germany.
  Beaufort and compass points are in `cirro/wind.py`. With recorded demo
  data the wind is not fetched.
