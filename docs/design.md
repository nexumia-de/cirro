---
type: Concept
title: Visual design
description: Stock libadwaita with Cirro's teal accent, why it is not a colour of the radar scale, and the Style choice (Follow System / Light / Dark) in the preferences.
tags: [design, accent, dark-mode, preferences, libadwaita]
resource: ../cirro/style.css
generated: { by: claude-code/2.1.332, at: 2026-11-30T12:00:00Z }
sources:
  - id: issue-88
    title: "No own accent colour and no Style (Follow System / Light / Dark) choice"
    url: https://github.com/nexumia-de/cirro/issues/88
---

Cirro follows the toolkit's [visual design](../../phosh-toolkit/docs/design.md)
and [adaptive UI](../../phosh-toolkit/docs/adaptive-libadwaita.md)
rules. Everything except the accent and the data colours is
libadwaita's.

# Accent

Teal `#0e7c86` with white text (contrast 4.95:1), set only through
`--accent-bg-color`/`--accent-fg-color` in `cirro/style.css`
([one accent per app](../../phosh-toolkit/docs/decisions/app-accent-colours.md)).[^issue-88]
The same file repeats it as `@define-color accent_bg_color`,
`accent_fg_color` and `accent_color`, because libadwaita 1.5 hosts
(Ubuntu 24.04, the dev container) do not read the CSS variables.

Why teal: the selected pin, the pick-mode pin and the Save button are
`suggested-action`, drawn in the accent on top of the radar.
libadwaita's default blue is close to the radar classes 0.5 mm/h
(`#4A9EE8`) and 1 mm/h (`#1C5FD1`), so the selected pin blended into
moderate rain. Teal lies between the scale's blues and its green
(`#2EB84F`, [colour scale](decisions/colour-scale.md)). Over the map
(classes drawn with alpha `0xB8`) it has more luminance contrast than
libadwaita's blue against every class: 2.0–3.5:1 against 0.1, 0.5, 2, 5
and 10 mm/h; against 1, 20 and 50 mm/h it is about as light as the
class (1.2–1.4:1) and stands apart by hue only. The colour is the proposal of the issue; the
owner may choose another hue.

# Style

Light and dark follow the system. Preferences → Appearance → **Style**
offers Follow System, Light and Dark (`phosh_toolkit.style.style_row`
in `cirro/preferences.py`). A choice applies at once, is kept as
`style` (`system`, `light`, `dark`) in the group `[appearance]` of
`settings.ini` (`cirro/settings_file.py`) and is applied at start-up in
`cirro/main.py`. An unknown stored value means Follow System. High
contrast always follows the system.

# Data colours

The radar scale (`cirro/colors.py`), the layer legends and the warning
chips are fixed data colours, which the toolkit allows; each has a
legend or a text next to it.

# Review checklist

The toolkit's checklist, and for Cirro: the selected pin stays
visible on every radar class, in light and dark.
