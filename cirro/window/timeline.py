"""Whose time the time bar shows: the radar's frames, or the steps of a
DWD base layer (docs/map-layers.md). The one place that asks which; the
radar and the layers each write the bar only while it is theirs."""


class Timeline:
    def __init__(self, timebar, radar, layers, chart, title):
        """`radar`: the RadarView; `layers`: the LayerControl; `chart`:
        the nowcast's, which shares the bar's axis while that shows the
        radar; `title`: the header's, for "Updated …"."""
        self._timebar = timebar
        self._radar = radar
        self._layers = layers
        self._chart = chart
        self._title = title
        timebar.set_ready(self.ready)
        chart.set_axis(self._axis)
        radar.changed = self.update_subtitle
        self._handlers = [
            (timebar, timebar.connect("selected", self._on_selected)),
            (timebar, timebar.connect("blend", self._on_blend)),
            (layers.manager, layers.manager.connect("changed", self._on_base_changed)),
        ]
        self.update_subtitle()

    def release(self):
        """The window is closed for good."""
        for owner, handler in self._handlers:
            owner.disconnect(handler)
        self._handlers = []
        self._timebar.set_ready(lambda index: True)
        self._chart.set_axis(lambda: None)
        self._radar.changed = lambda: None

    def ready(self, index):
        """Whether playback may move on to `index`."""
        if self._layers.radar:
            return self._radar.is_rendered(index)
        return self._layers.ready(index)

    def update_subtitle(self):
        """ "Updated …" is about the layer the map shows (issue #92)."""
        shown = self._radar if self._layers.radar else self._layers
        self._title.set_subtitle(shown.updated_text())

    def _axis(self):
        return self._timebar.axis(self._chart) if self._layers.radar else None

    def _on_base_changed(self, _manager):
        self._radar.set_shown(self._layers.radar)
        self.update_subtitle()
        # A switch to a timeless or still loading layer emits no
        # "selected", but the chart has to drop the radar's axis.
        self._chart.queue_draw()

    def _on_selected(self, timebar, index):
        if not self._layers.radar:
            self._chart.set_selected(None)
            self._layers.selected(index, None)
            return
        self._chart.set_selected(timebar.selected_time)
        self._layers.selected(index, self._radar.entries[index].valid_time)
        self._radar.select(index)

    def _on_blend(self, timebar, index, fraction):
        if not self._layers.radar:
            return
        self._chart.set_selected(timebar.selected_time)
        self._radar.blend(index, fraction)
