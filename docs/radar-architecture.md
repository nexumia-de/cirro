---
type: Concept
title: Radar architecture
description: How Cirro fetches, decodes, caches, projects and animates RV nowcast frames on a libshumate map.
tags: [radar, architecture, nowcast, map, animation, location]
sources:
  - id: geoclue-locator
    resource: https://gitlab.freedesktop.org/geoclue/geoclue/-/blob/master/src/gclue-locator.c
    title: GeoClue gclue-locator.c (source selection by accuracy level)
generated: { by: claude-code/2.1.310, at: 2026-10-26T13:20:00Z }
---

# Goal

One map screen, like WarnWetter's radar: base map, coloured
precipitation overlay, a time bar from about −60 min to +120 min in
5-min steps, play/pause, and drag to scrub. Forecast frames are marked
as such. Smooth at 360×720 on an aarch64 phone.

# Pipeline

```
RadarSource ──► FrameStore ──► Colorizer ──► RadarLayer (Shumate) ──► MapView
 (download)     (cache,         (values →     (draws texture at      + TimeBar
                 timeline)       RGBA)         projected bounds)
```

1. **RadarSource** (background thread):
   - Polls the 512-byte first tar header of `composite_rv_LATEST.tar`
     with `If-None-Match` (`304` while unchanged); a new analysis *t0*
     then costs one GET of the immutable `composite_rv_<t0>.tar` → 25
     frames, leads +0 … +120 min.
   - Past frames: the `_000` member of the older
     `composite_rv_<time>.tar` files (−5 … −60 min), fetched once and
     kept. It is the first tar entry, so two range requests (512-byte
     header, then the member) fetch it without the rest of the tar;
     tars stay available for 48 h ([data sources](data-sources.md)).
   - Stale guard: if *t0* is older than 30 min, show "radar data
     outdated" instead of silently showing old frames (this is exactly
     how other clients broke on 2026-10-20).
2. **Decoder**: read HDF5 `/dataset1/data1/data` (`uint32`) +
   `gain`/`offset`/`nodata`/`undetect` into mm/h (mm per 5 min × 12).
   Valid time from `/dataset1/what/enddate`+`endtime`, forecast flag
   from `/how/simulated`. Pure function, unit-tested with the recorded
   file in `tests/data/`.
3. **FrameStore**: ordered timeline `{valid_time: Entry}`, one source
   of truth for the UI. Keeps each frame as its compressed HDF5 member
   and decodes it only to draw it; persists the members in
   `$XDG_CACHE_HOME/cirro/frames` so the app opens instantly; drops a
   cache older than 3 h.
4. **Colorizer**: raw value → RGBA lookup table (65 536 entries,
   transparent below 0.1 mm/h). Produces one `Gdk.MemoryTexture` per
   frame in the reprojected grid (step 5), in a worker thread ahead of
   the time bar, kept in a small LRU, not per draw.
5. **Projection**: the RV grid is not Web Mercator. Instead of
   reprojecting per pixel on every draw, reproject **once per frame**
   into a Web-Mercator-aligned texture covering the composite's bounding
   box (inverse mapping with a precomputed index table, which is the
   same for every frame and computed once per grid definition).
6. **RadarLayer**: `Shumate.Layer` subclass that, in `snapshot()`, maps
   the texture's Mercator bounds to widget coordinates via the viewport
   and appends the texture with `snapshot.append_scaled_texture()`
   (linear filtering, a `Gsk.ScalingFilter.NEAREST` option for crisp
   cells at high zoom). Switching frames swaps one texture reference, so
   animation costs nothing besides a redraw. Between two frames it draws
   both textures in a GSK cross-fade node (`push_cross_fade`), so the
   blend happens in the GSK renderer (on the GPU with GL/Vulkan), never
   in Python or numpy.
