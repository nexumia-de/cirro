---
type: Decision Record
title: Switch the Nominatim endpoint from a file in the repository
description: Accepted - Cirro reads data/services.json from GitHub at most once a day, right before a Nominatim request, so the project can move or pause the geocoder without a release.
tags: [decision, nominatim, places, data, policy]
generated: { by: claude-code/2.1.332, at: 2026-12-22T12:30:00Z }
sources:
  - id: nominatim-policy
    resource: https://operations.osmfoundation.org/policies/nominatim/
    title: OSMF, Nominatim Usage Policy (read live from the phone on 2026-12-01)
  - id: issue-115
    resource: https://github.com/nexumia-de/cirro/issues/115
    title: "cirro #115: Nominatim endpoint cannot be switched without a software update"
---

# Status

Accepted (2026-12-22), issue #115.[^issue-115] The issue proposed three
options and recommended (a); the owner did not answer, so (a) was taken
on the standing instruction to follow the recommendation.

# Context

The Nominatim usage policy says: "Apps must make sure that they can
switch the service at our request at any time (in particular, switching
should be possible without requiring a software update)."[^nominatim-policy]
`geocode.BASE_URL` was hard-coded, so a switch needed a release through
phosh-apps and an update on every phone.

Options: (a) a remote switch file the project controls, (b) a hidden
setting or environment variable only, which OSMF cannot use for every
installed copy, (c) no change, against the policy text.

# Decision

- `data/services.json` on `main` holds the Nominatim base URL and an
  `off` flag:
  `{"nominatim": {"url": "https://nominatim.openstreetmap.org/", "off": false}}`.
- `phosh_toolkit.services.Switch`, set up in `cirro/nominatim.py`
  (`cirro/services.py` until issue #139), fetches it from
  `https://raw.githubusercontent.com/nexumia-de/cirro/main/data/services.json`
  with Cirro's `User-Agent`, only right before a Nominatim request
  (place search or name lookup), at most once a day (by the age of the
  cached copy), after a failure at most once an hour. It keeps the last
  good copy in `$XDG_CACHE_HOME/cirro/services.json`.
- Offline, on a server error, or with a malformed file (not JSON, or an
  entry without an `https://` URL or with a non-boolean `off`), the last
  good copy is used, else the built-in URL, and Cirro tries again after
  an hour. A service missing from the file, or the file itself deleted
  (`404`), gets its built-in value back. `url` may be left out, so
  `{"nominatim": {"off": true}}` pauses the built-in instance.
- `off: true` stops every Nominatim request: the search says "Place
  search is paused for now, try again later"; name lookups wait and
  retry like offline.
- `CIRRO_NOMINATIM_URL` overrides the file for tests and own instances
  (`off` pauses, any other value is the base URL).
- A test keeps `data/services.json` equal to the built-in endpoint, so
  editing it is a deliberate switch.

# Consequences

- To switch: edit `data/services.json` on `main` (a pull request).
  Phones pick it up within a day of their next place search or new
  place; raw.githubusercontent.com caches files for about 5 minutes.
- One extra request a day at most, and only on days the user searches
  or adds a place; GitHub sees the IP and the `User-Agent`. No request
  at start-up or in the background.
- [No own backend](no-backend.md) still holds: a static file in the
  repository, no server.
- Easy to undo: delete the entry or the file and the built-in URL is
  used again.

[^nominatim-policy]: OSMF, Nominatim Usage Policy,
    <https://operations.osmfoundation.org/policies/nominatim/>
[^issue-115]: <https://github.com/nexumia-de/cirro/issues/115>
