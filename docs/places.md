---
type: Concept
title: Places
description: Saved places and the own location as pins on the map and in a sidebar; the selected place drives the nowcast; names from Nominatim, search, adding (search, current location, on the map), renaming, deleting and the default place.
tags: [places, map, pins, location, search, geocoding, preferences]
generated: { by: claude-code/2.1.310, at: 2026-10-26T20:00:00Z }
---

# What the user sees

Each saved place is a pin on the map, and the own location has its
own pin with a different icon. Tapping a pin selects it. The selected
pin turns teal (the [accent](design.md)) and its name becomes the header title. The
[point nowcast](nowcast.md) below the map (sentence and chart) is for
that place. The search (magnifier at the lower end of the map, Ctrl+F) shows a found
city or town without saving it: it gets a teal pin, its name becomes
the title, and the nowcast row says "Not saved" and has an "Add"
button that saves it (in place of the actions menu, issue #93).
A tap on the map does nothing; it only pans (the owner's call on
2026-10-27: a pin dropped by every tap got in the way).

New places come from "Add Place", the button at the bottom of the
places list; its menu opens upwards:

- **Search…**: the search dialog; the result is saved at once.
- **Current Location**: a saved place at the own location's current
  fix. Without a fix from this session it starts the location portal
  and saves on the first fix; how waiting and failure show is under
  [own location](#own-location-issue-41).
- **Choose on Map**: a pick mode. A fixed teal pin sits in the middle
  of the map, the header shows "Cancel" and "Save", and the user pans
  the map under the pin; "Save" adds a place at the map centre and
  selects it. Pins and rows don't change the selection meanwhile.
  "Cancel" is the only way out: the header has no back arrow to the
  list on the phone. The nowcast row reads "Pan the map to the new
  place" instead of the nowcast, details and warnings of the place
  selected before, which come back when the mode ends (issue #93).

A **long press** (touch) or a **right click** (mouse) on the map opens
a small menu at that spot (issue #51, `cirro/map_press.py`): "Add
Place Here" saves a place there, names it from Nominatim and selects
it; "Show Rain Here" shows the nowcast there as an unsaved point ("Not
saved", with the "Add" button), like a search result. A plain
tap still only pans. Not offered while choosing a place on the map.

Places can't be moved. To change a spot, add a new place and delete
the old one.

With no place at all, the nowcast row reads "Add a place to see its
rain", without buttons of its own: the map already has Search Places
and Show My Location (issue #119; issue #93 had added the same two
buttons to the row). The old fallback to the map centre is
gone (issue #38). While only the own location is in the places list,
a line below it says "No saved places yet. Add one to see its rain
here."
The "Add" button of an unsaved point is at least 44 px high
(`TOUCH_HEIGHT` in `cirro/nowcast_view.py`); a stock text button is
34 px.

On the desktop the places are also listed in a sidebar. On the phone
(below 600 sp wide or 400 sp high, i.e. also in landscape) the sidebar is its own page *below* the map: the map's
back button or a left-to-right swipe opens the list, and a
right-to-left swipe, the "Back to Map" button (›) in the list's header
or Alt+→ go back to the map without changing anything (issue #50).
`AdwNavigationSplitView` has no forward swipe of its own;
`cirro/forward_swipe.py` connects `get-next-page` of the navigation
view the collapsed split view puts inside itself, and connects again
whenever the split view collapses, because libadwaita makes a new one
each time. Alt+← / Alt+→ were checked under Xvfb (2026-11-07); the
touch swipe still has to be checked on the phone. Each row starts with the place's rain status (issue #56): "Rain in
35 min", "Raining, stops in 25 min", "Raining", "Dry for 2 h" or "No
radar data here", from the same radar frames as the nowcast
(`nowcast.short()`). `cirro/places_rain.py` samples all places in one
pass over the frames in a worker thread (`radar.sample_points()` opens
each member once for all places), when the timeline changes and when
the places change. It keeps the rates per member and point for what the
list shows now: `RadarSource` signals a change after each of up to 12
past frames, and each pass used to read all files again (issue #191).
The status only changes the rows' subtitles: a first
version rebuilt all rows and crashed `gtk4-broadwayd` in CI's desktop
store screenshot (the sidebar is shown there; the phone shots passed),
like the toolkit's [shared render nodes](../../phosh-toolkit/docs/screenshot-testing.md)
limit. That list is the keyboard and screen reader route to the places
(issue #18): selecting a row selects the same place as its pin and
centres the map on it.

# Data model (`cirro/places.py`)

There is no GTK in the model, so it is tested without a display
(`tests/test_places.py`).

- `Place` (GObject): `id`, `own`, `has_position`, `latitude`,
  `longitude`, `custom_name`, `default_name`, and the derived `title`: the custom name, else the
  default name, else the coordinates ("52.52° N, 13.40° E").
- `PlaceStore.model` is a `Gio.ListStore`. The own location is always
  item 0 and can't be deleted. The saved places follow in the user's
  order. The pins (`cirro/pins.py`) and the sidebar
  (`cirro/places_view.py`) both read from it.
- Every change is saved at once to `$XDG_DATA_HOME/cirro/places.json`
  (in the Flatpak: `~/.var/app/<app id>/data/cirro/places.json`). The
  file is first written to a `.tmp` file and then renamed
  (`os.replace`), so a crash never leaves half a file. It has a
  `version` field (1). A missing file means no places yet. A
  file that is no JSON object or has an unknown version is renamed to
  `places.json.bad` and the app starts empty. In one that is only
  partly wrong (issue #188) every good place is kept, a broken entry
  (no id, coordinates that are no numbers or not on the globe) is
  skipped, and the file is first copied to `places.json.bad`
  (`cirro/set_aside.py`), because the next save writes only what could
  be read. A newer `.bad` replaces an older one. While the file cannot
  be kept as `.bad` (a full disk), nothing is saved over it; every save
  tries again.
- The file also holds the default place (`default`, an id) and
  `location_enabled`.

# Own location (issue #41)

- The last fix is stored. At startup the pin is shown at the stored
  position and labelled "My location, last known" until a new fix
  arrives. If the portal fails, the old position stays and the pin is
  not hidden.
- After the first fix, `location_enabled` is set and the portal is
  started at every launch, so the pin follows the user without a tap.
  Before that, the portal starts only on "Show My Location", as in M2.
- **Waiting** (issue #147, texts in `cirro/locating.py`): a first fix can
  take minutes, because the app asks for an exact position. From a tap on
  "Show My Location", on the My Location row or on "Current Location"
  until the first fix or a failure, the map's button shows a spinner
  (`MapButtons.set_searching()`) and the row in the places list reads
  "Finding your location…" (on the phone the list covers the button).
  The nowcast row reads the same while My Location is selected without a
  position. Following the location from launch on shows nothing.
- "Show My Location" selects the own location at once if it has a last
  known position or if nothing is selected; otherwise the place selected
  before stays until the fix.
- **Failure** of a search the user asked for: a toast "Location
  unavailable" with the button "Search", which opens Search Places. When
  the portal refused, its second line is "Turn on location in the system
  settings". A refusal is told from a missing portal by libportal's
  message, "StartLocation canceled" (access denied) or "StartLocation
  failed" (GeoClue did not start, e.g. location is off), read in
  libportal 0.7.1 and xdg-desktop-portal 1.18.4; an unknown message only
  loses the advice. The text next to a toast's button gets fewer
  characters per line with larger text (`cirro/toasts.py`, issue #220):
  libadwaita 1.10 otherwise cuts off the button's label. The text always
  wraps, without the advice too: as the toast's own title, always one
  line, it just fits at the normal text size and loses its end from 1.1
  on (issue #235).
- **No position**: the nowcast row reads "Your location is not known
  yet", without a status next to it. The row in the places list says what
  a tap does, "Tap to find your location", and names the default place
  only when there are saved places to choose from (issue #151).
- The own location comes only from the portal; it can't be moved by
  hand (the [decision](decisions/own-location-pin.md) that allowed it
  is superseded). A `manual` flag in files from before is ignored.
- A fix renames the own location only if it moved more than 1 km. The
  portal reports moves of 200 m or
  more, so this keeps Nominatim requests rare.

# Names (issue #37, `cirro/nominatim.py`, `cirro/namer.py`)

The geocoder, the switch and the search dialog are shared modules of
phosh-toolkit ([place search](../../phosh-toolkit/docs/place-search.md),
issue #139); `cirro/nominatim.py` holds Cirro's settings for them.

- A new place without a name gets one from Nominatim `/reverse` at
  zoom 14: the first of city → town → village → suburb → municipality →
  county, then the object's own name. This is tested on recorded
  answers in phosh-toolkit ([data sources](data-sources.md), section 9).
- Lookups happen only when a place is created, or when the
  own location moved more than 1 km. They never happen per frame or per
  pan. The result is stored as `default_name`, so the name survives
  restarts.
- One worker thread runs all lookups, and the shared `Geocoder` allows
  at most one request per second across all threads, as the usage policy
  asks.
- When offline or on an error, also an answer of an unexpected shape,
  the title shows the coordinates, the worker goes on with the next
  place, and the lookup is retried after 5 minutes and at the next start. Where
  Nominatim knows no name (at sea), the coordinates become the default
  name, so they are not looked up again.
- A place added from a search result takes the result's name as its
  default name, so no lookup is needed; "Current Location" takes the
  own location's name.
- The ODbL attribution "Place names © OpenStreetMap contributors
  (ODbL)" is shown below the search results, with a link to
  OpenStreetMap's copyright page. The About dialog's "Map
  Data" section names Nominatim.

# Search (issue #13, `phosh_toolkit.place_search`)

The toolkit's `SearchDialog` with Cirro's texts ("City or town"): a bottom sheet on the phone and a floating dialog on the
desktop. It searches only when the user presses Enter, because the
Nominatim policy forbids search as you type. It shows up to 10 results
(name and region; a house is named by its street and number). Results are cached for the session. While searching
the toolkit's spinner is shown (`phosh_toolkit.widgets.spinner()`,
`AdwSpinner` on libadwaita 1.6+); with no results, or offline, an `AdwStatusPage`
says so. When the project pauses Nominatim through the
[service switch](decisions/service-switch.md), it says "Place search is
paused for now, try again later" instead of pointing at the connection;
when the server refuses or its answer is unusable, "The search service
has a problem, try again later". The app's log names the cause of every
failed search as a warning, without the query
(`cirro: phosh_toolkit.place_search: search failed: HTTPError 503`,
issue #159). The same dialog is used two ways:

- from the map's search button: show the result as a point (not saved);
- from the list's "Add Place" menu ("Search…"): add the result as a place.

# Actions on a place (issue #39)

The selected place's actions are in a menu button next to the nowcast
sentence ("Place Actions"). Each sidebar row has the same menu, plus
"Move Up"/"Move Down"; both buttons are 44 px, so that a near miss in the
list does not open the place.

| Action | Effect |
|---|---|
| Add Place | Only for an unsaved point (search result, "Show Rain Here"): the "Add" button next to "Not saved" saves it and selects it. |
| Rename… | `AdwAlertDialog` with an `AdwEntryRow` (Enter confirms). "Use Default Name" drops the custom name. |
| Set as Default | The place selected at startup. Not offered for the place that already is the default one, in both menus. |
| Delete | Removes the place. The toast offers "Undo", with no confirmation dialog. It shows on the page in front: on the list while the list covers the map (phone), on the map otherwise (`cirro/toasts.py`, issue #86). The map layers' toasts stay on the map. A long name wraps (`toasts.set_text()`), a toast's own title would be cut off at 360 px. The own location can't be deleted. |
| Move Up / Move Down | Reorder in the sidebar (keyboard friendly; no drag and drop). |

The issue asked for a bottom sheet on the phone and a popover on the
desktop. A `GtkPopoverMenu` from a menu button is used everywhere
instead: it holds a few short items, is the stock pattern, and needs no
`AdwBottomSheet` (libadwaita 1.6; the Ubuntu 24.04 dev host has 1.5).

## Why "Choose on Map" pans the map

libshumate 1.x markers can't be dragged: `ShumateMarker` has no
`draggable` property (checked by introspection of libshumate on the
dev host, 2026-10-26), and dragging a child would fight the map's own
pan gesture. Panning the map under a fixed pin works the same with
touch, mouse and keyboard.

# Default place (issue #40, `cirro/preferences.py`)

Preferences (main menu, Ctrl+,) is an `AdwPreferencesDialog` with:

- "Default Place": the own location or one saved place. At startup this
  place is selected and the map centres on it at zoom 7.5
  ([zoom](#zoom-issue-153-cirroplace_zoompy)). If it was
  deleted, or has no position, the own location is used; with no own
  position either, nothing is selected. The selected place is the
  row's subtitle (`use_subtitle`), so a long name such as
  "Garmisch-Partenkirchen" has the full row width at 360 px instead of
  being cut to "…"; the hint "Weather Radar starts at the default
  place" is the group's description (issue #130).
- "Playback Speed": moved here from the main menu. The setting stays in
  `settings.ini` (`cirro/settings_file.py`) through the action
  `app.playback-speed`.
- "Style" in the group Appearance: Follow System, Light or Dark
  ([visual design](design.md)).

"Reload" (radar and warnings) is in the main menu (Ctrl+R, F5), not in the header.

# Thumb reach (issue #89)

On the phone the controls used most are in the lower part of the
screen ([decision](decisions/thumb-reach.md), the toolkit's
[adaptive rules](../../phosh-toolkit/docs/adaptive-libadwaita.md) 10
and 11):

- The main header has only the back button to the list (phone), the
  title and the main menu, so the selected place's name fits at 360 px.
- "Search Places" and "Show My Location" are two `osd` buttons at the
  lower end of the map, above the attribution (`cirro/map_buttons.py`):
  rounded squares like the zoom buttons, so they don't look like pins.
  Each has a tooltip and an accessible label. They are hidden while a
  new place is chosen on the map.
- "Add Place" is a bottom bar of the places list
  (`cirro/add_place_bar.py`), also on the desktop.
- `.cirro-touch` in `style.css` makes these buttons, Play/Pause, Map
  Layers and the place's menu button (⋮) at least 44×44 px. The time
  bar's **Now** button has its own class
  ([Back to "Now"](radar-architecture.md#back-to-now)).

# Zoom (issue #153, `cirro/place_zoom.py`)

The start with a default place, a place chosen in the list, a search
result and Show My Location centre the map. A tap on a pin does not
move it.

- The first time the zoom is 7.5: about 200 × 170 km at 360×720 in the
  middle of Germany, roughly the distance rain covers within the 2-hour
  forecast. At 8.5, used before, it was half of that each way, and rain
  announced for the second hour was off the map.
- Once the user has zoomed, their zoom is kept for the next places,
  between the view of Germany (5.8) and the map's maximum (12). It is
  not stored: the next start uses 7.5 again. A zoom that was reached
  only because a move was interrupted is not the user's.
- Trade-off, seen with OSM's tiles at 7.5: they are the ones of zoom 7,
  enlarged, whose labels are sometimes above the town, where the pin
  covers part of them (Leipzig, Stuttgart). The header names the place.
  At 8.0 the names were free, but only about 140 × 120 km fit.
- Pins of places less than about 25 km apart overlap; the selected one
  is on top.

libshumate 1.2 (checked 2026-12-23): `animation-completed` is emitted at
the end of a move, when a move is stopped, and for the zoom buttons, but
not when animations are off, where `go_to_full()` jumps at once. The
bundled 1.7.1 does the same by its source (`shumate/shumate-map.c`, read
2026-12-23); it was not run.

# Pins (issue #38, `cirro/pins.py`)

- The pins are `GtkButton`s in a `ShumateMarkerLayer`, styled `osd` and
  `circular`. `style.css` (`.cirro-pin`) makes them at least 44×44 px.
- A pin sits above its point, its lower edge on it, so it does not
  hide the map's label of the town it marks (issue #93); a label the
  map draws above the town's dot can still be covered. The marker layer
  centres a marker on its point (libshumate 1.2 on the dev host ignores
  a marker's `valign`), so `pins.raise_pin()` gives the button an empty
  bottom margin as high as the pin (`PIN_SIZE`). The unsaved point and
  the fixed pin of "Choose on Map" sit the same way; only the pin
  itself takes taps, the empty half below does not (`PinMarker`):
  otherwise the selected pin, which is on top, would take the taps on a
  neighbour just south of it.
  The own location uses `find-location-symbolic` and saved places
  `mark-location-symbolic`, so the icon tells them apart, not colour.
  The selected pin adds `suggested-action`, and the header title names
  it, so colour is not the only cue there either.
- Each button has the place's name as tooltip and accessible label. For
  the own location the label also gives its state ("My location, last
  known"), and the selected pin's label ends in "selected". Pins can be reached with Tab. The sidebar is the list
  alternative.
- A pin outside the radar coverage reads "No radar data for this
  place", the same as any point there.
- The layer is rebuilt on every store change, which is cheap for a
  handful of places.

# Checked

Store screenshots: the "radar" and "forecast" shots show the recorded
places from `tests/data/places-demo.json`. There is no shot of the
sidebar yet: under Broadway with GTK 4.24, rows that use the same
symbolic icon lose their menu buttons in the picture (toolkit
[screenshot testing](../../phosh-toolkit/docs/screenshot-testing.md)).

At 360×720 and 1000×700 with recorded data (`CIRRO_DEMO_PLACES`):
pins, the selected pin, the sidebar, preferences, the search with
recorded results, rename, the delete toast, and the place menu; on
2026-10-27 also the "+" menu, "Choose on Map" (saved with a live
Nominatim name) and that a tap on the map adds no point. In Broadway, real clicks on the map, on a pin and on the menu
button worked (2026-10-26). On the phone the owner confirmed
(2026-10-27): with location off, the own pin shows the last position
marked as not current, and it updates once a fix arrives again. Not
checked yet: touch on the phone, the on-screen keyboard over the
rename and search dialogs, and "Current Location" in the "+" menu.

On the phone (2026-12-01, release 0.8.0 in a hidden headless cage at
360×720, tapped with a virtual pointer): the "Back to Map" button (›)
in the places list's header shows the map again (issue #50). The
right-to-left swipe and the long press on the map (issue #51) need
touch, which the cage cannot send; they stay [owner checks](owner-checks.md).

Search for the own location (issue #147, 2026-12-23): waiting, refused
and without a portal, from the map and from the list, at 360×720 (light
and dark) and 1000×700 with recorded data and a stand-in for the portal
(GTK 4.14, libadwaita 1.5). Not checked with a real portal or on the
phone ([owner checks](owner-checks.md)).

The refusal's toast in the GNOME 51 runtime (issue #220, 2027-01-01, GTK
4.24, libadwaita 1.10, Xvfb): "Search" is readable at 360 px with text
size 1 and 1.25 (light) and 1.5 (dark), and at 1000×700 with 1.25.
Without a portal (issue #235, 2027-01-01): text and "Search" are complete
at 360 px with text size 1, 1.1, 1.25 and 1.5, there and with libadwaita
1.5.

Delete toast (issue #86, 2026-11-30, driver script on recorded data):
at 360×720 with the list in front, "“Cabin” deleted" with Undo shows at
the bottom of the list and Undo brings the place back; at 360×720 on the
map page and at 1000×700 it shows on the map, above the bar below it.
