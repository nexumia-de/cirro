---
type: Decision Record
title: Locate and Search on the map, Add Place in a bottom bar
description: Show My Location and Search Places are buttons at the lower end of the map instead of the header bar; Add Place is a bottom bar of the list of places; bar buttons are at least 44 px.
tags: [decision, design, places, phone]
generated: { by: claude-code/2.1.332, at: 2026-11-30T13:00:00Z }
---

# Status

Accepted on 2026-11-30 (issue #89), decided by best practice: the owner
delegated open design decisions to the agents on that day.

# Context

At 360 px the main header held back, Show My Location, Search Places,
the title and the main menu. The two actions a look at the radar starts
with were in the top-left corner, out of the thumb's reach, and they
squeezed the title, the only place that names the selected place, to
"Frankfurt am …". Add Place was in the top-left corner of the list of
places. Play/Pause, Map Layers and the place's menu button were about
34 px. The toolkit's
[adaptive rules](../../../phosh-toolkit/docs/adaptive-libadwaita.md)
10 and 11 ask for frequent actions at the bottom, a header with title,
back and menu, and targets of at least 44 px.

The issue named two spots for Locate and Search: the lower end of the
map, or the nowcast row.

# Decision

- **Show My Location** and **Search Places** are two buttons in the
  map's overlay, at its lower end above the attribution
  (`cirro/map_buttons.py`). That is where map apps put them (GNOME
  Maps' and libshumate's own controls sit on the map too), and they
  act on the map. The nowcast row is about one place, changes its
  content with the selection and has no room at 360 px next to the
  sentence and the place's menu; the bottom bar already has its four
  targets.
- The buttons are `osd` rounded squares like libshumate's zoom buttons,
  not `circular`: the pins are round `osd` buttons, and the own
  location's pin has the same icon as Show My Location, so a round
  button would look like a pin.
- They are hidden while a new place is chosen on the map, as they were
  with the header.
- **Add Place** is a bottom bar of the list of places
  (`cirro/add_place_bar.py`): a labelled menu button that opens
  upwards. The same bar stays on the desktop.
- `.cirro-touch` in `style.css` gives the buttons on the map and in
  the bottom bars at least 44×44 px.

# Consequences

- The main header has the back button (phone), the title and the main
  menu; "Frankfurt am Main" and "Freiburg im Breisgau" fit at 360 px.
- The two buttons cover 44×94 px of the map at its lower end. A toast
  on the map can overlap them for its few seconds; it is drawn above
  them and stays usable.
- The buttons sit 52 px above the map's lower edge, the height of the
  shortest attribution, three lines at 360 px (`ATTRIBUTION_HEIGHT`).
  Longer ones exist: with the credits of a map layer it was 64 px, with
  DMI's radar and two credits 77 px in five lines, and ran under the
  buttons. A larger offset would move the buttons up and with them the
  heights at which the zoom buttons and the column give way (issue
  #151). So the attribution ends left of the buttons instead
  (`margin-end` of libshumate's licence widget: 56 px beside the column,
  106 px beside the row, none once the buttons are hidden) and wraps
  there, whatever its length. On a wide window it ends 166 px from the
  left edge (`SCALE_ROOM`): the map scale is up to 150 px wide
  (`SCALE_MAX_WIDTH`, libshumate's default, set explicitly) and has a
  margin, so the two do not meet. A narrower scale is no way out:
  libshumate's bar is a label and never shorter than its text, so with
  a maximum of 100 px it was longer than the distance it stated. The price: a long note is one or
  two lines higher at 360 px, and on a map of 100 px it covers most of
  the map.

# How to reverse

Pack the two buttons into the header again in `cirro/window/widgets.py` and
drop `MapButtons` from the overlay; move the menu button of
`add_place_bar()` back into the list's header.
