---
type: Decision Record
title: A new start shows the rain radar, with the remembered overlays
description: The base layer is no longer restored at start; the stored setting is still written, the overlays come back, and the way back to the radar is one tap next to the legend.
tags: [decision, map, layers, radar]
generated: { by: claude-code, at: 2026-12-23T07:00:00Z }
---

# Status

Accepted on 2026-12-23 (issue #150), the firm's decision along the
issue's proposal.

# Context

The chosen layers were kept across starts (issue #60). After one look at
the pollen or at tomorrow's rain, the next start opened on that map; the
radar, the app's core feature
([scope](scope-radar-focus.md)), was three taps and a dialog away. An
overlay that was on had to be found among 36 rows to turn it off.

# Decision

- A new start shows the rain radar and the stored overlays: overlays are
  an addition to the radar, another base layer replaces it.
- `settings.ini` still gets the base layer and its variant, in the same
  format; only `LayerManager` does not use them at start.
- While the app runs, the base layer stays as chosen, also after a long
  absence.
- **Rain Radar** next to the layer's name and × next to an overlay's are
  on the main view, because a dialog covers the map. *Shown Now* in the
  picker repeats what is on instead of moving it out of the list, so
  every layer keeps its place there.

# Consequences

- Someone who always wants another base layer has to choose it after each
  start.
- The lines with buttons are 44 px high: a layer's heading takes about
  25 px more of the map than before, an overlay's line as well. With
  three overlays or more the lines scroll at two and a half lines, so
  the map and the bar stay on the screen with all 15.

# How to reverse

In `cirro/layers/manager.py` take `base_id` and `base_variant` from
`settings.load()` again.
