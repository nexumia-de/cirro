---
type: Reference
title: Data sources
description: DWD open data products and other services Cirro uses, what is known about each and what still has to be verified.
tags: [data, dwd, radar, radvor, wms, wfs, wind, warnings, cap, mosmix, brightsky, dmi, osm]
generated: { by: claude-code/2.1.310, at: 2026-10-26T06:30:00Z }
sources:
  - id: dwd-radar-products
    resource: https://www.dwd.de/EN/ourservices/radar_products/radar_products.html
    title: DWD, Radar products
  - id: sdwf-40
    resource: https://github.com/FL550/simple_dwd_weatherforecast/issues/40
    title: "simple_dwd_weatherforecast #40: DE1200_RV_LATEST.tar.bz2 is no longer updated"
  - id: rain-warner-9
    resource: https://github.com/nodomain/ha-rain-warner/issues/9
    title: "ha-rain-warner #9: DWD switched RV composite to new files"
  - id: wetterdienst-3285
    resource: https://github.com/earthobservations/wetterdienst/pull/3285
    title: "wetterdienst #3285: read the ODIM HDF5 layout of the composites"
  - id: ha-dwd-precip
    resource: https://github.com/Hoffmann77/ha-dwd-precipitation
    title: ha-dwd-precipitation (RADVOR RS/RV, HymecNG usage)
  - id: breezy-3010
    resource: https://github.com/breezy-weather/breezy-weather/issues/3010
    title: "breezy-weather #3010: Bright Sky precipitation nowcasting"
  - id: radar-card
    resource: https://github.com/jpettitt/weather-radar-card/releases/tag/v3.4.0
    title: weather-radar-card v3.4.0 release notes (DWD WMS layers)
  - id: dwd-legal
    resource: https://www.dwd.de/DE/service/rechtliche_hinweise/rechtliche_hinweise_node.html
    title: DWD legal notice (Rechtliche Hinweise)
  - id: dwd-source
    resource: https://www.dwd.de/EN/service/legal_notice/templates_dwd_as_source.html
    title: DWD rules for acknowledging the DWD as source
  - id: osm-tile-policy
    resource: https://operations.osmfoundation.org/policies/tiles/
    title: OSMF tile usage policy
  - id: dwd-warn-overview
    resource: https://www.dwd.de/DE/leistungen/opendata/help/warnungen/dwd_warnings_products_overview_en_pdf.pdf
    title: DWD, Product overview DWD Alerts (2020-02-20)
  - id: dwd-cap-profile
    resource: https://www.dwd.de/DE/leistungen/opendata/help/warnungen/cap_dwd_profile_en_pdf_2_1_14.pdf
    title: DWD, CAP DWD profile v2.1.14 (2023-10-17)
  - id: dwd-warn-codes
    resource: https://www.dwd.de/DE/leistungen/opendata/help/warnungen/warning_codes_pdf.pdf
    title: DWD, warning event codes and levels (2024-02-01)
  - id: dwd-mosmix-catalog
    resource: https://www.dwd.de/DE/leistungen/met_verfahren_mosmix/mosmix_stationskatalog.cfg?view=nasPublication&nn=16102
    title: DWD, MOSMIX station catalogue
  - id: brightsky-home
    resource: https://brightsky.dev/
    title: Bright Sky home page (terms section)
  - id: dmi-radar-data
    resource: https://www.dmi.dk/friedata/dokumentation/radar-data
    title: DMI, Radar Data (free data documentation)
  - id: dmi-radar-api
    resource: https://www.dmi.dk/friedata/dokumentation/radar-data-api
    title: DMI, Radar Data API
  - id: dmi-auth
    resource: https://www.dmi.dk/friedata/dokumentation/authentication
    title: DMI, Authentication (API keys dropped on 2025-12-02)
  - id: dmi-terms
    resource: https://www.dmi.dk/friedata/dokumentation/terms-of-use
    title: DMI, Terms of Use (CC BY 4.0)
  - id: nominatim-policy
    resource: https://operations.osmfoundation.org/policies/nominatim/
    title: OSMF, Nominatim Usage Policy (read live from the phone on 2026-12-01)
  - id: osm-legal-faq
    resource: https://osmfoundation.org/wiki/Licence_and_Legal_FAQ
    title: OSMF, Licence and Legal FAQ (through a web search on 2027-01-01)
  - id: osm-attribution
    resource: https://osmfoundation.org/wiki/Licence/Attribution_Guidelines
    title: OSMF, OpenStreetMap Attribution Guideline (read live from the phone on 2026-12-01)
  - id: dmi-nowcast
    resource: https://github.com/fink42/dmi-nowcast
    title: "dmi-nowcast: third-party STEPS nowcast from DMI composites (README, fetch.py, parse.py, geo.py)"
---

# Status of this file

Sections 10 and 11 were checked against the live GeoServer on
2026-11-07. Sections 1 and 2 were checked against the live services on 2026-10-24
around 21:15 UTC (milestone M0 of the [roadmap](roadmap.md)); facts
marked *(live)* come from that check, footnoted facts from web research.
Section 3 (Bright Sky), 4 (warnings) and 5 (forecasts) were checked
against the live services on 2026-10-25 20:45 UTC – 2026-10-26 06:00 UTC
for the M4/M5 decisions. Section 6 is from web research only. Section 7
was checked against the live DWD pages on 2026-10-25. Section 8 (DMI) is
from DMI's documentation as quoted by web search and from third-party
code only: every DMI host was blocked in the cloud environment
(proxy `403`, 2026-10-26), so nothing in it is verified live. Section 9
(Nominatim): the API answers were checked live on 2026-10-26; the usage
policy page was blocked (proxy `403`), so the policy facts are from
memory of the published policy and still to be checked against it.

