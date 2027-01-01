---
type: Plan
title: Map layers
description: Every DWD GeoServer layer, sorted into what Cirro shows and what it leaves out; how the layer code works (catalogue, views, manager, picker, time bar, legends, tap values) and the issue for each group.
tags: [map, layers, wms, wfs, dwd, plan]
generated: { by: claude-code/2.1.310, at: 2026-11-07T12:30:00Z }
---

# Goal

The owner wants every useful DWD map layer in Cirro (2026-11-07). The
radar stays the default and keeps its own fast path
([radar architecture](radar-architecture.md)); every other layer comes
from DWD's GeoServer `https://maps.dwd.de/geoserver/dwd/`. Facts about
the service are in [data sources](data-sources.md), section 11.

# Foundation (M4)

All layers need the same four parts. The warning overlay #22 (M4) is
the first user, so they come with M4:

| Part | Issue |
|---|---|
| Layer catalogue and WMS image source: one `GetMap` image for the visible area, exact `TIME` steps from `GetCapabilities`, disk cache | [#24](https://github.com/nexumia-de/cirro/issues/24) |
| Layer picker: one base layer plus overlays, grouped, remembered | [#60](https://github.com/nexumia-de/cirro/issues/60) |
| Time bar for each layer's time steps (5 min … 1 day, up to +7.5 days) | [#61](https://github.com/nexumia-de/cirro/issues/61) |
| Own English legends in theme colours; the value at a tapped point (`GetFeatureInfo`) | [#62](https://github.com/nexumia-de/cirro/issues/62) |

With these in place, adding any DWD layer is one catalogue entry; the
issues below decide which ones and how they are presented.

# The GeoServer client (`cirro/geoserver/`)

The requests to DWD's GeoServer, without GTK. The map layers use it, and
so do the [rain notifications](notifications.md) (`cirro/notify/rain.py`)
and the measured wind of a place (`cirro/wind_watch.py`,
`cirro/place_details.py`). It imports nothing of `cirro/layers/`
(`tests/test_geoserver_package.py`).

| File | Job |
|---|---|
| `timeaxis.py` | Parses the `time` dimension (instants, `start/end/period`), windows it, picks the nearest step; `overlay_time()` picks an overlay's step for the base layer's time. |
| `wms.py` | GTK-free requests: per-layer `GetCapabilities` (time axis and `REFERENCE_TIME`), `GetMap` in EPSG:3857, `GetLegendGraphic` as JSON, `GetFeatureInfo` as JSON with `propertyName`. A dropped connection (`ConnectionResetError`, `URLError`) is retried once after 1 s, HTTP errors are not (GeoServer reset several requests in a row on 2026-12-17). |
| `wfs.py` | Station measurements (`dwd:RBSN_*`): one GeoJSON per time step for all 72 stations, and the station nearest to a point. |
| `demo.py` | Demo mode for store screenshots: with `CIRRO_DEMO_DATA` and its `layers/` directory every WMS request is answered from recorded files, "now" is the recording time (`now()`) and images cover the recorded area (`area()`), which `view.py` of the layers turns into its `View`. |

# How it works (`cirro/layers/`)

| File | Job |
|---|---|
| `catalogue.py` | One `Layer` per picker row: WMS names, role (base or overlay), group, note (plain words: area and reach), details (the model behind it), how far back the time bar reaches (`past`), variants (other WMS layer, CQL filter or style; forecast sums with their first `lead` and cadence `every`), tap value kind, extra credits, English legend labels, opacity (base layers 75 %). |
| `cache.py` | PNGs on disk in `~/.cache/cirro/layers/`, 80 MB, least recently used out: images not used since the app started first (by file time), then in the order of use counted in memory, because files written in quick succession can have equal times; a file that vanishes while the sizes are added up or while it prunes (another window uses the same directory) is left out and never costs the image just loaded; not for timeless layers. |
| `geometry.py` | The visible map area in Web Mercator, at most 1280 px per side. |
| `view.py` | One shown layer: its steps (refreshed every 5 min for nowcasts, 30 min otherwise, and when the window is seen again after [more than 5 min](radar-architecture.md#back-to-now)), textures for the view and time, fetching the next four steps for playback, cancelling queued requests nobody waits for any more, dropping steps the server has no data for ("No data available", or "Could not find a match for 'time'" for the flash layers, whose `PT1M` axis has gaps). |
| `retries.py` | Which failed steps that playback needs are asked for again, and when one is given up ([failed steps](#a-step-that-fails-while-playing)). |
| `memory.py` | The decoded images in memory, bounded by bytes per layer ([memory](radar-architecture.md#map-layer-images-issue-187)). |
| `manager.py` | Base layer plus overlays, overlays following the base layer's time (nearest own step within half a step, at least 10 min; else the newest step not after it, if at most one own step older, so hourly and daily station values stay on the radar until the next one is due), the map's source note with extra credits. |
| `base_legend.py` | Asks for the base layer's legend and remembers it by WMS name and style. |
| `tap_values.py` | The values under a tap: of the base layer first, at most two; `GetFeatureInfo`, or the nearest station. |
| `map_area.py` | The area the map shows, reported 300 ms after the last move or change of size. |
| `answers.py` | `when_done()`: brings a worker's answer to the main thread. A request that still runs holds the object it answers only weakly, so a closed view or manager, and with it the map, is freed at once. Every request of a layer goes through it. |
| `control.py` | The window side: layers button at the end of the time bar, the time bar's entries for a DWD base layer ("Loading layer…" until its capabilities are in, "No data for this layer" after a failed request or without steps, never "Loading radar…"; Retry after failed capabilities puts it back to loading), legend, failure toast ("Layer not available" with Retry, wrapped like the other toasts with a button (`toasts.set_text()`, issue #235), default timeout, so it does not block other toasts), tap → toast: the value and its time ("0.0 mm · 02:00"), wrapped, never cut off at 360 px; the layer is named below the map, so its title is a second line only while several layers are on the map or a short window hides the legends (issue #151). It does not know the window or the radar's frames: the window places `LayerControl.button`, tells the manager about its size and gives the picker its parent; `cirro/window/timeline.py` puts the radar back on the time bar. |
| `value_kinds.py`, `info.py` | One class per kind of value (number, wind, warning, pollen, health): the attributes a tap asks for, its text, and the label and arrow of a station. A new kind is a class and its line in `KINDS`; an unknown kind in the catalogue fails at the start. `info.py` gives the text for a tap on a layer or the nearest station. |
| `station_view.py`, `station_layer.py` | Station layers (`source="wfs"`): time steps from the layer's WMS capabilities, one GeoJSON per step (`wfs.py` of the client), drawn by Cirro: wind as an arrow pointing where it blows with the Beaufort force, other values as numbers, in OSD pills; labels that would come closer than 10 px are left out. A tap names the nearest station within 30 km. |
| `picker.py`, `shown_now.py`, `overlay_row.py`, `variant_row.py` | The picker dialog, its first group *Shown Now*, a row with an overlay's switch, a row for a layer with variants. Their handlers on own children are `weakly()` ([closed dialogs](radar-architecture.md#closed-dialogs)). |
| `legend.py`, `overlay_notes.py`, `settings.py` | The legend widget (with `heading()`), the overlay lines below it, the saved choice (`settings.ini`, `[layers]`). |

- The radar stays its own base layer with its own timeline and
  crossfade. With a DWD base layer, the time bar shows that layer's
  steps (`Fri 14:00`, "Forecast +5 h", dates for daily layers) and the
  radar is hidden; the nowcast sentence below the map stays. The
  weekday is decided by the clock (`demo.now()`), not by the layer's
  "now" step; six or more days away the day of the month is added
  (`Thu 24 13:00`). When every step is in the future (forecast sums
  that start after the model run) none is "Now": the bar is unfilled
  and the first step says how far it is from the clock ("Forecast
  +4 h"). Whole hours below 3 h read "+1 h"; daily forecasts read
  "Forecast, tomorrow", "Forecast, in 2 days".
- Picker rows ([decision](decisions/layer-picker-rows.md), issues #92,
  #145): a tap on any row uses its radio button or switch. A layer with
  variants is a `VariantRow`: the subtitle is "variant · note" and
  wraps, so no value is cut at 360 px; the button at its end (44 px)
  opens the list of variants. Choosing one, also the ticked one, shows
  the layer.
  Notes are plain words; "overlay" is not written, the switch says it.
- *Shown Now* is the picker's first group (issue #150): the base layer
  and every overlay that is on, with their variants and switches, in the
  list's order. The list below repeats them, and the two follow each
  other. The base layer has no radio button there: it can only be
  replaced, in the list. When a tap in the list makes the group grow or
  shrink, the page scrolls by as much, so the tapped row stays under the
  finger.
- A new start opens with the rain radar, whatever base layer was shown
  last, and with the stored overlays (issue #150,
  [decision](decisions/start-with-the-radar.md)).
- The legend has a heading: the layer and its variant
  ("Temperature · Europe model"), below it the `details` of that variant
  (`Variant.details`, else the layer's) in dim text, and at its end the
  button **Rain Radar**, one tap back to the radar (issue #150); it shows
  as soon as the layer is chosen. At 360 px the heading wraps and only
  the details end in "…", so the variant is never cut. The header's "Updated …" is about the
  base layer shown (`timeaxis.updated()`): the model run, else the
  latest step that is not in the future; with the weekday ("Updated Sat 21:00") when that
  is not today, a date for daily layers (`timebar.updated()`);
  nothing for layers without time steps. The legend's accessible label
  names the layer also while its legend loads.
- Overlays have no legend, so each one shown is a line of its own below
  the legend (`overlay_notes.py`, issue #104): the layer and variant,
  its `details` in the same style as the legend heading ("Automatic
  Nowcast Warnings · Analysis", "NowCastMIX, moved forward 60 min"), and
  a × that takes it off the map (issue #150). The × is a 44 px target,
  so each line is 44 px high; the lines take at most two and a half of
  that from the map and scroll beyond it, and on a short window they give
  way down to about one (in landscape at 720×360 three lines were cut off
  at the window's edge, Locate with them). Not a
  tooltip and not a tap toast: both are hidden until found, and the toast
  only exists for layers with a tap value. The manager's `overlays`
  signal updates the lines; they show also while the radar is the base
  layer.
- Layers are drawn by the same texture layer as the radar
  (`cirro/radar_layer.py`), base layers behind the radar, overlays
  behind the pins.
- `app.layers` opens the picker, `app.show-layer("id:variant")` shows a
  layer (for screenshots and tests). In demo mode the choice is neither
  read nor saved.
- Store screenshot of a layer (issue #74): `tests/data/demo/layers/`
  holds the temperature layer (`Icon-eu_reg00625_fd_gl_T`) as recorded
  on 2026-11-22 04:53 UTC: its capabilities, legend JSON and three
  `GetMap` images (04:00, 05:00, 06:00 UTC, 813×800 px over 46.5–56 °N,
  2.5–18 °E), plus `recorded.json` with the time and area.
  `release.toml` shows it with `app.show-layer('temperature')`. To
  record another layer, fetch its answers with `wms.get()` and save
  them under the names `demo.file_for(url)` gives; never edit them.
- Checked on 2026-11-07: every catalogue entry and variant (137) loads
  its capabilities, an image and its legend from the live server;
  screenshots at 360×720 (light and dark) and 1000×700.

## A step that fails while playing

Playback waits for the next step and selects nothing meanwhile, so a
failed request for it (a timeout, a dropped connection) has to be
repeated by the layer itself (issue #198):

- Each of the next four steps that fails is asked for again 3 s later,
  at most twice (`retries.py`); selecting a step, moving the map, Retry
  and a window that is seen again start the count anew. This is on top
  of the one immediate repeat in `cirro/geoserver/wms.py`.
- When the next step is given up while the bar plays, playback stops and
  the toast "Layer not available" shows; its Retry loads the steps and
  plays on. An offline phone gets there in about 10 s; against a server
  that lets every request time out (30 s) it takes over 1.5 min.
- While paused nothing is said, because the step shown is there. Play
  selects the shown step again, which asks for the given-up ones.

# Layers Cirro shows

| Group | Layers (WMS names, shortened) | Issue | Milestone |
|---|---|---|---|
| Precipitation radar | own RV decoder (default base layer) | – | done |
| Warnings | `Warnungen_Gemeinden_vereinigt`, `Warnungen_Gemeinden`, `_Kueste`, `_Binnenseen`, `_Landkreise`; `Autowarn_Analyse`, `_Vorhersage` | [#22](https://github.com/nexumia-de/cirro/issues/22) | M4 |
| Lightning, thunderstorms | `Blitzdichte`, `NCEW_EU`, `Gewittercluster`, `K3D_EVAL_*`, `Accumulated_Flash_Area`, `Accumulated_Flash_Geometry` | [#63](https://github.com/nexumia-de/cirro/issues/63) | M6 |
| Satellite | `Satellite_meteosat_1km_euat_rgb_day_hrv_and_night_ir108_3h`, `Satellite_worldmosaic_3km_world_ir108_3h` | [#64](https://github.com/nexumia-de/cirro/issues/64) | M6 |
| Temperature | `Icon_reg025_fd_sl_T2M`, `Aicon_reg025_fd_sl_T`, `Icon-eu_reg00625_fd_gl_T`, `GefuehlteTemp*`, `RBSN_T2m` | [#65](https://github.com/nexumia-de/cirro/issues/65) | M6 |
| Precipitation forecast and totals | `Icon-eu_…_TOTPREC01H/03H/12H/24H`, `Icon_…_TOTPREC06H/12H/24H`, `Icon-eps_…_TOTPREC24H`, the accumulated `…_TOTPREC` of ICON, ICON-EU and AICON (`Aicon_…_TOTPREC`, `…06H`); `RADOLAN-RW/SQ/D3/W1–W4/SM/SJ/SY`, `RADOLAN-prozJ/M/Y/Z`, `SF-Produkt`, `SF-Produkt_(0-24)`, `RBSN_RR` | [#66](https://github.com/nexumia-de/cirro/issues/66) | M6 |
| Wind arrows, wind at a place | WFS `RBSN_FF` (own drawing) | [#58](https://github.com/nexumia-de/cirro/issues/58), [#59](https://github.com/nexumia-de/cirro/issues/59) | M6 |
| Gusts, severe weather probabilities | `Icon-eps_…_VMAX10M12H`, `icon-d2-eps_ecwarn_…_pVMAX10MgtX`, `icon-eu-eps_ecwarn_…`, `…_FP`, `Icon_…_UV10M`, `Aicon_…_UV10M` | [#67](https://github.com/nexumia-de/cirro/issues/67) | M6 |
| Air pressure | `Icon-eu_…_QFF` (isobars), `Icon_…_PMSL`, `Aicon_…_PMSL`, `Icon-eps_…_PMSL` | [#68](https://github.com/nexumia-de/cirro/issues/68) | M6 |
| Pollen, UV, health weather | `Pollenflug`, `Biowettervorhersage`, `UVIndex`, `UVZeit`, `UVZeit_Global_CL`, `UVI_*`, `UV_Dosis_*` | [#69](https://github.com/nexumia-de/cirro/issues/69) | M6 |
| Sea state | `Cwam_…_*`, `Ewam_…_*` (wave height, period, direction) | [#70](https://github.com/nexumia-de/cirro/issues/70) | M6 |
| Station measurements | `RBSN_T2m`, `RBSN_RH`, `RBSN_RR`, `RBSN_VPGB` (WFS, own drawing) | [#71](https://github.com/nexumia-de/cirro/issues/71) | M6 |
| Climate maps (30-year means) | `TAMM/TADNMM/TADXMM_…`, `RSMS_…`, `SDMS_…`, `SISMM_…`, `*days_annual_map_normals_*`, `BRD_1km_winddaten_*` | [#72](https://github.com/nexumia-de/cirro/issues/72) | backlog |

# Left out, and why

The remaining layers are not weather for the public, duplicate a layer
above, or are base maps Cirro already has from OSM. A catalogue entry
can still add any of them later.

- **Duplicates of the radar**: `Niederschlagsradar` (alias of RV),
  `Radar_rv_product_1x1km_ger`, `Radar_wn-analysis_1x1km_ger`,
  `Radar_wn-product_1x1km_ger` (reflectivity), `RADOLAN-RY`. Cirro decodes RV itself.
- **Upper air, for experts**: `Icon_reg025_fd_pl_*` and
  `Icon-eps_reg025_fd_pl_*` (geopotential, temperature, humidity, wind
  and vertical motion on pressure levels), `Hoehe_icon`.
- **Network monitoring**: `CLIMAT_*`, `INPUT_FORMAT_*`,
  `MONTH_YEAR_GROUP`, `PERCENTAGE_CLIMAT_REGION`,
  `PERFORMANCE_INDICATOR*`, `EUCOS_*`, `Ceilometer`, `E-PROFILE`,
  `Trajectories`, `Polarstern` (2019–2020 expedition),
  `ICON-EPS_meteograms`, `EEVIEW_*`, `Prob_sunny_days`, `Uv_Stationen`.
- **Special simulations**: `ORKA-DE_*` (cold-air flow simulations
  for planning), `K3D_EVAL_available_timestamps`.
- **Base maps and boundaries**: `Natural_Earth_Map`, `bluemarble`,
  `GRAY_HR_SR_OB_DR`, `Laender`, `VG250_Gemeinden`,
  `KV_VG250_BUNDESLAENDER_2020`, `BRD_Orte`, `Gewaesser`,
  `Gewaessernetz_Deutschland_fein`, `Einzugsgebiete_DE`,
  `Lat_Lon_Gitternetz`, `ne_10m_graticules`, `WMO_REGIONS`,
  `Icon-eu_Modelarea`, `dominant_landuse`, `depth_to_rock`,
  `euro24_poi`, and the warning *areas* `Warngebiete_*`,
  `Pollenfluggebiete` and `Biowettergebiete` (the layers above already
  draw them filled).

# Design rules for every layer

- English titles and legends of Cirro's own; DWD's legend images are
  German, black on white and have no dark mode.
- Colour is never the only carrier: legend labels, and the tap value
  in words ([design](../../phosh-toolkit/docs/design.md)).
- "Source: Deutscher Wetterdienst" stays visible next to the map for
  every DWD layer. Layers with geometry from others carry that note
  too: the warning areas say "Copyright GeoBasis-DE / BKG 2019 (Daten
  modifiziert)" in their abstract (`Warngebiete_*`, `VG250_Gemeinden`),
  so the warning layers drawn on them get the BKG note as well (as in
  the [warning decision](decisions/warning-product.md)). Satellite
  images (EUMETSAT) get their attribution checked before release.
- Bandwidth: one image per view and time step (2–130 KB at 230×300 px
  on 2026-11-07), cached on disk; measure on the phone with the first
  layers.

# Pitfall

`Gdk.RGBA(red=…, alpha=…)` ignores its arguments in PyGObject (a
`DeprecationWarning` says so) and gives a fully transparent colour: the
first station layer drew nothing. Use `Gdk.RGBA()` and `parse()`.
