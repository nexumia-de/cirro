"""The window's breakpoints: what gives way on a narrow or a short
window (docs/radar-architecture.md, "Layout"). Only the last matching
one applies."""

import gi

gi.require_version("Adw", "1")
from gi.repository import Adw  # noqa: E402
from phosh_toolkit.widgets import weakly  # noqa: E402

from cirro.side_panel import LANDSCAPE_MAX_HEIGHT  # noqa: E402

# Below this width the sidebar collapses into its own page.
SIDEBAR_MIN_WIDTH = 600
# Below this width the map scale would overlap the attribution, also
# next to the sidebar.
SCALE_MIN_WIDTH = 860
# The scale is at most this wide and has a margin: a long attribution
# ends before it. libshumate's own default, and not less: the bar is a
# label, never shorter than its text, and with a smaller maximum it
# would state less than its length ("100 km" on a bar of 50 px).
SCALE_MAX_WIDTH = 150
SCALE_ROOM = SCALE_MAX_WIDTH + 16
# Below this height the nowcast chart leaves too little map; the
# sentence stays.
CHART_MIN_HEIGHT = 560
# Below this height a bar under the map has no room for the legend and
# the sun and wind: the map would be too low for its buttons.
LEGEND_MIN_HEIGHT = 480


def install(window, scale, note, chart, split, to_map, side, legends, details):
    """`scale`: the map's, `note`: its attribution; `chart`: the nowcast's; `to_map`: the list's
    "Back to Map" button; `side`: the SidePanel; `legends`: their box;
    `details`: the sun and wind line."""

    def breakpoint(condition, *setters, on_apply=None, on_unapply=None):
        point = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(condition))
        for widget, name, value in setters:
            point.add_setter(widget, name, value)
        if on_apply:
            point.connect("apply", on_apply)
        if on_unapply:
            point.connect("unapply", on_unapply)
        window.add_breakpoint(point)

    note.set_margin_start(SCALE_ROOM)
    no_scale = ((scale, "visible", False), (note, "margin-start", 0))
    no_chart = (chart, "visible", False)
    collapsed = (split, "collapsed", True)
    to_map_shown = (to_map, "visible", True)
    # Short phone windows, portrait (360×500) and landscape (720×360).
    phone_short = (*no_scale, no_chart, collapsed, to_map_shown)
    breakpoint(f"max-width: {SCALE_MIN_WIDTH}sp", *no_scale)
    breakpoint(f"max-height: {CHART_MIN_HEIGHT}sp", *no_scale, no_chart)
    breakpoint(f"max-width: {SIDEBAR_MIN_WIDTH}sp", *no_scale, collapsed, to_map_shown)
    breakpoint(
        f"max-width: {SIDEBAR_MIN_WIDTH}sp and max-height: {CHART_MIN_HEIGHT}sp", *phone_short
    )
    # Phone in landscape (issue #107): the list is a page of its own
    # and the nowcast sits next to the map.
    breakpoint(
        f"max-height: {LANDSCAPE_MAX_HEIGHT}sp",
        *phone_short,
        on_apply=weakly(side.to_side),
        on_unapply=weakly(side.to_bar),
    )
    # Narrow and short, e.g. 360×400: the bar stays under the map (the
    # last matching breakpoint wins), without the legend and the sun
    # and wind, or the time bar would lie below the window's edge
    # (issue #151).
    breakpoint(
        f"max-width: {SIDEBAR_MIN_WIDTH}sp and max-height: {LEGEND_MIN_HEIGHT}sp",
        *phone_short,
        (legends, "visible", False),
        (details, "fits", False),
    )