# 1. RADVOR RV nowcast composite (primary radar data)

DWD's radar nowcast: precipitation amount per 5 minutes on a 1 km grid
over Germany, analysis plus forecast up to +2 h, refreshed every
5 minutes.[^dwd-radar-products][^ha-dwd-precip]

- Directory: `https://opendata.dwd.de/weather/radar/composite/rv/`.
- **Format change on 2026-10-20**: the old
  `DE1200_RV_LATEST.tar.bz2` (RADOLAN binary) stopped updating on
  2026-10-20 07:55 UTC and returns 404 since 2026-10-22. It is replaced
  by `composite_rv_YYYYMMDD_HHMM.tar` and `composite_rv_LATEST.tar`
  (plain, uncompressed tar).[^sdwf-40][^rain-warner-9] Libraries and
  blog posts older than that describe the dead format.
- A sibling product WN (reflectivity `DBZH`, same layout,
  `composite_wn__LATEST.tar` with two underscores) exists.[^wetterdienst-3285]

## Files and update cadence *(live)*

- `composite_rv_LATEST.tar` is a copy of the newest timestamped tar
  (same size and `Last-Modified`). Files appear about 3–4 min after
  their nominal time (`…_2110.tar` at 21:13:21 UTC).
- The directory keeps **48 hours** of timestamped tars (576 files,
  oldest `composite_rv_20261022_2115.tar` on 2026-10-24 21:15), so past
  frames for the time bar are available.
- Tar size depends on the weather: **1.9 MB** (dry) to **11 MB** (wide
  rain) seen within 48 h; 11.6 MB on 2026-10-25 at 11:55 UTC. Polling LATEST every 5 min therefore costs up
  to ~130 MB per hour on a rainy day.
- The server sends `ETag`, `Last-Modified` and `Accept-Ranges: bytes`;
  `If-Modified-Since` and `If-None-Match` both return `304`. Combined
  with `Range: bytes=0-511`, a matching `If-None-Match` also returns
  `304` and a different one `206` (checked 2026-10-25), which is how
  Cirro polls.
- **Range requests work** (`206`): the `_000` member is the first entry
  of every tar, so a past frame needs only the 512-byte tar header
  (`Range: bytes=0-511`, gives the member size) and then
  `bytes=512-(511+size)`, about 0.1–0.5 MB instead of the whole tar.

## Tar contents *(live)*

- 25 members `composite_rv_<YYYYMMDD_HHMM>_<lead>-hd5`, lead
  `000` … `120` in 5-min steps, each 80–460 KB (561 KB seen for the
  23:40 UTC analysis on 2026-10-24 in wide rain).
- `/what`: `object=COMP`, `date`/`time` = analysis time (same in all 25
  members), `version=H5rad 2.3`; `/@Conventions=ODIM_H5/V2_3`.
- `/dataset1/what`: `startdate`/`starttime` … `enddate`/`endtime` is
  the 5-min accumulation interval; `endtime` is the valid time
  (analysis + lead). `prodname=RV_top_view`, `product=MAX`.
- `/how/simulated`: `"False"` for lead 000, `"True"` for forecasts.
  `/how/nodes` lists the 17 radar sites; `incomplete_nodes` and
  `missing_nodes` are empty strings when all sites deliver.
- Data: `/dataset1/data1/data`, **`uint32`**, shape **(1200, 1100)**
  (rows × columns), one gzip-6 chunk.
- `/dataset1/data1/what`: `quantity=ACRR`, `gain=0.001`,
  `offset=-0.001`, `nodata=4294967295` (2³²−1, outside the radar
  coverage, about 47 % of the grid), `undetect=0` (no precipitation).
  Value in mm per 5 min = raw × gain + offset. Maximum seen: raw 2333
  (2.3 mm per 5 min), so values fit in `uint16`.

## Grid and projection *(live)*

- `/where/projdef`: `+proj=stere +lat_ts=60 +lat_0=90 +lon_0=10
  +x_0=543196.83521776402 +y_0=3622588.8619310022 +units=m +a=6378137
  +b=6356752.3142451802 +no_defs` (polar stereographic on WGS84, the
  catalog path is `DWD/DE1200_WGS84/RV`).
- `xsize=1100`, `ysize=1200`, `xscale=yscale=1000` m.
- Corners (degrees): UL 55.8621 N 1.4633 E, UR 55.8454 N 18.7316 E,
  LL 45.6964 N 3.5670 E, LR 45.6846 N 16.5809 E.
- Projecting the corners with pyproj gives x/y = (−500, 500),
  (1099500, 500), (−500, −1199500), (1099500, −1199500): the grid spans
  x ∈ [−500, 1099500] m and y ∈ [−1199500, 500] m, i.e. the corner
  coordinates are the **outer edges**, offset half a cell from the
  origin. Row 0 is the northern edge (all `nodata`, as is the last row).
- A recorded member is in `tests/data/composite_rv_20261024_2110_000-hd5`;
  `tests/test_rv_sample.py` pins this layout.

# 2. DWD GeoServer WMS (pre-rendered radar images)

