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
- The buttons sit in the corner of the map, 6 px from its edges. The
  source note ends left of them (`margin-end` of libshumate's licence
  widget: 56 px, none once the buttons are hidden) and wraps there,
  whatever its length. Until issue #215 they sat 52 px higher, the height
  of the shortest note, from the time when the note ran below them; on a
  low map they were side by side then, which left the note 50 px less.
  Without the offset the column fits down to a map of 106 px, so the row
  is gone, and the zoom buttons stay down to 195 px (before: 241 px).
  Between 96 and 105 px the map lost its buttons.
- On a wide map the note ends 166 px from the left edge (`SCALE_ROOM`):
  the map scale is up to 150 px wide (`SCALE_MAX_WIDTH`, libshumate's
  default, set explicitly) and has a margin, so the two do not meet. A
  narrower scale is no way out: libshumate's bar is a label and never
  shorter than its text, so with a maximum of 100 px it was longer than
  the distance it stated.

# How to reverse

Pack the two buttons into the header again in `cirro/window/widgets.py` and
drop `MapButtons` from the overlay; move the menu button of
`add_place_bar()` back into the list's header.
