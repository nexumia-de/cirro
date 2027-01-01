---
type: Playbook
title: Owner checks
description: Checks only the owner can do (on the phone, with an account, a secret, a blocked host or an upstream release), one short checklist per closed issue.
tags: [owner, device, checklist]
generated: { by: claude-code/2.1.310, at: 2026-11-22T12:00:00Z }
---

# How to use this file

Agents close an issue when everything that works without the phone, an
account, a secret or an upstream project is done, and put what is left
here. Notes marked "phone 2026-12-01" come from an agent run on the
phone (release 0.8.0 in a hidden headless cage, no touch input, no
owner session); everything else has not been run by an agent. Tick a
box when you have done it, note the result in the linked concept file,
and delete a section once all its boxes are ticked. If a check fails,
open an issue.

# #50 Places view: back to the map (on device)

Built in 47da5f1 ([places](places.md)); keyboard path checked under
Xvfb only.

- [ ] On the phone, open the places list and swipe right to left: the map shows again, nothing else changes. (phone 2026-12-01: not testable by an agent – the hidden cage has no touch input and a pointer drag does not start libadwaita's swipe)
- [x] Tap the "Back to Map" button (›) in the list's header: same result. (phone 2026-12-01: v0.8.0 Flatpak at 360×720, tap opens the map again, nothing else changed)

# #21 Warnings per place (on device)

Built and checked under Broadway with live warnings ([warnings](warnings.md)).

- [x] On the phone, select a place with a warning: the line under the nowcast shows it; tap it, open a warning. (phone 2026-12-01: v0.8.0 at 360×720, recorded place in Auerbach/Vogtl. with live DWD frost and icy-surface warnings: line "2 warnings: Frost, icy surfaces", sheet lists both, detail opens; back with the header button works)
- [ ] From the warning's detail page, swipe back: the list shows again. (phone 2026-12-01: not testable by an agent – needs touch)
- [ ] With `CIRRO_DEBUG=1` on a stormy day, note how much the warnings download per hour and record it in [warnings](warnings.md). (phone 2026-12-01: not a stormy day – only frost, fog and icy-surface warnings)

# #34 Poll less often on a metered connection (on device)

Built with tests on a fake network monitor ([decision](decisions/metered-polling.md)).

- [ ] On the phone on mobile data, run `CIRRO_DEBUG=1 flatpak run de.nexumia.Cirro` for 30 min: the log shows a radar download about every 15 min; note the MB/h in [radar architecture](radar-architecture.md). (phone 2026-12-01: not testable isolated – on a private session bus the network-monitor portal reports `metered=False`, so it needs the owner's session)

# #33 Main thread cost while playing (on device)

`CIRRO_FPS` lets the update rate change without a build
([radar architecture](radar-architecture.md), measurements). Not
measured by an agent: the dev container has no Vulkan renderer.

- [ ] On the phone, play at Normal for 60 s with `CIRRO_DEBUG=1 flatpak run --env=CIRRO_FPS=30 de.nexumia.Cirro` and again with `CIRRO_FPS=20`; note the main thread's CPU (per-thread `/proc/<pid>/task/*/stat`, as on 2026-10-26) and whether 20 looks as smooth. (phone 2026-12-01, headless cage, not Phosh: main thread 0.27/0.26 core at 30, 0.24/0.21 at 20, see [radar architecture](radar-architecture.md); smoothness needs the real screen)
- [ ] Record both in the "Phone" table of [radar architecture](radar-architecture.md); if 20 is as smooth and clearly cheaper, ask an agent to set `timebar.FPS = 20`.

# #25 Notifications (on device)

Built and checked in the dev container with a stubbed background
portal and notification call ([notifications](notifications.md)).

- [ ] On the phone, turn on Preferences → Notifications: the portal asks; allow it. Close the app: it keeps running (`flatpak ps`). (phone 2026-12-01: owner only – needs the owner's session portals and a log-out; the four checks of #25)
- [ ] Log out and in: `cirro --background` runs without a window.
- [ ] Wait for a level-2 warning or rain at the default place: a notification shows; tapping it opens the app.
- [ ] Battery: with notifications on and the app closed, compare the battery drain over a few hours with notifications off; record it in [notifications](notifications.md).

# #43 Required check "lint" (repository settings)

- [ ] Re-import `.github/rulesets/main.json` in the repository's rulesets, so the new `lint` job is a required check. (owner only: repository settings)

# #51 Long press on the map (on device)

Checked with the right click's code path under Broadway and a driver
script ([places](places.md)).

- [ ] On the phone, long-press an empty spot of the map: the menu opens there; "Add Place Here" adds a named place, "Show Rain Here" shows the nowcast for that spot. A short tap and panning still only move the map. (phone 2026-12-01: not testable by an agent – the long press is touch-only and the hidden cage has no touch input)

# #147 Show My Location: waiting and failure (on device)

Checked in the dev container with a stand-in for the portal
([places](places.md)).

- [ ] On the phone with location off in the system settings, tap Show My Location: a toast says "Location unavailable", "Turn on location in the system settings" and offers "Search".
- [ ] With location on, after a restart of the phone, tap it again: the button shows a spinner until the map moves to your position.

# #169 What's New after an update (on device)

Checked from the source tree with an older version in `whats-new.json`
([release channels](release-channels.md)).

- [ ] On the phone, after the next update with a new feature that follows the one adding What's New: the first start shows "Updated to …" once, its button opens the notes, and the start after that shows none.

# Required check "flatpak / Flatpak OK" (repository settings)

- [ ] Re-import `.github/rulesets/main.json` (Settings → Rules → Rulesets → Import a ruleset, then delete the older ruleset for `main`), so `flatpak / Flatpak OK` replaces the three Flatpak job checks. (owner only: repository settings)

# #187 Memory of the map layers (on device)

Bounded and measured in the dev container only
([map layer images](radar-architecture.md#map-layer-images-issue-187)).

- [ ] On the phone, show Temperature with Wind Barbs, drag the time bar from end to end, move the map four times; note `VmRSS` of the process (`/proc/<pid>/status`) for 0.9.1 and for the next release in [radar architecture](radar-architecture.md#map-layer-images-issue-187).
