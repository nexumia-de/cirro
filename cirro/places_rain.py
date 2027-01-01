"""The short rain status of every place for the places list (issue
#56): "Rain in 35 min", "Raining, stops in 25 min", "Dry for 2 h".
All places are sampled in one pass over the frames in a worker thread,
again when the timeline or the places change; only what is new is read
from the files (issue #191)."""

from cirro import nowcast
from cirro.sampling import Sampling


class PlacesRain:
    def __init__(self, store, callback):
        """`callback({place id: text})` on the main thread."""
        self._store = store
        self._callback = callback
        self._entries = []
        self._analysis_time = None
        # Rates per member and point. Kept in place: a worker that was
        # stopped while it read a member still adds that one.
        self._cache = {}
        self._sampling = Sampling("places-rain", self._done)
        store.connect("changed", lambda *_: self._start())

    def set_frames(self, entries, analysis_time):
        self._entries = list(entries)
        self._analysis_time = analysis_time
        self._start()

    def stop(self):
        """The window is closed for good: sample nothing more."""
        self._sampling.stop()

    def _start(self):
        self._sampling.stop()
        if not self._entries:
            return
        model = self._store.model
        places = [model.get_item(i) for i in range(model.get_n_items())]
        places = [p for p in places if p.has_position]
        ids = [p.id for p in places]
        points = [(round(p.latitude, 3), round(p.longitude, 3)) for p in places]
        entries, analysis_time = self._entries, self._analysis_time
        cache = self._cache
        names, wanted = {e.name for e in entries}, set(points)
        for key in list(cache):
            if key[0] not in names or key[1:] not in wanted:
                del cache[key]

        def work(cancelled):
            series = nowcast.series_many(entries, analysis_time, points, cache, cancelled=cancelled)
            if series is None:
                return None
            return {i: nowcast.short(values) for i, values in zip(ids, series, strict=False)}

        self._sampling.start(work)

    def _done(self, texts):
        self._callback(texts)
