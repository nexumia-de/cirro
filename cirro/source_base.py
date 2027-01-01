"""What the window asks of a source of radar frames: the contract of
RadarSource (DWD), DmiSource and SourceSwitch, which chooses between
them."""

from gi.repository import GObject


class Source(GObject.Object):
    """Signals `changed` when the timeline of `store` (a FrameStore)
    changed and `failed(message, show)` when a refresh failed; `show`:
    the user asked for it, or there is nothing to show. `loading` while
    a request runs, `stale` while the newest analysis is too old to pass
    as current, `provider` whose data it is ("dwd" or "dmi")."""

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, ()),
        "failed": (GObject.SignalFlags.RUN_FIRST, None, (str, bool)),
    }

    loading = GObject.Property(type=bool, default=False)
    stale = GObject.Property(type=bool, default=False)
    provider = GObject.Property(type=str, default="dwd")

    def start(self):
        """Load what is cached, then fetch."""
        raise NotImplementedError

    def set_active(self, active):
        """Fetch only while someone looks; catch up when they are back."""
        raise NotImplementedError

    def refresh(self):
        """Fetch now: the user asked."""
        raise NotImplementedError

    def stop(self):
        """The window is closed for good: fetch no more, and end a
        running refresh after the download it waits for."""
        raise NotImplementedError

    def set_metered(self, metered):
        """Fetch less often on a metered connection."""

    def set_provider(self, name):
        """Show the radar of `name`, where the source has a choice."""
