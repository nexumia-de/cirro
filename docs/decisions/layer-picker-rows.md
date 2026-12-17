---
type: Decision Record
title: Layer picker rows name the variant in the subtitle
description: In the Map Layers dialog the chosen variant is the first part of a wrapping subtitle, subtitles use plain words, and model names move next to the legend, which names the layer shown.
tags: [decision, map, layers, design]
generated: { by: claude-code/2.1.332, at: 2026-11-30T12:30:00Z }
---

# Status

Accepted on 2026-11-30 by the cloud sprint, by best practice; the owner
delegated such decisions on 2026-11-30 (issue #92).

# Context

At 360 px the value of a variant drop-down next to the title was cut to
"6 h…" or "…", worst in rows that also have a switch. Subtitles named
models ("ICON-EU model", "AICON, ~28 km", "NowCastMIX") and said
"· overlay" on half of the rows. The map did not say which layer it
showed; "Updated …" in the header was always the radar's time.

# Decision

- A row with variants stays one `AdwComboRow`, with `use-subtitle`:
  no value next to the title. Its subtitle is "variant · note" and
  wraps, so nothing is cut. A second row below the chosen layer was
  rejected: the variant of a layer that is not chosen would be hidden,
  and choosing a variant is how such a layer is chosen.
- `Layer.note` is plain words (area, reach); the model is
  `Layer.details`, or `Variant.details` where a variant comes from
  another model. "overlay" is not written: the switch says it.
- The legend has a heading: the layer and variant ("Pollen · Birch"),
  then the details in dim text. It is shown as soon as the layer is
  chosen, also while the legend loads or when a layer has none.
- The header's "Updated …" is about the base layer shown: the model run
  of a forecast, else the latest step that is not in the future, a date
  for daily layers, nothing for layers without time.

# Consequences

- Overlays have no legend; their details are shown in a line each below
  the legend ([map layers](../map-layers.md), issue #104).
- libadwaita sets the subtitle to the variant alone: before
  `notify::selected` in 1.5, after it in later versions (read in
  `adw-combo-row.c` on 2026-11-30). The picker therefore sets its own
  subtitle on `notify::selected` and again on `notify::subtitle`. Run
  on 1.5, 1.7.6 and 1.10.0 (the libadwaita of `org.gnome.Platform//51`,
  the Flatpak's runtime): the note stays after a variant is chosen; a
  test also writes the subtitle the way later versions do.
- To reverse: in `cirro/layers/picker.py` build the rows without
  `use_subtitle` and pass `subtitle(layer)`.
