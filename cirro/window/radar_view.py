"""The radar in the window: the source's frames on the time bar while
the radar is the base layer, their textures on the map, the rain at the
places, and what the window says while there is no data (banner, time
bar, nowcast; docs/radar-architecture.md, "Refresh cycle")."""

from cirro import radar_status
from cirro.renderer import CAPACITY, FrameRenderer
from cirro.time_text import clock


class RadarView:
    def __init__(
        self,
        source,
        timebar,
        radar_layer,
        nowcast,
        places_rain,
        details,
        banner,
        reload,
        show_toast,
    ):
        """`reload()` for the banner's button; `show_toast(title)` for a
        reload that failed with data on the map. `changed()`, set by the
        owner of the header, is called when the time of the data may have
        changed."""
        self.entries = []  # the timeline on the time bar and the map
        self.failed = False  # the last load failed and there is nothing to show
        # Whether the radar is the base layer: then the time bar is its.
        self.shown = True
        self.changed = lambda: None
        self._source = source
        self._timebar = timebar
        self._radar_layer = radar_layer
        self._nowcast = nowcast
        self._places_rain = places_rain
        self._details = details
        self._banner = banner
        self._reload = reload
        self._show_toast = show_toast
        self.renderer = FrameRenderer(self._on_rendered)
        self._handlers = [
            (source, source.connect("changed", self._on_frames_changed)),
            (source, source.connect("failed", self._on_failed)),
            (source, source.connect("notify::stale", self._update_banner)),
            (banner, banner.connect("button-clicked", self._on_banner_clicked)),
        ]

    def release(self):
        """The window is closed for good: the source and the renderer
        answer nobody."""
        for owner, handler in self._handlers:
            owner.disconnect(handler)
        self._handlers = []
        self.renderer.stop()

    def set_shown(self, shown):
        """The base layer changed: the radar gets the time bar back, or
        leaves it to a map layer."""
        self.shown = shown
        if shown and self.entries:
            self._timebar.set_frames(self.entries, self._source.store.analysis_time)
        self._set_failed(self.failed)

    def updated_text(self):
        """The header's "Updated 09:05", "" without data."""
        t0 = self._source.store.analysis_time
        return f"Updated {clock(t0)}" if t0 else ""

    # Frames

    def _on_frames_changed(self, source):
        self.entries = source.store.timeline()
        t0 = source.store.analysis_time
        self.changed()
        if self.shown:
            self._timebar.set_frames(self.entries, t0)
        self._nowcast.set_frames(self.entries, t0)
        self._places_rain.set_frames(self.entries, t0)
        self._details.refresh()
        # Without data here the radar was switched to a source that has
        # none yet: that failed before, or its first request runs.
        self._set_failed(t0 is None and not source.loading)

    def is_rendered(self, index):
        return self.renderer.get(self.entries[index]) is not None

    def select(self, index):
        """Show frame `index`; returns its valid time."""
        rendered = self.renderer.get(self.entries[index])
        if rendered:
            self._radar_layer.set_frame(rendered.texture, rendered.bounds)
        # Render the selected frame first, then the ones playback needs next.
        n = len(self.entries)
        ahead = [(index + k) % n for k in range(CAPACITY - 1)]
        behind = [(index - 1) % n]
        self.renderer.request([self.entries[i] for i in ahead + behind])
        return self.entries[index].valid_time

    def blend(self, index, fraction):
        """Playback between two frames: crossfade their textures."""
        rendered = self.renderer.get(self.entries[index])
        if not rendered:
            return
        following = None
        if fraction and index + 1 < len(self.entries):
            following = self.renderer.get(self.entries[index + 1])
        if following and following.bounds != rendered.bounds:
            following = None
        self._radar_layer.set_frame(
            rendered.texture, rendered.bounds, following and following.texture, fraction
        )

    def _on_rendered(self, name):
        index = self._timebar.index
        if self.shown and self.entries and self.entries[index].name == name:
            rendered = self.renderer.get(self.entries[index])
            self._radar_layer.set_frame(rendered.texture, rendered.bounds)

    # No data, old data

    def _update_banner(self, *_):
        state = radar_status.banner(
            self._source.store.analysis_time, self._source.stale, self.failed
        )
        self._banner.set_revealed(state is not None)
        if state:
            self._banner.set_title(state[0])
            self._banner.set_button_label(state[1])

    def _on_banner_clicked(self, *_):
        # Retry without data: back to "Loading" until the answer is in.
        self._set_failed(False)
        self._reload()

    def _set_failed(self, failed):
        no_data = self._source.store.analysis_time is None
        self.failed = failed and no_data
        if self.shown and no_data:
            self._timebar.set_empty(radar_status.NO_DATA if self.failed else None)
        self._nowcast.set_failed(self.failed)
        self._update_banner()

    def _on_failed(self, source, message, show):
        # No data at all is a state: banner and time bar, not a toast
        # that blocks the queue (Undo, "Location unavailable").
        self._set_failed(True)
        if show and not self.failed:
            self._show_toast(radar_status.RELOAD_FAILED)
