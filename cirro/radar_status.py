"""What the window says about the radar's state: the banner for
persistent states (no data, data out of date) and the texts of the
short-lived failure toasts. Short enough for 360 px
(docs/radar-architecture.md, "Refresh cycle")."""

from cirro.time_text import clock

NO_DATA = "No radar data"
RELOAD_FAILED = "Reload failed"
LAYER_FAILED = "Layer not available"
LAYER_LOADING = "Loading layer…"
LAYER_NO_DATA = "No data for this layer"


def banner(analysis_time, stale, failed):
    """(title, button label) of the banner, or None to hide it.
    `failed`: the last load failed and there is nothing to show."""
    if analysis_time is None:
        return (f"{NO_DATA} – check the connection", "Retry") if failed else None
    if stale:
        return (f"Radar data from {clock(analysis_time)} is out of date", "Reload")
    return None