7. **TimeBar**: `Gtk.Scale` with a mark per full hour (none for "Now";
   the [nowcast chart](nowcast.md) above shares its time axis and draws
   the "Now" line), the measured part filled, play/pause button, label "14:05" and below it
   "35 min ago" / "Now" / "Forecast +35 min", and a
   [**Now** button](#back-to-now). Smooth playback
   ([decision](decisions/smooth-playback.md)): a fractional playhead
   advanced by a widget tick callback (the display's frame clock),
   0.4 s per 5-min step at "Normal", half/double at "Slow"/"Fast";
   at most 30 updates per second (10 with GTK's software renderer);
   the map crossfades between the frames on either side of the
   playhead and the slider knob glides with it. Playback waits for
   frames that are not rendered yet, holds the last frame for three
   steps and loops. Dragging snaps to whole frames, and near "Now" to
   "Now".

# Implementation status

M1 showed one static frame, the newest analysis (`_000`). Its modules:

| Module | Step |
|---|---|
| `cirro/source.py` | Download: `Range: bytes=0-511` on `composite_rv_LATEST.tar` gives the first member's name and size; the member itself is then fetched from the timestamped tar named in it (immutable, so LATEST being replaced between the two requests does no harm). Falls back to slicing if a server ignores ranges. M2: see below. |
| `cirro/radar.py` | Opens a radar file and picks the module of its format once (`_format()`): `peek()`, `decode()`, `sample_points()` and `sample()` for every provider. A new format is a module with the first three, on an open file, and a line in `_format()`. |
| `cirro/dwd.py`, `cirro/dmi.py` | The formats: DWD's RV member and DMI's composite → `Frame` (`uint16` raw, gain/offset, times, forecast flag) and `Grid` (projdef, size, outer edges from the `UL` corner). A file that is not DMI's goes to `dwd.py`, which refuses an unknown quantity. |
| `cirro/radar_frame.py` | `Frame` and `Grid`, the `NODATA` marker and `cell()` (the grid cell of a point): what the decoders of DWD and DMI share. It imports only `cirro/projection.py`, which also reads the `projdef` string (`parse_projdef()`), so `radar` → `dwd`, `dmi` → `radar_frame` → `projection` has no cycle. |
| `cirro/projection.py` | Polar stereographic forward/inverse and Web Mercator in numpy (pyproj is not in the Flatpak); agrees with pyproj to < 1 mm. `reproject_grid()` builds the index table for a 1400-px-wide Mercator image (1400×1364, ≈ 1.2 km per pixel); the renderer keeps the tables of the last two grids. |
| `cirro/colors.py` | 65 536-entry RGBA lookup table on the raw value ([colour scale](decisions/colour-scale.md)), kept per gain, offset and undetect value. |
| `cirro/radar_layer.py` | `RadarLayer` computes the texture rectangle with `MapSource.get_x/get_y` like `shumate_viewport_location_to_widget_coords()` and applies the map rotation to the snapshot. Linear filtering below zoom 9, nearest from zoom 9. |

M2 animates the whole timeline:

| Module | Step |
|---|---|
| `cirro/fetch.py` | The one HTTP GET of the app, with the `User-Agent`: conditional requests (`304` → `None`), byte ranges (cut locally when the server ignores them, as `file:` URLs do), gzip, and the count of received bytes. An answer has at most 64 MiB, as received and unpacked (`TooLarge`; the largest known one is a radar tar of 12 MB), and its body has to be complete within 5 min, the whole radar tar within 30 min (`TimeoutError`): generous, so that a connection throttled to 64 kbit/s still gets its data and only an answer that trickles in for ever ends. The time for the connection and the headers is bounded per read only (`timeout`). `source.py`, `dmi_source.py`, `warnings/source.py` and `geoserver/wms.py` each had their own. The retry of a dropped connection stays in `geoserver/wms.py`: it is GeoServer's quirk. |
| `cirro/connections.py` | `urlopen()` for `fetch.py`: keeps one connection per server and thread open, so that only the first request of a refresh waits for a TLS handshake ([numbers](#connections-2027-01-01)). A thread closes its connections when it ends. A connection is used again only after a body read to its end, within 15 s, when the server has not closed it, and when the machine would still reach the server from the same address (on a phone that changed its network a request on an old connection hangs until its timeout); if it turns out closed under the request, a new one is opened once. Proxies, redirects, `file:` URLs and `HTTPError` stay urllib's; after a redirect or an error page of more than 64 KiB, or one that takes longer than 2 s, the connection is not kept. |
| `cirro/geoserver/` | The client of DWD's GeoServer (WMS, WFS, time axes, recorded answers), used by the map layers, the rain notifications and the measured wind ([map layers](map-layers.md#the-geoserver-client-cirrogeoserver)). |
| `cirro/source.py` | `poll_latest()` (conditional range request, `304` → nothing new), `fetch_tar()` (whole timestamped tar), `fetch_analysis()` (a past `_000` member by two range requests), and the refresh policy `next_poll()` / `is_stale()`. |
| `cirro/frames.py` | `FrameStore`: entries keyed by valid time, newer analysis wins; `timeline()` = analyses from −60 min to *t0* plus *t0*'s forecasts; `missing_past()`; disk cache with atomic writes; `radar.peek()` reads the times from the HDF5 attributes in 5 ms without decompressing the data. |
| `cirro/source_base.py` | `Source`: the contract of a source of radar frames (signals `changed` and `failed`, `loading`, `stale`, `provider`, `start()`, `set_active()`, `refresh()`, `set_metered()`, `set_provider()`, `stop()`). `RadarSource`, `DmiSource` and `SourceSwitch` derive from it, so the window treats the recorded source and the switch alike. |
| `cirro/polling.py` | `Job` and `Timer`: what every data source polls with (section [Polling](#polling)). |
| `cirro/radar_source.py` | `RadarSource` (GObject): loads the cache, then polls in a worker thread; fetches missing past analyses newest first (a `404` is remembered, other errors abort the round); signals `changed` and `failed`; `stale` property. |
| `cirro/decoding.py` | `guarded` marks the functions that use h5py, `stop()` ends decoding before the process exits (section "Quitting"). |
| `cirro/renderer.py` | `FrameRenderer`: worker thread that decodes, reprojects and colours the requested frames (selected one first) into an LRU of 8 textures; keeps the index tables of both providers' grids (`GRIDS`). |
| `cirro/timebar.py` | `TimeBar` widget (step 7), and nothing else. |
| `cirro/playback.py` | The playback timing in pure functions (`advance()`, `blend()`, `due()`, `step_frames()`, `fps_override()`), tested in `tests/test_timebar.py`. No GTK. |
| `cirro/playback_speed.py` | `SPEEDS`, `load_speed()` / `save_speed()` for the speed setting. |
| `cirro/time_text.py` | Times as text in the user's time zone: `clock()`, `day()`, `when()`, `updated()` and the time bar's label (`describe()`, `mark()`). GLib only, so the status texts, the layers and the settings do not import a widget for them. |
| `cirro/settings_file.py` | `SETTINGS` and the one implementation that reads and writes `settings.ini` (`read()`, `edit()`, typed getters and setters); the settings' own modules (`playback_speed`, `data_saver`, `layers/settings`, `preferences`) name group and key. |
| `cirro/back_to_now.py` | The rules of [Back to "Now"](#back-to-now), without GTK. |
| `cirro/location.py` | Own location through the location portal (below). |
| `cirro/radar_status.py` | Banner (no data, out of date) and the short failure toast texts. |
| `cirro/banner_box.py` | Puts the banner above the map inside the page's content, so the map starts below it at every width. |
| `cirro/map_area.py` | The map with its buttons; decides by the map's height which of them have room (section "Layout"). |
| `cirro/side_panel.py` | The page's content: the map and, below 400 sp of window height, the panel with the nowcast, time bar and legend to the right of the map (section "Layout"). |
| `cirro/window/` | The main window as a folder module. `__init__.py` (`Window`) ties the parts together, starts and stops them (polls, plays and tracks the location only while the window is mapped and not `suspended`) and offers what the application asks for (`set_speed`, `step_time`, `show_places`, `show_layer_picker`, `show_layer`). `widgets.py` builds and packs the widgets; `breakpoints.py` says what gives way on a small window (the map scale shows kilometres only and is hidden below 860 sp of window width, where it would overlap the attribution, which has to stay readable; above that the attribution ends 166 px from the left edge, past the scale, which is up to 150 px wide); `actions.py` installs the `win.` actions. `radar_view.py` shows the source's frames and the stale banner; `timeline.py` is the one place that decides whether the time bar, title and chart are about the radar or a map layer; `place_selection.py`, `place_actions.py`, `place_pick.py`, `place_panel.py`, `own_location.py` and `own_state.py` are the places' side ([places](places.md)). Every part gets what it works on as arguments, so the order of construction is the order of the calls and nothing asks `hasattr`. |
| `cirro/main.py` | `app.playback-speed(f)`: stateful action behind the "Playback Speed" radio items of the main menu (0.5, 1, 2), kept in the key file `$XDG_CONFIG_HOME/cirro/settings.ini` (`[playback] speed=`). `app.step-time(n)`: n frames later (earlier if negative), Ctrl+Right / Ctrl+Left; an app action so that screenshots can activate it over D-Bus. `app.whats-new` and the toast after an update ([release channels](release-channels.md)). The shortcuts of all actions, the window's too (`SHORTCUTS`): a menu shows only those set before it is built. |
| `cirro/about.py` | The About dialog: legal sections for the data and the bundled libraries, "What's New" from the toolkit's `release_notes`, the support and issue links. |
| `cirro/attribution.py` | The source note on the map: the one owner that composes it from the radar's provider and the credits of the map layers shown ([data sources](data-sources.md), section 7). |

## Recorded demo data

`CIRRO_DEMO_DATA=<directory>` replaces DWD by a directory laid out like
`weather/radar/composite/rv/`, read through the same download code with
`file://` URLs (`radar_source.demo()`); no disk cache, and the clock
runs 5 min after the recorded analysis, so the data is current and the
stale banner stays hidden. `tests/data/demo/` holds the analysis of
2026-10-24 19:40 UTC (a rain band over western Germany) as DWD served
it: the full tar (analysis and 24 forecasts, 8.2 MB), the 12 previous
analyses as tars cut after their first member (as the range requests
read them) and `composite_rv_LATEST.tar` as a symlink to the analysis.
Screenshots and `tests/test_radar_source.py` use it.

## Polling

`RadarSource`, `DmiSource`, `WarningSource` (`cirro/warnings/source.py`),
`WindWatch` and the rain check of `notify/watcher.py` share the life
cycle of a poll, `cirro/polling.py` (issue #214). Each used to write it by
hand, and the same defects were fixed once per source.

- `Job(name, done)` runs work in a daemon thread, never twice at once,
  and calls `done(answer)` on the main thread. It knows `done` only
  through a weak reference, so a request that hangs keeps nobody in
  memory; the work itself may hold its source, never a widget. Work
  answers the errors it expects; anything else it raises is logged and
  answered with `None`, so the source does not count as loading for ever.
- `Timer(fired)` is the next run: one at a time, `start()` replaces it
  and `cancel()` ends it. It counts on the boot clock. `pause()` and
  `resume()` keep the time set, and what came due meanwhile, also while
  the phone slept, fires at once. Without `resume()` a timer is late by
  the time the phone slept, as GLib's timers stand still then:
  `WarningSource` therefore looks at the age of its data when a window
  returns, and the rain check, which has no window, is late.

The sources decide the rest: when the next poll is due, what an error
means and whether a late answer still counts. A running job is not
interrupted: the radar sources close their store, `WindWatch` drops the
answer. `DmiSource` uses no `Timer`: its clock ticks every minute
while the window shows, for the age of the data as well
([decision](decisions/dmi-radar.md)). The workers that are not polls
(renderer, sampling, names of places, map layers) keep their own threads.

## Refresh policy

A new analysis appears 3–4 min after its nominal time, so the next poll
is due at *t0* + 9 min. When it is late, RadarSource retries every
minute for 10 min, then every 5 min. Failed background polls are only
logged; the stale guard shows an `AdwBanner` "Radar data from 14:05 is
out of date" with "Reload" once *t0* is more than 30 min old. Polls
pause while the window is hidden and catch up when it comes back.
DMI's source has its own, slower rules
([DMI radar](decisions/dmi-radar.md#as-built)).

A failure with no data at all is a state, not an event (issue #87): the
same banner shows "No radar data – check the connection" with "Retry",
the time bar says "No radar data" instead of "Loading radar…", and so does
the nowcast sentence instead of "Waiting for radar data" (issue #151).
Retry hides the banner and puts both back to loading and waiting
until the answer is in. After a switch between DWD and DMI to a source
without data the state is that source's: waiting while its request runs,
"No radar data" if it had failed before. Without frames the time bar disables only its
own play button and slider (`TimeBar._set_usable()`), so the Map Layers
button that `cirro/layers/control.py` appends to it stays usable
(issue #98). A failed manual reload with data on screen
shows the toast "Reload failed" with the default timeout. No toast
stays forever (`timeout=0`): toasts queue, so an endless one held back
the Undo toast and "Location unavailable", and its long title was cut
off at 360 px. Texts and the banner rule are in `cirro/radar_status.py`.

The banner is the first child of the page's content, above the map
(`cirro/banner_box.py`), not a top bar of the `AdwToolbarView` (issue
#99): at 360 px its title and button take two rows (86 px), but as a
top bar it got the height of one row (about 49 px, GTK 4.14 /
libadwaita 1.5), lay over the top 37 px of the map and covered half of
the zoom-in button. In the box it is measured for its width and the map
gets the height that is left. Not checked with the newer libadwaita of
the Flatpak's GNOME runtime; the box is right with either.

Timings on the x86_64 dev container (M1): index table 0.5 s (once),
colouring 40 ms per frame, member download 0.1–0.6 MB.

`Shumate.set_user_agent()` makes libshumate send the app's User-Agent
for tiles; libshumate's tile downloader keeps its own 100 MB file cache.

## Worker results

Every result a worker thread hands to the main loop (decoded frames in
`renderer.py`, radar and DMI sources, layer images and capabilities,
nowcast, places, warnings, names, search) goes through
`GLib.idle_add(…, priority=GLib.PRIORITY_DEFAULT)`, like
`phosh_toolkit.tasks.run` since v0.11.0 (issue #125,
phosh-toolkit#100). GTK redraws at priority 120, idle sources run at
200: while the map redraws every frame (crossfade, a moving map) and a
slow phone needs longer per frame than the refresh interval, an idle
source never runs. A decoded first frame that never reaches the map is
the suspected cause of an empty map at start.

## Closed dialogs

The window has no navigation view, only dialogs. `closing.Closer` of
phosh-toolkit empties each one after it was closed; before, the warnings,
the preferences and the layer picker stayed in memory until the app quit
(issue #172, [closed pages](../../phosh-toolkit/docs/closed-pages.md)).

- No worker, timer or idle callback answers to a dialog of Cirro's own,
  so none asks `closing.closed()`. One that is added must.
- A widget whose own child calls it holds itself: the picker's rows
  (`picker.py`, `shown_now.py`, `overlay_row.py`, `variant_row.py`)
  connect with `widgets.weakly()`.
- `tests/test_closed_dialogs.py` opens, uses and closes every dialog; a
  new dialog gets an entry in its `OPEN`. It watches GTK's object
  (`GObject.weak_ref()`): Python's `weakref` ends with the wrapper.
- Not with toolkit v0.22.0: its `weakly()` drops clicks with the GNOME 51
  runtime's PyGObject (nexumia-de/phosh-toolkit#229). Tried with 3.56.2:
  Enter in the place search and typing in Report a Problem did nothing.
  CI's PyGObject 3.48 does not show it.

## Closed windows

With notifications on the app runs on without a window. Each closed
window used to stay in memory with its map, textures and worker threads
(issue #174). Now `Closer.free_window()` empties it, and
`Window._release()`, called once the window is `closed()`, lets go of the
rest: the handlers on the application's warnings and data saver, on the
radar source and on the location, the workers (`FrameRenderer.stop()`,
`NowcastView.stop()`, `PlaceDetails.stop()`, `PlacesRain.stop()`,
`Namer.stop()`, `LayerManager.close()`) and the helpers that are no
widgets but hold some. The window's parts (`cirro/window/`) are such
helpers: each keeps the ids of the handlers it connected on objects that
outlive it or hold it (source, places, location, time bar) and
disconnects them in its `release()`; `_release()` calls these and then
deletes the parts. A new part must do the same, and connect to widgets
it holds with `widgets.weakly()`.

- **What held the window**, besides those: chains through GTK that
  Python's cycle collector cannot follow. A widget's own children, its
  viewport or a gesture called it (time bar, places list, pins, radar and
  station layer, map buttons, legends, `MapPress`, `PlaceZoom`,
  `ForwardSwipe`, `LayerControl` and its toast), and so did the window's
  `Adw.Breakpoint` (`SidePanel`). All of these connect with
  `widgets.weakly()`; a new one must too.
- A `PlaceStore` held itself through its places. The notifications read
  a new one at every check, so these stayed as well.
- **Freed on the main thread**: the emptied window is a circle of Python
  objects that waits for the cycle collector, which runs in the thread
  that happens to start it. With a worker calling it, 6 of 6 windows were
  destroyed on the worker, where GTK must not be used, perhaps while the
  next window draws. Since toolkit v0.26.1 `Closer.free_window()` has them
  collected on the main thread at once, and again every 5 s for a minute
  while a worker still holds the window (`phosh_toolkit.collector.free()`,
  [closed windows](../../phosh-toolkit/docs/closed-pages.md#closed-windows));
  Cirro's own `cirro/collecting.py` is gone (issue #176).
- **The split view is freed later than the rest**: libadwaita writes into
  it once more after the list and the map changed places on a phone. A
  window closed right then crashed the app some time later. Since toolkit
  v0.26.2 `Closer` holds the view until that is done
  ([findings](../../phosh-toolkit/docs/closed-pages.md#findings), issue
  #178).
- **Workers that sample the radar** (nowcast, places list) hold no widget
  (`cirro/sampling.py`). They used to hold the window and to read all 37
  frames after it was closed (issue #177): with 12 test runs side by side
  on 4 cores every window was freed, but 5.6–10.4 s after closing (36
  runs). Only ending the worker early is not enough: it then lets go of
  the nowcast last, and 66–132 widgets of 4 windows were destroyed on the
  worker (16 of 16 runs). So a worker gets the frames and a cancel flag,
  and its answer finds the widget through a weak reference on the main
  thread. A new worker must do the same, or run as a `Job`
  ([Polling](#polling)), which holds nobody it answers to.
- **The wind of the place** was fetched by a thread the line's widget
  started itself, which held the widget until the request ended (up to
  two timeouts of 30 s). `cirro/wind_watch.py` now fetches and keeps the
  measurements: its `Job` knows the watch only through a weak
  reference, and `stop()` drops an answer on its way.
- **The radar source** ends after the download it waits for (`stop()` of
  `RadarSource` and `DmiSource`; `SourceSwitch` passes it to both), and
  its `FrameStore` is closed: it deletes no more files. The next window's
  store uses the same directory, and the closed one's used to delete the
  newer frames in it when its download ended (issue #191). A download of
  a whole analysis that ends after closing is dropped, not half saved.
- Late answers find a window without widgets: `add_toast()` and
  `_update_active()` ask `closing.closed(self)`, the other sources are
  disconnected or stopped. The next window may be open by then, so
  `_release()` does not touch what both share, such as
  `warnings.hold("window", …)`; `unmap` did that.
- A place name that arrives after its window goes into the places file as
  it is then ([places](places.md)), so it cannot undo a change made in
  the next window.
- GTK 4 emits `destroy` only when nothing holds the window, so clean-up
  starts at `unrealize`.
- When the closed window was the last thing that kept the app running, it
  is emptied, but its Python objects still refer to each other. Freed
  while Python shuts down, they make PyGObject 3.48.2 print an empty
  "Error in sys.excepthook" (exit status 0). So `main()` collects them
  after the main loop; `tests/test_quit.py` closes the window and looks.
- `tests/test_closed_window.py` opens, uses and closes windows as the
  application does. Not shown there: the phone, the GNOME runtime's GTK
  and a real location portal.

## Quitting

The workers are daemon threads, which Python freezes when it exits. One
frozen while h5py decodes a member keeps h5py's global lock, and h5py's
exit handler waits for that lock for ever; or HDF5 is closed under it
and the process crashes (issue #155). Quitting the app 0–250 ms after
its first frame, 45 times on the x86_64 dev container (h5py 3.10.0), left
1 process hanging and 8 with a segmentation fault; with the fix below
all 45 ended normally. Not measured on the phone.

So `cirro/decoding.py` counts the running calls into h5py: every function
in `cirro/radar.py` that opens a member is `guarded`, and `stop()` refuses
new calls and waits for the running ones (12–55 ms each, at most 5 s).
`main()` calls it when the application has quit, and an exit handler
registered after h5py's own, so run before it, covers every other
process, such as the tests. A worker that asks for a member after that
ends with `SystemExit`, not an `Exception`: `FrameStore.load_cache()`
deletes cached files that raise one. New code that uses h5py outside
these functions needs `guarded` too and must return no h5py object.
`tests/test_quit.py` quits in the middle of decoding in processes of
their own.

## Layout

The bar with the nowcast, time bar and legend is below the map in a
plain `Gtk.Box`, not a bottom bar of the page's `AdwToolbarView`
(issue #148). The toolbar view (libadwaita 1.5) gives a bottom bar the
height it needs at its natural width, here the clamp's 560 px: at 360 px
everything that wraps only there was missing from the height, and the
end of the bar lay outside the window (46 px, two of the pollen legend's
rows). `tests/test_side_panel.py` pins it.

At 360×720 with a place, two or more warnings and the radar legend the
map is 425 px high when it is dry (349 px before issue #148) and 347 px
with the chart; with the seven-class pollen legend 351 px when dry.

Below 400 sp of window height (phone in landscape, 720×360) the bar
moves to a panel to the right of the map and the places list is collapsed into
its own page, as on the phone in portrait (issue #107). A
breakpoint setter cannot move a widget to another parent, so the
breakpoint's `apply` and `unapply` signals call `SidePanel.to_side()` and
`to_bar()` (`cirro/side_panel.py`). The panel is a fixed 300 px (an
`AdwClamp`): a long nowcast sentence widened it to 341 px, and the map
jumped whenever the text changed. A window that is also narrower than
600 sp (360×360) keeps the bar under the map: the last breakpoint
without the move wins. The chart stays hidden there (below 560 sp). At
720×360 the map is 419×314 px instead of a strip of 150 px, and the
list no longer breaks names ("Frankfur-t"). Checked at 720×360,
720×294, 360×360, 1000×380, 360×720 and 1000×700; the portrait and
desktop layouts are pixel-identical to before. A live resize
(`xdotool windowsize` under Xvfb) through 1000×700, 720×360, 360×360,
360×720 and 1000×380 moves the bar each time without GTK warnings.

Narrow and short (issue #151): up to 480 sp of height the legends and
the line with sun and wind go as well, so that at 360×294, the smallest
window, the time bar is not below the window's edge. What lies on the
map depends on the map's own height, which the banner, the chart, the
warnings and a legend change too, so `cirro/map_area.py` is an
`AdwBreakpointBin` around the map: below 195 px the zoom buttons are
hidden (pinching still zooms), because Search lay on top of them; below
106 px, which only the smallest window with warnings has, Search and
Show My Location are hidden too, because the source note needs the whole
width there (Search is also in the list's Add Place menu). The map gives
way down to 52 px. The source note ends left of the buttons and wraps
there, so the buttons sit in the corner, however long it is
([decision](decisions/thumb-reach.md)). It is one text with the base
map's credit first, and at 360×294 with text size 1.3 complete for every
note in Germany, with warnings and all layer credits (issue #215). Its
margin past the map scale follows the map's own width (above 600 sp), so
a wide window that becomes narrow in one step gives no GTK warning.
Still cut there: several credits with text size 1.5, and from 1.3 on
DMI's radar with a layer's credits and warnings together, which only the
north of Sylt can have.
`tests/test_map_area.py` and `tests/test_window_states.py` pin the
heights 294, 400, 480, 500 and 720 at 360 px with two warnings, without
the banner; with the banner ("No radar data") a window of 294 px is
still too low. Not checked on the phone.

## Alignment check

On 2026-10-24 the 23:40 UTC analysis was compared with DWD's WMS
(`Radar_rv_product_1x1km_ger`, `EPSG:3857`, 512×512 px over
5.5–11.0 °E, 49.0–53.5 °N, ≈ 2 km per pixel): the WMS's yellow-and-above
area and our ≥ 3.0 mm/h area (threshold picked to match the area
fraction) agreed in **100 %** of pixels at zero offset and 98 % at
±1 px, so there is no systematic shift. A screenshot at zoom 9.5 over
the Jade Bight shows the cells following the coast.

# Back to "Now"

Playback and most drags end away from "Now", and a map of a later time
is easily read as the current rain (issue #149). Three ways back, their
rules in `cirro/back_to_now.py`:

- **Now** at the end of the time bar's label row pauses and selects the
  analysis time (`TimeBar.show_now()`). It is shown whenever another
  time is selected, and during the whole playback, so that it does not
  blink away while the playhead passes "Now". Drawn 32 px high, its
  touch target is 44 px (a transparent border). The row keeps that
  height without the button: otherwise the map would change its size
  each time. That costs the map 19 px. The label has two lines, so
  that "Forecast +115 min" fits next to the button in the 300 px panel
  too.
- A drag or tap on the slider that ends near "Now" selects "Now": at
  most two steps and at most 9 px away. For the radar that is one step
  at 360 px (6 px per step), two next to the map in landscape and none
  on the desktop, where a step is wide enough to hit. Two steps
  everywhere would make the forecasts for +5 and +10 min unreachable
  by touch, and in hourly layers the next two hours. Ctrl+Left and
  Ctrl+Right reach every step. During playback nothing snaps.
- A window seen again after more than 5 min out of sight selects "Now"
  (`Away`, on the boot-time clock, which runs on while the phone
  sleeps). `RadarSource` times its polls by the same clock, so a poll
  that came due during the sleep runs at once and "Now" is not an hour
  old. For a map layer "Now" is worked out again from the clock, and
  its steps are read again 5 s later (`LayerControl.catch_up()`).

Choosing another place keeps the time, so that places can be compared
at the same forecast. Layers without a "Now" step (daily and climate
maps, layers whose steps are all ahead) have no button, and nothing
changes their time.

Checked with GTK 4.14 on Ubuntu 24.04: slider drags and the button with
a mouse under Xvfb (360 and 700 px wide), taps by touch under Broadway.
A touch drag does not follow the finger fully under Broadway, before
this change neither; it is not checked, nor is the phone.

# Own location

`cirro/location.py` uses libportal (`Xdp`, `XdpGtk4`, both in
`org.gnome.Platform//51`) to start the location portal's monitor on
the first tap of "Show My Location", and at every launch once it gave a
fix; the portal asks the user and GeoClue provides the fix, so the
manifest needs no permission. The map then animates to the fix at
zoom 7.5 or the one the user chose ([zoom](places.md#zoom-issue-153-cirroplace_zoompy)). The own location is a pin of the place store, stored with
its last fix ([places](places.md)).
Updates arrive for moves of 200 m or more; the monitor stops while the
window is hidden. Accuracy is `EXACT`: GeoClue starts a source only if
the requested level is at least the level the source offers, and its
modem GPS (and NMEA) sources offer `EXACT`, so any coarser request
leaves the phone's GNSS off and relies on Wi-Fi/cell lookups alone
(checked in GeoClue's `gclue-locator.c` and `gclue-modem-gps.c`,
2026-10-25).[^geoclue-locator] Without a portal
(e.g. the dev container) the button shows the toast "Location
unavailable". On the phone (2026-10-26) the portal granted
`EXACT`, the map centred on the fix quickly and the marker followed
later fixes; the map does not recentre on them. How precise the fix is
depends on GeoClue and the device, not on Cirro.

# Point nowcast (M3)

The same FrameStore gives the value series at the grid cell of the
selected place ([places](places.md)) → bar chart of the 37 frames and a
sentence: "Rain starts in 35 min" / "No rain expected in the next 2
hours". No extra download. Details: [point nowcast](nowcast.md).

# Memory and bandwidth budget

- 37 frames (−60 … +120 min) × 1200×1100 cells: as `float32` or as
  RGBA textures (1400×1364 px, 7.6 MB each) ≈ 195–280 MB, too much for
  a phone; even decoded `uint16` would be ≈ 98 MB. The FrameStore
  therefore keeps the compressed members (≈ 0.47 MB each in wide rain,
  17 MB for 37) and the renderer keeps 8 textures (61 MB). Decoding again
  costs 12–35 ms per frame.
- `reproject_grid()` builds the index table in blocks of 128 rows: the
  peak RSS of building it dropped from 210 MB to 112 MB, and it got
  faster (0.72 s → 0.20 s). With numpy built from source without
  BLAS (2026-10-25, see [dependencies](dependencies.md)) the sandboxed
  app takes 0.17 s for the table and 0.11 s to decode one member: BLAS
  is not used on this path.
- The renderer keeps the index tables of two grids, one per provider
  (`int32` per target pixel: 7.6 MB for DWD, 6.4 MB for DMI), so a switch
  between the providers builds none again (issue #210). That is at most
  7.6 MB more than one table, about one texture, and only after both
  providers were shown.
- Bandwidth: a new analysis costs one tar of 1.9–11.6 MB, i.e. up to
  ~140 MB per hour while the window is visible in wide rain; a poll
  without news costs one `304`. A start with an empty cache adds 12 past
  members (≈ 6 MB in wide rain); with a warm cache only the frames that
  became past since are fetched (none if the app ran within the hour).
  On a metered connection Cirro polls less often
  ([decision](decisions/metered-polling.md), `cirro/data_saver.py`):
  the analysis 15 min later instead of every 5 min, so 4 tars an hour
  instead of 12; the two analyses in between come later as past
  frames (only their first member, ≈ 0.5 MB each in wide rain), so the
  hour costs about 40 % of the full rate.

## Map layer images (issue #187)

An image of another map layer is at most 1280 px per side, up to 6.6 MB
decoded. `cirro/layers/memory.py` bounds them by bytes, per layer: 48 MiB
for the base layer (7 images of the largest size), 16 MiB for an overlay,
which shows one step and fetches none ahead. The image shown and the four
steps playback needs next (at most 33 MB) are never dropped, because
playback waits for the next step and would wait for ever.

- A moved map drops the images of the area left and asks for the shown
  step and the next four of the new one. Requests still queued for
  another area or step are cancelled; running ones end on the disk.
- Out of sight (unmapped or `suspended`, `LayerView.set_active()`) only
  the image shown stays; seen again, the next four come back from the
  disk cache. The image shown is not asked for again at that moment, even
  when it is too old (warnings): after a sleep the network is not back
  yet, and the failure would show "Layer not available".
- Scrubbing back further than that decodes the PNG on disk again.

Measured on 2027-01-01 in the x86_64 dev container with live DWD images:
Temperature with Wind Barbs and Weather Warnings, scale 3, cairo
renderer, 50 to 60 steps forward, then four pans and the window unmapped.
"Images" counts the decoded textures alive, "before" is `a09d64d`.

| Window, image size | | Before | After |
|---|---|---|---|
| 360 px wide, 1050×276 | after 50 steps | 98 images, 114 MB; RSS 294 MB | 52 images, 60 MB; RSS 247 MB |
| | after four pans | 101 images, 117 MB; RSS 304 MB | 8 images, 9 MB; RSS 200 MB |
| | unmapped | 101 images, 117 MB; RSS 304 MB | 4 images, 5 MB; RSS 200 MB |
| 800×600, 1280×477 | after 60 steps | 98 images, 246 MB; RSS 463 MB | 27 images, 66 MB; RSS 321 MB |
| | after four pans | 102 images, 255 MB; RSS 477 MB | 7 images, 17 MB; RSS 321 MB |
| | unmapped | 102 images, 255 MB; RSS 477 MB | 3 images, 7 MB; RSS 321 MB |

The RSS does not always fall with the images: the C library keeps freed
memory for the next ones (`malloc_trim()` gave 37 MB back in the wide
window). Not measured: the phone, where the GPU holds its own copy of a
drawn texture ([owner check](owner-checks.md)).

## Measurements

x86_64 dev container, 4 cores, Python 3.12, 2026-10-25 around 12:00 UTC
(wide rain, 11.5 MB tar):

| What | Value |
|---|---|
| Baseline after importing GTK, libadwaita, numpy, h5py | 65 MB RSS |
| FrameStore with 37 frames | +19 MB |
| Decode one member / reproject + colour | 12–35 ms / 43–63 ms |
| Whole app while playing (Broadway, 8 textures) | ≈ 245 MB RSS, ≈ 0.3 core |
| First start, empty cache | 17.3 MB downloaded |

### Connections (2027-01-01)

Issue #209. The poll and the past hour (26 requests, 4.3 MB) against
`opendata.dwd.de` from the x86_64 dev container, three runs each:

| | TLS handshakes | Time | CPU |
|---|---|---|---|
| A connection per request | 26 | 19.8–20.0 s | 0.17–0.19 s |
| Kept connection | 1 | 4.7–4.8 s | 0.06–0.07 s |

The container reaches the server through a proxy, which makes each new
connection dearer than a direct one; a phone on a mobile network was not
measured. `test_filling_the_past_hour_takes_one_connection`
(`tests/test_radar_source.py`) counts the connections.

### Rendering a frame (2027-01-01, issue #210)

x86_64 dev container, 4 cores, Python 3.12, numpy 1.26.4, PyGObject
3.48.2; the recorded DWD member and DMI scan of `tests/data`, 1400 px
wide, medians of 40 runs (switch: 20), decoding excluded. Before and
after give the same bytes (SHA-256 of both pictures).

| What | Before | After |
|---|---|---|
| Colour one frame, DWD / DMI | 36 / 35 ms | 12 / 11 ms |
| … with its texture | 41 / 40 ms | 18 / 15 ms |
| First frame after switching the provider back | 225 ms | 18 ms |

Where it came from, and what gained nothing:

- Colour table kept instead of built per frame: 7.8 ms. All members of a
  recorded tar share one scaling.
- Colours looked up as one `uint32` per pixel instead of a row of four
  bytes: 21 → 5.3 ms.
- **Not changed:** `np.append` in `Reprojection.apply` takes 0.2 ms (DWD)
  or 0.5 ms (DMI); gathering with `take(mode="clip")` and filling the
  outside pixels afterwards needs no copy but is slower (9.6 instead of
  6.0 ms).
- **Not changed:** `image.tobytes()` takes 0.6 ms. `GLib.Bytes.new()`
  copies `bytes` in one go, but reads a `memoryview`, `bytearray` or
  array item by item: 190–410 ms. So the short peak of three copies of
  a picture (array, `bytes`, `GLib.Bytes`) stays.

Not measured: the phone and the numpy of the Flatpak.

### Smooth playback (2026-10-26)

Same container, demo data (`CIRRO_DEMO_DATA`), 25–30 s of playback
after 12 s of warm-up, whole-process CPU time (`getrusage`, all
threads, so it includes the renderer worker that keeps re-rendering the
37 frames through the LRU of 8) and redraws of the radar layer per
second. "Python" is the time spent in the tick callback and
`RadarLayer.do_snapshot()` alone.

| Backend / GSK renderer | Before (steps every 0.4 s) | After (crossfade) |
|---|---|---|
| Xvfb, `GSK_RENDERER=cairo` (software) | 0.17–0.18 core, 2.4 redraws/s | 0.84 core at 30 updates/s; **0.44 core** at the 10 updates/s the app uses with cairo |
| Xvfb, `GSK_RENDERER=ngl` on llvmpipe (software GL) | 0.33 core | 2.7–2.9 cores, 23–25 redraws/s |
| Broadway (screenshot setup) | 0.21–0.22 core, 2.3 redraws/s | 0.98 core, 17.6 redraws/s |
| Python share (tick + snapshot) | 0.002 core | 0.007–0.012 core |

Zoom 10 over the Rhineland costs the same as the Germany view (0.81
vs. 0.84 core with cairo at 30/s). So the Python side stays negligible
(about 0.4 ms per update); the added cost is the blending of two
1400×1364 textures per redraw, which the container does in software.
On a phone with a GL/Vulkan GSK renderer that work moves to the GPU;
with the cairo fallback (no usable GPU) the app updates only 10 times
per second. The speed setting does not change the cost (0.92–1.10 core
for Slow/Normal/Fast under Broadway), since the update rate is the
same.

The measuring driver runs the app with `GDK_BACKEND=x11` under
`xvfb-run -s "-screen 0 1000x800x24"`, starts
`window.timebar.set_playing(True)` after the warm-up and compares
`resource.getrusage()` before and after; it counts redraws with a
`RadarLayer` subclass that overrides `do_snapshot()`. Under Broadway
a browser has to be connected (Playwright), otherwise GTK draws nothing.

### Phone (2026-10-26)

Fairphone 6 (aarch64, 8 cores, Phosh, 360×720), nightly
`0.2.0~dev.20261026.d8fdf0a` from phosh-apps, run as
`CIRRO_DEBUG=1 flatpak run de.nexumia.Cirro.Devel` on Wi-Fi,
11:56–13:09 UTC. Light rain: tars of 1.33–1.51 MB. The GSK renderer
was `VulkanRenderer` (30 updates/s). RSS and CPU time (`utime +
stime` of all threads) were sampled from `/proc/<pid>` on the host every
2 s; per-thread CPU from `/proc/<pid>/task/*/stat`; renders counted
from the `coloured in` log lines. Speed and scrubbing were driven over
D-Bus (`org.gtk.Actions` `SetState playback-speed`, `Activate
step-time`). An idle inhibitor (`gnome-session-inhibit --inhibit idle`)
kept the screen on, since polls pause while the window is hidden.

| What | Value |
|---|---|
| Start with a 2-hour-old disk cache: first refresh | 2.0 MB (one tar + 12 past members of ≈ 55 kB), RSS 304 MB, 7.2 s CPU |
| Index table / first decode (imports) | 0.48 s / 0.58 s |
| Decode one member / reproject + colour | 8–17 ms / 48–64 ms |
| Window visible, not playing (70 s) | 0.00 core, RSS 296 MB |
| Playing at Fast / Normal / Slow (60 s each) | **0.82 / 0.69 / 0.61 core** |
| … of it renderer worker | 0.33 / 0.17 / 0.09 core (4.7 / 2.4 / 1.2 renders/s) |
| … of it main thread (crossfade, GTK, Vulkan submission) | ≈ 0.5 core at every speed |
| Compositor (phoc) while playing at Fast | 0.06 core |
| Scrubbing (`step-time` ±1, 6.4 steps/s, sweeping the 37 frames) | 0.65 core, one render per step |
| Paused after scrubbing (60 s) | 0.001 core |
| One hour visible, not playing (incl. 12 refreshes, a location fix, zooming) | 16.8 s CPU = 0.005 core |
| RSS over that hour | 286–309 MB before the location fix and zoom-in, 316–349 MB after (map tiles), 338 MB at the end; no steady growth |
| Bandwidth per hour, 5-min refresh | 12 polls, each found a new analysis (12 × `206` 512 B, 12 × `200` tar): **16.9 MB/h** in light rain |

Conclusions:

- `renderer.CAPACITY` stays at 8. Holding all 37 textures would cost
  ≈ 220 MB more RSS to save the worker's 0.09–0.33 core. The constant
  ≈ 0.5 core of the main thread at 30 updates/s costs more than the
  re-rendering.
- The poll interval stays at 5 min on unmetered connections: every
  poll in the hour found a new analysis, so polling less often only
  adds delay. On metered ones it is 15 min (issue #34). Bandwidth scales
  with the tar size: 16.9 MB/h in light rain, up to the estimated
  ~140 MB/h in wide rain (budget above).
- Memory is ≈ 300 MB RSS on the phone (≈ 245 MB in the dev
  container); the extra ≈ 50 MB after zooming in is libshumate's tiles.

To repeat: `CIRRO_DEBUG=1 flatpak run de.nexumia.Cirro` logs every
download (status, bytes, seconds), the decode and colour time of every
frame, and after every refresh the frame count, total bytes received
(since the audit of 2027-01-01 by all sources, through `cirro/fetch.py`:
radar, DMI, warnings and map layers; before that the DWD radar only),
RSS and CPU time; starting playback logs the GSK renderer in use and
the update rate chosen for it ("playing at up to 30 updates/s
(VulkanRenderer)").

`CIRRO_FPS=<1–60>` overrides that rate (issue #33), so the main
thread's ≈ 0.5 core can be compared at 20 and 30 updates/s on the
phone without a new build; the steps are an
[owner check](owner-checks.md). If 20 looks as smooth and costs
clearly less, `timebar.FPS` becomes 20 and the
[smooth playback decision](decisions/smooth-playback.md) records the
numbers; otherwise the next step is a profile of the main thread while
playing.

### Phone, 20 vs. 30 updates/s (2026-12-01)

Fairphone 6, release Flatpak 0.8.0, run by an agent in a hidden
headless `cage` at 720×1440 scale 2 (360×720 logical), not under Phosh,
with empty data directories; GSK renderer `VulkanRenderer`. Playing at
Normal for 60 s each, CPU from `/proc/<pid>/task/*/stat`:

| `CIRRO_FPS` | Main thread | All threads |
|---|---|---|
| 30 (two runs) | 0.27 / 0.26 core | 0.43 / 0.45 core |
| 20 (two runs) | 0.24 / 0.21 core | 0.40 / 0.38 core |

The main thread costs about half of the ≈ 0.5 core measured under Phosh
on 2026-10-26, so the headless compositor's frame clock or the newer
build changes the picture; 20 updates/s saves only ≈ 0.04 core there.
Whether 20 looks as smooth needs the real screen, so `timebar.FPS`
stays 30 until the owner compares both on Phosh.

# Fallback

If decoding RV turns out impractical (see the
[radar source decision](decisions/radar-source.md)), RadarSource can be
replaced by a WMS source that downloads pre-rendered PNGs per `TIME`
for the visible bounding box in `EPSG:3857`; the rest of the pipeline
(FrameStore, RadarLayer, TimeBar) stays unchanged, only Decoder and
Colorizer are skipped.

[^geoclue-locator]: GeoClue gclue-locator.c