`https://maps.dwd.de/geoserver/dwd/wms` *(live, `GetCapabilities` 1.3.0,
988 KB)*:

- Service `AccessConstraints`: `https://www.dwd.de/copyright`, `Fees`:
  none.
- CRS list includes `EPSG:3857` (and `EPSG:4326`, `EPSG:25832`, …).
- Radar layers (all with style of the same name in lower case):
  - `Radar_rv_product_1x1km_ger` "Deutsches Radarkomposit Analyse und
    Vorhersage (RV)": dimension `time`
    `2026-10-21T00:00Z/2026-10-24T23:10Z/PT5M` (≈ 3.5 days back to +2 h),
    default `current`, plus `REFERENCE_TIME` (default = latest analysis).
  - `Niederschlagsradar`: same dimensions as the RV layer.
  - `Radar_wn-product_1x1km_ger` (reflectivity, analysis + forecast) and
    `Radar_wn-analysis_1x1km_ger` (analysis only, no forecast).
  - `Radar_eucom_zeros`: no-data/no-echo mask.
- `GetMap` with `layers=dwd:Radar_rv_product_1x1km_ger`,
  `crs=EPSG:3857`, `TIME=<analysis + 120 min>`, 512×512 PNG works
  (`200`, RGBA, ~45 KB). The image is **not** transparent where it is
  dry: "no echo" is painted white and the area outside coverage grey, so
  as a map overlay it needs a different style or post-processing.
- Its rendering of the RV layer lines up pixel-exactly with our own
  reprojection of the same frame; its yellow class starts at about
  3 mm/h (M1 alignment check in [radar architecture](radar-architecture.md)).

- `GetFeatureInfo` (`info_format=application/json`) at one point with
  `time=<analysis>/<analysis + 120 min>` and `dim_reference_time`
  returns all 25 steps in one answer (≈ 5 KB), property `RV_ANALYSIS`
  in mm per 5 min (×12 = mm/h), about `-0.001` where dry. Checked live
  on 2026-11-22 04:50 UTC against the RV tar of the same analysis at
  five rainy cells and over a whole series: equal to the decoded values
  (one step differed by one cell at a grid edge). Recorded in
  `tests/data/wms/info-rv-series.json`; used for notifications
  ([notifications](notifications.md)).

This is the fallback radar source and the source for extra map layers
(warnings, lightning) in M6.

# 3. Bright Sky API (point values, JSON)

`https://api.brightsky.dev/radar?lat=…&lon=…&distance=…` returns the RV
composite around a point as JSON; `precipitation_5` in 0.01 mm per
5 min, 5-min steps, 2 h forecast only when `last_date` is set (default
1 h). Cells outside the coverage return 0, which looks like "no
rain".[^breezy-3010] It is a third-party service with no SLA (it stalled
for a day on 2026-10-01).[^breezy-3010]

## `/weather`, `/current_weather`, `/alerts` *(live, 2026-10-25/26)*

- No API key. Terms on the home page: "free-to-use for all purposes";
  "the DWD's Terms of Use apply to all data you retrieve through the
  API".[^brightsky-home] Maintained by one person in spare time.
- `/weather?lat=50.11&lon=8.68&date=2026-10-25&last_date=2026-11-05`
  (Frankfurt): 263 hourly records from 2026-10-25T00:00Z to
  2026-11-04T22:00Z, 115 KB JSON (gzip served on request). Past hours
  come from observation stations (`observation_type: current`), future
  hours from the nearest MOSMIX station (`forecast`, here
  "FRANKFURT-SACHSENH." 1.1 km away); `sources` lists each one, and
  `fallback_source_ids` names a second station for fields the first
  lacks. Fields: temperature, dew point, humidity, pressure, wind
  speed/direction/gusts, cloud cover, visibility, precipitation,
  `precipitation_probability`, sunshine, solar, plus a derived
  `condition` and `icon` (e.g. `rain`, `cloudy`). Units are metric
  (°C, km/h, mm).
- Outside Germany it uses the same worldwide MOSMIX stations:
  Copenhagen returned observations from "KOPENHAGEN" and "MALMO" and the
  forecast of "KOPENHAGEN" (8.4 km).
- `/current_weather` merges the last 10/30/60-min observations of the
  nearest stations into one record (2 KB).
- `/alerts?lat=…&lon=…` returns the DWD warnings for the warn cell of
  the point in German and English (headline, description, instruction,
  severity, onset/expires, `event_code` = DWD `II`) plus the cell
  (`warn_cell_id`, name, district).
- No `ETag`, `Last-Modified` or `Cache-Control` headers: the app has
  to cache by its own rules.

# 4. Warnings (M4) *(live, 2026-10-25 20:45 UTC; CAP rechecked 2026-11-22 04:45 UTC)*

DWD publishes its official warnings as CAP 1.2 XML on open data, as WMS
and WFS layers of the GeoServer, and as a JSON file.[^dwd-warn-overview]

## CAP on open data

- Base `https://opendata.dwd.de/weather/alerts/cap/` with 12
  directories: `{COMMUNEUNION,DISTRICT}_{DWD,CELLS,EVENT}_{STAT,DIFF}`.
  `COMMUNEUNION` = fused municipality areas, `DISTRICT` = districts;
  `DWD` = cell-based with DWD update logic (severe warnings are
  cancelled explicitly), `CELLS` = cell-based neutral logic, `EVENT` =
  event-based; `STAT` = full current status, `DIFF` = changes
  only.[^dwd-warn-overview]
