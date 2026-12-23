# Decision records

* [App name Cirro](app-name.md) - Renamed from Wetterblick; new app id and repository suitably/cirro.
* [Python and PyGObject](python-pygobject.md) - The app is written in Python with PyGObject, numpy for raster work.
* [libshumate as map widget](map-libshumate.md) - The map is a libshumate view with OSM raster tiles and an own radar layer.
* [RV nowcast composite as radar source](radar-source.md) - Radar frames come from DWD's RV open-data composite, WMS is the fallback.
* [No own backend](no-backend.md) - The app calls public services directly.
* [Radar colour scale](colour-scale.md) - Eight mm/h classes from 0.1 to 50, blue to magenta, semi-transparent.
* [AGPL-3.0 license](license.md) - Strong copyleft keeps every copy open; contributor terms keep the author's rights.
* [Smooth radar playback](smooth-playback.md) - Crossfade between frames at up to 30 updates per second on the frame clock; Slow/Normal/Fast in the menu.
* [Movable own-location pin](own-location-pin.md) - Superseded: pins can't be moved any more; it allowed moving the own-location pin by hand.
* [Locate and Search on the map, Add Place in a bottom bar](thumb-reach.md) - Thumb reach on the phone: both buttons at the lower end of the map, the header keeps back, title and menu; bar buttons at least 44 px.
* [Notifications](notifications.md) - Opt-in, default place, background portal; rain from a WMS point query, warnings from level 2.
* [Poll less often on metered connections](metered-polling.md) - Radar every 15 min and warnings every 30 min on metered connections; "Save Mobile Data" switch, on by default.
* [CAP open data as warning source](warning-product.md) - Warnings per place from DWD's CAP status files; WMS layer only for the optional overlay.
* [MOSMIX directly as forecast source](forecast-source.md) - Rejected: the forecast view is dropped; it proposed MOSMIX_L single-station KMZ files.
* [DMI as second radar source for Denmark](dmi-radar.md) - DMI composite behind a radar provider interface after M3, past frames only; not verified live.
* [Layer picker rows name the variant in the subtitle and show the layer when tapped](layer-picker-rows.md) - A tap shows the layer, a button at the end chooses the variant; variant and plain-word note in a wrapping subtitle, model names next to the legend, the legend names the layer shown.
* [A new start shows the rain radar, with the remembered overlays](start-with-the-radar.md) - The base layer is not restored at start; one tap next to the legend leads back to the radar, a × removes an overlay.
* [Switch the Nominatim endpoint from a file in the repository](service-switch.md) - `data/services.json` on main, fetched at most once a day before a Nominatim request, moves or pauses the geocoder without a release.
* [Radar focus, no forecast view](scope-radar-focus.md) - Cirro covers radar, nowcast, warnings and what GNOME Weather lacks; no current conditions, hourly or 10-day forecast.
