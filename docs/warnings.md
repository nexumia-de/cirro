---
type: Concept
title: Warnings per place
description: Official DWD warnings for the selected place and every saved place, from the CAP status zip on open data; a line under the nowcast, the places list and a dialog with list and detail page.
tags: [warnings, cap, places, dwd]
generated: { by: claude-code/2.1.358, at: 2027-01-01T10:00:00Z }
sources:
  - "[^decision]: decisions/warning-product.md"
  - "[^data]: data-sources.md, section 4"
---

# What the user sees

- Below the nowcast and the sun/wind line, a full-width button for the
  selected place: "⚠ Frost warning" or "2 warnings: Frost, fog". It is
  hidden while the place has no warning. It is 44 px high, a touch
  target of its own right above the time bar.
- In the places list, each row's subtitle starts with the same line.
- The button opens a dialog (a bottom sheet on the phone) with the
  warnings, most severe first: DWD's colour as a chip, the event
  ("Frost", not the headline "Official WARNING of FROST", issue #151),
  "Level 1 of 4 · Minor" in words (colour is never the only carrier)
  and the period ("Now until 08:00", "From Sun 22:00 until Mon 09:00",
  "Now, until further notice"). A row pushes the detail page inside the
  dialog (back button, swipe back): headline, level, period, height
  limit when the warning applies only above or below a height, the
  description, the instruction as body text under the heading "What to
  Do" (it is the most actionable text of the page, issue #93) and
  "Source: Deutscher Wetterdienst".
  With one warning the dialog opens on its detail page.
- While the warnings are outdated (issue #189) the line says their age:
  "Frost warning · as of 14:05", and the dialog's source note too. For a
  place without a warning a plain line takes its place, "No warnings as
  of 14:05" or, when there never was an answer, "Warnings not
  available": not knowing is not "no warnings". If the place had a
  warning at the last answer that has expired since, it says "Warnings
  not available since 14:05", as it may have been extended. Not for places in
  Denmark that DWD's radar does not cover; DWD does not warn there. A
  line and not a second `AdwBanner`: offline the radar's banner already
  takes two rows at 360 px. The rows of the places list do not repeat
  the age.
- Reload in the main menu (Ctrl+R) and the radar banner's Retry ask for
  the warnings too.
- Texts are DWD's English CAP texts, unchanged, so they carry the DWD
  source note.

# How it works

- `cirro/warnings/source.py`: `WarningSource` downloads
  `COMMUNEUNION_DWD_STAT/…_LATEST_…_EN.zip` with `If-None-Match` every
  10 min while the window is visible (2 min after a failed request),
  keeps the zip, its `ETag` and the time of the last answer (`200` or
  `304`) in `~/.cache/cirro/warnings/` and loads them with the first
  poll, so warnings show offline. Loading, parsing and saving run in the
  polling thread: parsing the recorded 394 kB took about 190 ms in the
  cloud container. A cache of version 0.9.1 or older has no
  `status-EN.checked`; the zip's modification time stands in. Demo mode
  (`CIRRO_DEMO_DATA`) never polls.
- `outdated` turns true when a poll fails and the last answer is more
  than an hour old (`OUTDATED_AFTER`, two polls when saving mobile data)
  or there was none, and false with the next answer. Every further failed
  poll notifies it again, so the window renews the age and drops expired
  warnings. A returning window asks at once when the last answer is that
  old, also with notifications on, whose timer stands still while the
  phone sleeps. It is only decided
  after a poll, so nothing flashes up when the window comes back after
  hours; until that poll ends (at most the 30 s timeout without an
  answer, 5 min for one that trickles in) the old list shows without
  its age.
- A download that cannot be read counts as a failed poll, keeps the old
  list and is asked for again after the normal 10 min, because it is
  transferred in full each time.
- `cirro/warnings/cap.py` (no GTK): parses every CAP XML of the zip
  (skips other statuses than `Actual` and cancellations; an alert that
  cannot be read is logged and left out alone, a zip in which most
  cannot be read is an error, e.g. after a change of the format; so is a
  status that unpacks to more than 256 MiB, and an alert of more than
  16 MiB is left out: far above the recorded 4 MB and 80 KB, as a limit
  a storm reaches would hide its warnings), keeps the
  polygons of the "polygonal event area" areas with their
  `EXCLUDE_POLYGON` holes and the warn cell names, and finds the
  active warnings at a point by even–odd ray casting, most severe
  first, then by onset. Warnings without polygons (sea areas) never
  match a place.[^data]
- `cirro/warnings/text.py`: period, level, height and age texts.
- `cirro/warnings/view.py`: the button and the dialog.
- The window recomputes the warnings when the selection, the places or
  the status change.

Why CAP and not the WMS or WFS: [decision](decisions/warning-product.md).[^decision]
The map overlay stays the WMS layer of the [map layers](map-layers.md).

# Tests

`tests/test_warnings.py` uses DWD's recorded English status of
2026-11-22 04:38 UTC (`tests/data/cap/`, 50 warnings: frost, fog, icy
surfaces, two sea warnings without polygon): parsing, times with
offsets, holes, places with and without warnings, expiry, sorting,
texts and the disk cache, and single alerts of it made malformed.
`tests/test_warning_source.py` runs `WarningSource` with a fake server:
threads, saved warnings, offline, unchanged and unreadable answers.
`tests/test_window_states.py` checks the age in the real window.

On the phone (2026-12-01, release 0.8.0 in a hidden headless cage at
360×720, empty data directories, a recorded place in Auerbach/Vogtl.):
with DWD's live frost and icy-surface warnings the line under the
nowcast read "2 warnings: Frost, icy surfaces"; a tap opened the sheet
with both, a tap on one its detail page, and the header's back button
returned to the list. The status zip was 442 kB.

# Limits

- Notifications for new warnings use the same source
  ([notifications](notifications.md)).
- Bandwidth: 0.2–0.8 MB per change of the status; not yet measured on
  the phone ([owner checks](owner-checks.md)).