- Files: `Z_CAP_C_EDZW_<yyyyMMddHHmmss>_PVW_STATUS_PREMIUMDWD_COMMUNEUNION_<lang>.zip`,
  `<lang>` = `DE`, `EN`, `FR`, `ES`, `MUL` (all languages in one, ~4 MB),
  plus a `…_LATEST_…` copy per language. The server sends `ETag` and
  `Last-Modified`; `If-None-Match` returns `304`.
- Cadence: a new file whenever warnings change; 162 (2026-10-24) and
  204 (2026-10-25 until 20:45 UTC) `DE` status files per day in
  `COMMUNEUNION_DWD_STAT`. The directory keeps about 48 h (oldest
  2026-10-23 20:56 UTC).
- Size of one `DE` status zip: 0.18–0.78 MB in those two windy days
  (1.3 MB unpacked for 39 warnings on 2026-10-25 20:44 UTC). `DIFF`
  zips are mostly empty (22 bytes, median), up to 0.39 MB.
- One XML file per warning (`<identifier>` `2.49.0.0.276.0.DWD.PVW.<ms>.<uuid>.DEU`).
  `<msgType>` `Alert` or `Update` (with `<references>`), `<status>`
  `Actual`; `<info>` has `<event>` (e.g. `STURMBÖEN` / EN `gale-force gusts`),
  `<severity>` `Minor`/`Moderate`/`Severe`/`Extreme` (= levels 1–4,
  yellow/orange/red/dark pink), `<urgency>`, `<certainty>`
  (`Observed`/`Likely`), `<onset>`, `<expires>`, `<headline>`,
  `<description>`, `<instruction>`, `<parameter>`s (e.g. `gusts`
  `65-85 [km/h]`), and `<eventCode>`s `II` (event type, e.g. 52; the
  profile says not to assume it is a number), `GROUP` (`WIND`, …),
  `AREA_COLOR` (DWD's RGB, e.g. `251 140 0`), `PROFILE_VERSION`
  `2.1.14` and `LICENSE` `© GeoBasis-DE / BKG 2021 (Daten modifiziert)`
  (the geometry's licence).[^dwd-cap-profile][^dwd-warn-codes]
- Areas, as found on 2026-11-22 (`EN` status, 50 warnings, 394 KB zip,
  3.98 MB unpacked, `ETag` and `304` confirmed): each land warning has
  one or more `<area>`s with `<areaDesc>` "polygonal event area", a
  `<polygon>` (lat,lon pairs, first point repeated at the end) and, for
  17 of 48, `<geocode>` `EXCLUDE_POLYGON` whose value is a hole in the
  same lat,lon format. Next to them are the warn cell areas (14 141 in
  that file): `<areaDesc>` with the municipality name and `<geocode>`
  `WARNCELLID` (e.g. `716051104`), no polygon. Every area has
  `<altitude>`/`<ceiling>` in feet (e.g. warnings above 1000 m only;
  `0.0`/`9842.5197` = all heights). The two sea warnings (sender "DWD /
  Seewetterdienst Hamburg") had only a warn cell area, no polygon and no
  `<expires>`. Warning a saved place therefore needs only a
  point-in-polygon test on the CAP itself; no extra geometry download.
  Times carry the offset (`2026-11-22T04:24:00+01:00`). Recorded in
  `tests/data/cap/`.
- The warn cell list `cap_warncellids_csv.csv` (11 828 cells: id, name,
  short name, state) and shapefiles for municipalities, districts,
  coast and sea are on DWD's open data help page.

## GeoServer WMS/WFS

- WMS layers (GetCapabilities): `Warnungen_Gemeinden`,
  `Warnungen_Gemeinden_vereinigt`, `Warnungen_Landkreise`,
  `Warnungen_Kueste`, `Warnungen_Binnenseen`, all queryable, no `time`
  dimension (current status only), German only; plus the warn area
  outlines `Warngebiete_*`.
- `GetMap` of `dwd:Warnungen_Gemeinden_vereinigt`, `EPSG:3857`,
  512×512 PNG, `transparent=true`: `200`, 58 KB, transparent outside
  warnings (unlike the radar layer), warning areas in the DWD colours
  at 80–96 % opacity.
- WFS on the same server (`/geoserver/dwd/ows?service=WFS`,
  `outputFormat=application/json`) returns the warnings as GeoJSON with
  all CAP fields as properties (`WARNCELLID`, `EVENT`, `SEVERITY`,
  `EC_II`, `ONSET`, `EXPIRES`, `HEADLINE`, `DESCRIPTION`,
  `INSTRUCTION`, `EC_AREA_COLOR`, …). Filtering works:
  `CQL_FILTER=INTERSECTS(THE_GEOM,POINT(53.97 9.23))` (lat lon) or
  `CQL_FILTER=WARNCELLID=801051012` with `propertyName=…` gave 2
  warnings in 0.8–1 KB (0.6 s). No `ETag`/`Last-Modified`.
- `https://www.dwd.de/DWD/warnungen/warnapp/json/warnings.json` is
  listed in DWD's open data product overview (districts, German, no
  polygons).[^dwd-warn-overview] Not checked further: its path belongs
  to the warning app and CAP covers the same content.

## Attribution

Warnings are DWD geodata under CC BY 4.0 (section 7). Shown unchanged,
they carry "Source: Deutscher Wetterdienst"; changed warnings must not
carry the DWD source note.[^dwd-source] Drawing the polygons also uses
BKG geometry, whose note is in the CAP `LICENSE` code.

# 5. Forecasts *(live, 2026-10-25/26)*

Not used: the forecast view was dropped
([decision](decisions/scope-radar-focus.md)). The facts stay in case
the decision is revisited.

## MOSMIX on open data

- `https://opendata.dwd.de/weather/local_forecasts/mos/` has
  `MOSMIX_L`, `MOSMIX_S` and `MOSMIX-SNOW_S`.
- **MOSMIX_L**: four runs a day (files `…_2026102503`, `…09`, `…15`,
  `…21`, published about 1 h 15 min after the run hour, e.g. 04:16 UTC).
  `single_stations/<id>/kml/MOSMIX_L_LATEST_<id>.kmz` exists for 6 045
  stations worldwide (Frankfurt `10637`, Copenhagen `06180`); one KMZ is
  18 KB (344 KB KML inside, ISO-8859-1). `ETag`/`Last-Modified`, and
  `If-None-Match` returns `304`. `all_stations/` has one KMZ of 81–84 MB
  per run.
- The KML of 2026-10-25 15 UTC for Frankfurt: issuer DWD, models ICON
  12 UTC and ECMWF/IFS 00 UTC, **247 hourly steps** (2026-10-25 16:00Z
  to 2026-11-04 22:00Z, about 10 days), **114 elements** (`TTT`
  temperature in K, `Td`, `TX`/`TN`, `FF`/`DD`/`FX1` wind in m/s, `PPPP`
  pressure in Pa, `N` cloud cover, `ww` present weather code, `RR1c`
  precipitation, `wwP`/`R101`… probabilities, `SunD1` sunshine, `VV`
  visibility, …), station name and coordinates `8.6,50.05,111.0`.
- **MOSMIX_S**: hourly runs but only as one all-stations KMZ of about
  37 MB per run, so not usable on a phone.
- The station catalogue (id, name, position, height) is a 300 KB text
  file on www.dwd.de.[^dwd-mosmix-catalog]
- Observations for "current conditions": `weather/weather_reports/poi/<id>-BEOB.csv`
  for 974 stations, hourly, German headers, decimal comma
  (e.g. `10637-BEOB.csv`).

## Bright Sky `/weather`

Wraps exactly these MOSMIX_L forecasts and the observations as JSON
around a point; see section 3.

# 6. Base map

OpenStreetMap raster tiles through libshumate (see the
[map decision](decisions/map-libshumate.md)). The OSMF tile policy
requires a valid `User-Agent`, attribution, client-side caching and no
bulk or offline prefetching.[^osm-tile-policy] If that becomes a
problem, switch to another tile provider; the tile URL is a setting.

# 7. Licences and attribution *(live, 2026-10-25)*

- DWD: all freely accessible geodata and geodata services may be reused
  under **CC BY 4.0** with a source note.[^dwd-legal] Geodata includes
  all meteorological weather and climate information with a location.
- The source note goes **immediately next to the information used**:
  "Source: Deutscher Wetterdienst" for unchanged data. For processed
  data DWD expects an alteration note such as "Based on data from
  Deutscher Wetterdienst, gridded data reproduced graphically", and at
  least a mention in a central list of references.[^dwd-source] Changed
  official warnings must not carry the DWD source note (relevant for
  M4).
- Cirro reprojects and colours the RV grid. The map shows "Based on
  data from Deutscher Wetterdienst" next to the radar. One owner,
  `cirro/attribution.py`, composes that note from the radar's provider
  (DMI's note in Denmark, section 8) and the credits of the DWD map
  layers shown; the window and the layer manager only report changes
  to it, so neither overwrites the other's part;
  the full alteration note "…, gridded data reproduced graphically" did
  not fit next to the scale bar at 360 px, so it is in the About dialog
  (the central list of references DWD expects for processed data) with
  the CC BY 4.0 link (`cirro/about.py`). Text form only: no DWD logo (see
  `AGENTS.md`).
- OSM: "© OpenStreetMap contributors" on the map, first in the source
  note, and in the About dialog, with a link to the ODbL copyright page.
  libshumate's own text, "Map Data ODBL OpenStreetMap Contributors, Map
  Imagery CC-BY-SA 2.0 OpenStreetMap", is not shown: it took the room of
  the other credits on a low map (issue #215), and it is out of date. The
  CC BY-SA 2.0 note is asked for only with tiles downloaded from osm.org
  before 2020-07-01.[^osm-legal-faq] (Read through a web search on
  2027-01-01; the page itself is blocked in the cloud environment.)
- Recorded DWD sample data in `tests/data/` is marked `CC-BY-4.0`,
  copyright Deutscher Wetterdienst, in `REUSE.toml`.

# 8. DMI radar (Denmark) *(live, 2026-11-22 05:45 UTC)*

Checked live once the hosts were allowed (2026-11-22), recorded in
`tests/data/dmi/` (two composites and an item list), used by
`cirro/dmi.py` and `cirro/dmi_source.py`:

- `GET …/collections/composite/items?datetime=<start>/..&sortorder=datetime,DESC&limit=40`
  without a key answered a STAC FeatureCollection; `id` is the file name
  (`dk.com.202611220530.500_max.h5`), `properties.scanType` alternates
  `fullRange` (minutes 0, 10, …) and `doppler` (5, 15, …), and
  `created` was 8–13 min after `datetime`. The download is about 40–48 KB
  (`application/x-hdf5`), without `ETag` or `Cache-Control`.
- File: `Conventions` `ODIM_H5/V2_0`; `/what`: `gain` 0.5, `offset`
  −32, `nodata` 255, `undetect` 0, `date`/`time` (scan start, e.g.
  `053001`), `product` `DBZH`; `quantity` `DBZH` sits on the
  `dataset1/data1` group itself; `/how`: `zr-a` 200, `zr-b` 1.6
  (Marshall–Palmer); data `uint8` 1728 × 1984 (rows × columns), gzip.
- `/where`: `projdef` `+proj=stere +ellps=WGS84 +lat_0=56 +lon_0=10.5666
  +lat_ts=56`, `xscale`/`yscale` 500, corners UL (3 °E, 60 °N),
  UR, LL, LR. UL and LR project 1983 × 1727 cells apart, so the
  corners are cell centres. PROJ ignores `lat_ts` for an oblique
  stereographic projection; Cirro's own projection matches pyproj to
  1e-6 m.
- In the 05:30 full-range scan, 46 % of the grid is `nodata` (beyond the
  radars' range); 05:30 had at most 5.2 mm/h after the Z–R conversion.
- Terms (`www.dmi.dk/friedata/dokumentation/terms-of-use`): CC BY 4.0
  (credit, link to the licence, indicate changes); no registration;
  "applications for mobile units" must avoid continuous updating and
  must not update via DMI's web services when not active; DMI may set
  fair-use limits per IP.

Notes from the documentation, before the live check:


All DMI hosts were blocked in the cloud environment on 2026-10-26
(proxy `403`); the notes below come from DMI's documentation as quoted
by web search and from a third-party client, and the live check above
confirmed them.

- API: `https://opendataapi.dmi.dk/v1/radardata/collections/{composite,pseudoCappi,volume}/items`,
  STAC GeoJSON; each feature's `asset` (singular) links an `.h5` file
  under `/v1/radardata/download/`. Query by `datetime`, `bbox`,
  `scanType`, `limit`; only `sortorder=datetime,DESC` is
  accepted.[^dmi-radar-api][^dmi-nowcast] 180 days of
  archive.[^dmi-radar-api]
- No API key since 2025-12-02 on `opendataapi.dmi.dk`; the old host
  `dmigw.govcloud.dk` still needs one. Rate limit 500 requests per 5 s
  (`429` above), fair use applies.[^dmi-auth]
- Composite: all Danish radars, maximum where they overlap, **every
  5 min**, 500 m pixels; minutes 0, 10, … from full-range scans
  (240 km), minutes 5, 15, … from Doppler scans (120 km, smaller
  area). Example file `dk.com.<YYYYMMDDHHMM>.500_max.h5`, bounding box
  about 4.38–20.74 °E, 52.29–59.83 °N. Pseudo-CAPPI per radar every
  10 min.[^dmi-radar-data]
- Format: HDF5 after OPERA ODIM, version 2.0 for composites, but with
  the scaling (`gain`, `offset`, `nodata`, `undetect`) and `product=DBZH`
  in the root `/what` group.[^dmi-radar-data][^dmi-nowcast] The values
  are **reflectivity in dBZ (column maximum)**, not precipitation, so a
  Z–R relation is needed for mm/h.[^dmi-nowcast]
- Projection: `+proj=stere +lat_0=56 +lon_0=10.5666 +lat_ts=56` on
  WGS84, an **oblique** stereographic projection (DWD's RV uses the
  polar one, `lat_0=90`).[^dmi-nowcast]
- No radar nowcast or forecast product was found in DMI's open data;
  the third-party dmi-nowcast project computes its own by optical flow
  and STEPS.[^dmi-nowcast] DMI's open forecast data are NWP fields
  (HARMONIE DINI, 2 km, every 3 h).
- Licence: CC BY 4.0; credit, link to the licence, and indicate
  changes.[^dmi-terms]

# 9. Nominatim (place names and search, M3)

`https://nominatim.openstreetmap.org/`, the OSMF's public Nominatim
instance on OpenStreetMap data. Used for the default names of places
(`/reverse`) and the place search (`/search`), see
[places](places.md).

## Answers *(live, 2026-10-26)*

Recorded in phosh-toolkit's `tests/lib/data/nominatim/` (moved there with
the geocoder, issue #139) with `format=jsonv2`,
`addressdetails=1`, `accept-language=en`:

- `/reverse?lat=…&lon=…&zoom=14` returns one object; `address` holds the
  administrative names, e.g. Berlin Mitte: `suburb` "Mitte", `city`
  "Berlin"; Munich old town: `quarter`, `suburb` "Old Town", `city`
  "Munich"; a farm near St. Peter (Black Forest): `isolated_dwelling`,
  `hamlet`, `village` "St. Peter", `municipality`, `county`. The North
  Sea (55° N, 5° E) answers `{"error":"Unable to geocode"}` with HTTP
  200.
- Zoom 14 (suburb level) still lists `city`/`town`/`village`, so Cirro
  takes the first of city → town → village → suburb → municipality →
  county, then the object's `name`.
- `/search?q=Freiburg&limit=10` returns a list, best match first, each
  with `name`, `display_name`, `lat`/`lon` as strings and `address`; an
  unknown query returns `[]`.
- Every answer carries `"licence": "Data © OpenStreetMap contributors,
  ODbL 1.0. http://osm.org/copyright"`.
- No `Cache-Control` for clients; the CDN reported `x-cache: MISS`.

## Usage policy *(live, 2026-12-01)*

The policy page asks for:[^nominatim-policy] an absolute
maximum of 1 request per second per application, a `User-Agent` or
`Referer` that identifies the application, caching of results, no
autocomplete (search as you type), no bulk or systematic queries, and
the ODbL attribution. Cirro follows all of these: one request per
second across all threads (`phosh_toolkit.geocode.MIN_INTERVAL` with a lock),
`Cirro/<version> (+repo URL)` (`USER_AGENT`), names cached in the place
store and search results per session (`Geocoder`), search only on
Enter, `geocode.ATTRIBUTION` in the search dialog and the ODbL credit
with the copyright link in the About dialog.

The page was blocked from the cloud environment on 2026-10-26 and
2026-11-22 (no connection through the proxy, DNS error from a web
fetch), so the list above was first written from the published policy.

Read live from the phone on 2026-12-01: the page lists the same rules
as above (absolute maximum of 1 request/s per application, an
identifying `User-Agent` or `Referer`, attribution, ODbL share-alike,
caching, no auto-complete, no systematic or grid queries; periodic
requests from apps count as bulk geocoding). Cirro looks names up only
when a place is created or moved (the own location only after it moved
more than `places.RENAME_AFTER_M`) and searches only on Enter, so it
makes no periodic requests.
"Apps must make sure that they can switch the service at our request
at any time (in particular, switching should be possible without
requiring a software update)": since issue #115 the instance comes from
`data/services.json` on `main`, which Cirro reads at most once a day
before a Nominatim request; it can also pause Nominatim (`off`)
([service switch](decisions/service-switch.md)). The page also asks code generated by LLMs to
follow the policy, which the points above cover, and allows the public
API only where the application developer decided deliberately to use it
and is responsible for following the policy; Cirro uses it as planned
for M3 ([places](places.md)), not as a generic geocoding service.
Re-read from the cloud container on 2026-12-01 during the review of
PR #116: same text.

Attribution, checked against the OSMF Attribution Guideline (adopted
2021-06-25) on the same day: geocoders and applications that include
one must credit OpenStreetMap; "© OpenStreetMap contributors" is an
accepted form, and the licence must be reachable, e.g. from the About
dialog. The search dialog's note "Place names © OpenStreetMap
contributors (ODbL)" and the About dialog's "Map Data" section with the
link to openstreetmap.org/copyright meet that.[^osm-attribution]


# 10. Wind *(live, 2026-11-07 11:20 UTC)*

For the wind map and the wind at the selected place
([radar focus](decisions/scope-radar-focus.md)). Same GeoServer as
section 2, `https://maps.dwd.de/geoserver/dwd/`, same DWD terms
(section 7).

## Station measurements (WFS `dwd:RBSN_FF`)

- `ows?service=WFS&version=2.0.0&request=GetFeature&typeNames=dwd:RBSN_FF&outputFormat=application/json`
  returns GeoJSON points (EPSG:4326) with `ID`, `NAME`, `SPEED` (m/s,
  one decimal), `DIRECTION` (degrees, the direction the wind comes
  from, steps of 10°) and `M_DATE` (hourly, UTC).
- **72 stations** in Germany (6.0–15.0° E, 47.4–55.0° N, about one
  per 70 km, including mountain tops such as Brocken), hourly, the
  last **72 hours** (5 183 features, 1.5 MB). The 11:00 UTC values
  were there at 11:18 UTC.
- `CQL_FILTER=M_DATE='2026-11-07T11:00:00Z'` limits it to one hour:
  21.5 KB. No `ETag` or `Last-Modified`, so poll at most once an
  hour, after about :20.
- No gusts in this layer.

## Pre-rendered layers (WMS)

- `RBSN_FF` with style `RBSN_FF_Pfeile` draws wind barbs at the same
  stations; the default style draws "5.3m/s 110°" labels. Barbs are
  meteorological notation, black on transparent, not theme aware.
- `Icon_reg025_fd_sl_UV10M` (style `icon_reg025_fd_sl_uv10m_wmc_windbarbs`):
  ICON global forecast, 0.25° (~28 km) grid, hourly steps, also as
  barbs. `Ewam_…_UV10M` is a wave-model wind over the sea, every 12 h.
- `EPSG:3857` works; 460×600 px over Germany is 23–25 KB, 0.7–1.2 s.

A wind *forecast* field at higher resolution (ICON-D2, 2.2 km) is on
`opendata.dwd.de/weather/nwp/icon-d2/` as GRIB2 only, which needs a
GRIB decoder (ecCodes) in the Flatpak; not checked further.

# 11. GeoServer layers for all map layers *(live, 2026-11-07 11:25 UTC)*

The plan built on these facts is [map layers](map-layers.md).

- `wms?service=WMS&version=1.3.0&request=GetCapabilities`: 975 KB,
  **189 leaf layers**. `AccessConstraints` points to
  `https://www.dwd.de/copyright` (section 7), `Fees` is `none`. Layer
  `Attribution` elements are empty; some abstracts name other holders
  (warning areas and `VG250_Gemeinden`: "Copyright GeoBasis-DE / BKG
  2019 (Daten modifiziert)"; `Einzugsgebiete_DE`: BfG).
- Layers advertise EPSG:4326 and others, but `GetMap` with
  `crs=EPSG:3857` works for every layer tried (24 layers, 230×300 px
  over Germany: 0.3–129 KB, satellite largest, 0.7–1.2 s).
- `TIME` must be one of the advertised values: `2026-11-07T12:00Z`
  and `2026-11-08T12:00Z` worked for `Icon_reg025_fd_sl_T2M`,
  `12:07Z` returned a `ServiceException`. Forecast layers also have a
  `REFERENCE_TIME` dimension (model run).
- No `ETag`, `Last-Modified`, `Cache-Control` or `Expires` on `GetMap`.
- `GetFeatureInfo` with `info_format=application/json` returns the
  raster value: ICON 2 m temperature at 51.5° N 12.5° E was
  `4.29` (°C) for `TIME` 11:00Z, `REFERENCE_TIME` 06:00Z.
- `GetLegendGraphic` returns PNG legends (88 px wide, black on white,
  German labels).
- WMTS (`gwc/service/wmts`): 39 cached layers in `EPSG:900913`, all
  without a time dimension (base maps, warning areas, storm cells of
  the current time). Not usable for animated weather layers.
- Per-layer capabilities, `<layer>/wms?request=GetCapabilities`, are
  11–15 KB (3 KB gzipped) instead of 975 KB. Forecast layers name their
  model runs in `REFERENCE_TIME` (default: the newest); `GetMap` takes
  `dim_reference_time`, an unknown run returns a `ServiceException`.
- Ensemble layers (`Icon-eps_…`) have an `ENSEMBLE_PRODUCT` dimension
  (percentiles, exceedance probabilities such as `Probabilities:>18m/s`
  or `>10mm`, member mean/min/max/spread), set with
  `dim_ensemble_product`. Their default is `Percentiles:10%` while the
  default style colours probabilities in %, so Cirro always names the
  product. Their default `REFERENCE_TIME` was the *oldest* of four runs
  (2026-11-05 12 UTC on 2026-11-07); Cirro uses the newest listed run.
- The advertised time axis promises more than the server has:
  Blitzdichte advertises 2025-07 onwards but rejects a time two weeks
  back; forecast sums exist only from their period after the model run
  and sometimes only every 3 or 6 h (ICON-EU 12 h sum: +12, +18, +24 h;
  ICON global 6 h sum: +6, +12, +18 h; AICON 6 h sum from +9 h). Other
  times return "No data available". The flash layers
  (`Accumulated_Flash_Area`, `…_Geometry`) list single instants with
  gaps; a time between them returns `InvalidDimensionValue` "Could not
  find a match for 'time' value" (*live*, 2026-12-17).
- The icing layers `icon-d2-eps_ecwarn_reg002_fd_sl_FPW` and
  `icon-eu-eps_ecwarn_reg0125_fd_sl_FPW` ("windy") are no longer in
  GetCapabilities (*live*, 2026-12-17); Cirro dropped them. The server
  reset several connections in a row the same day (`Errno 104`); a
  second try a second later went through.
- `GetFeatureInfo` on vector layers sends every polygon along unless
  `propertyName` names the fields: 2.4 MB (pollen) and 3.9 MB (health
  weather) without, 1.4 KB with. Pollen: `EC_II` 1–8 is hazel, alder,
  birch, grasses, rye, mugwort, ragweed, ash; `POLLENINT` 0–6 matches
  the seven legend classes (assumed from the order; only 0 was seen in
  November). Health weather: `EC_II` 1–6 as in its abstract.
- `GetLegendGraphic&format=application/json` returns colour maps
  (raster: `intervals` with upper bounds as `quantity`, the class range
  in `label`, a transparent or text-only first entry naming the unit;
  vector: one rule per class with a German title). Some units come as
  "?C" for "°C".
- On a calm November day the thunderstorm, lightning and warning
  layers returned empty images, pollen and UV were uniformly green;
  test those with recorded data.

[^dwd-radar-products]: DWD, Radar products
[^sdwf-40]: simple_dwd_weatherforecast #40
[^rain-warner-9]: ha-rain-warner #9
[^wetterdienst-3285]: wetterdienst #3285
[^ha-dwd-precip]: ha-dwd-precipitation README
[^breezy-3010]: breezy-weather #3010
[^radar-card]: weather-radar-card v3.4.0 release notes
[^osm-tile-policy]: OSMF tile usage policy
[^dwd-legal]: DWD legal notice (Rechtliche Hinweise)
[^dwd-source]: DWD rules for acknowledging the DWD as source
[^dwd-warn-overview]: DWD, Product overview DWD Alerts
[^dwd-cap-profile]: DWD, CAP DWD profile v2.1.14
[^dwd-warn-codes]: DWD, warning event codes and levels
[^dwd-mosmix-catalog]: DWD, MOSMIX station catalogue
[^brightsky-home]: Bright Sky home page
[^dmi-radar-data]: DMI, Radar Data
[^dmi-radar-api]: DMI, Radar Data API
[^dmi-auth]: DMI, Authentication
[^dmi-terms]: DMI, Terms of Use
[^dmi-nowcast]: dmi-nowcast (fink42)
[^nominatim-policy]: OSMF, Nominatim Usage Policy
[^osm-legal-faq]: OSMF, Licence and Legal FAQ
[^osm-attribution]: OSMF, OpenStreetMap Attribution Guideline
