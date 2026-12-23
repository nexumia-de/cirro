---
type: Decision Record
title: Layer picker rows name the variant in the subtitle and show the layer when tapped
description: In the Map Layers dialog a tap on a row shows the layer, a button at its end chooses the variant, the chosen variant is the first part of a wrapping subtitle, subtitles use plain words, and model names move next to the legend, which names the layer shown.
tags: [decision, map, layers, design]
generated: { by: claude-code/2.1.332, at: 2026-11-30T12:30:00Z }
---

# Status

Accepted on 2026-11-30 by the cloud sprint, by best practice; the owner
delegated such decisions on 2026-11-30 (issue #92). Changed on
2026-12-23 (issue #145): the row is no longer an `AdwComboRow`; the
firm's decision, along the issue's proposal.

# Context

At 360 px the value of a variant drop-down next to the title was cut to
"6 h…" or "…", worst in rows that also have a switch. Subtitles named
models ("ICON-EU model", "AICON, ~28 km", "NowCastMIX") and said
"· overlay" on half of the rows. The map did not say which layer it
showed; "Updated …" in the header was always the radar's time.

As an `AdwComboRow` the whole row opened the list of variants, while the
rows without variants turned their layer on. Choosing the ticked variant,
usually the wanted one, did nothing, because `notify::selected` is only
emitted for another one (issue #145).

# Decision

- A tap on a row uses its radio button or switch, with or without
  variants.
- A row with variants stays one row (`VariantRow`, an `AdwActionRow`)
  with a button at its end that opens the list; in overlay rows it is
  before the switch, so all switches line up. Choosing a variant, also
  the ticked one, shows the layer; opening the list alone changes
  nothing. There is no value next to the title: the subtitle is
  "variant · note" and wraps, so nothing is cut. A second row below the
  chosen layer was rejected: the variant of a layer that is not chosen
  would be hidden.
- Keeping the combo row and turning the layer on when its list opens was
  rejected: a look at the list would already change the map, and a
  second tap would still be needed to close it.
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
- The list is Cirro's own (`GtkMenuButton`, `GtkPopover`, `GtkListBox`),
  with rows of at least 44 px; it scrolls when long and opens at the
  ticked variant.
- To reverse: in `cirro/layers/picker.py` build the rows with variants as
  `AdwComboRow` again (before issue #145), and turn the layer on when the
  list opens.
