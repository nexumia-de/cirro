"""The short rain status of every place for the places list (issue
#56): "Rain in 35 min", "Raining, stops in 25 min", "Dry for 2 h".
Each place is sampled in one pass over the frames in a worker thread,
again when a new analysis arrives or the places change. A place is
sampled only by the radar that covers it (provider.for_point), so
switching the source (issue #146) keeps the statuses of the places the
other radar covers, until those frames are out of date."""

import threading
from collections import namedtuple
from datetime import UTC, datetime

from gi.repository import GLib

from cirro import nowcast
from cirro.provider import for_point
from cirro.source import is_stale

# A status and the analysis it was sampled from, by which radar.
Status = namedtuple("Status", "text analysis_time provider")


class PlacesRain:
    def __init__(self, store, callback, now=lambda: datetime.now(UTC)):
        """`callback({place id: text})` on the main thread."""
        self._store = store
        self._callback = callback
        self._now = now
        self._entries = []
        self._analysis_time = None
        self._provider = "dwd"
        self._place_ids = set()
        self._status = {}  # place id → Status
        self._generation = 0
        store.connect("changed", lambda *_: self._start())

    def set_frames(self, entries, analysis_time, provider_name="dwd"):
        """`provider_name`: the radar the frames come from (`dwd` or `dmi`)."""
        self._entries = list(entries)
        self._analysis_time = analysis_time
        self._provider = provider_name
        self._start()

    def expire(self):
        """Drop kept statuses that are out of date by now (the window
        calls this when the radar's stale state changes)."""
        self._publish()

    def _start(self):
        self._generation += 1
        if not self._entries:
            return
        model = self._store.model
        places = [model.get_item(i) for i in range(model.get_n_items())]
        places = [p for p in places if p.has_position]
        self._place_ids = {p.id for p in places}
        # Only the places the current radar covers are sampled; the
        # others keep the status they got from the other radar.
        covered = []
        for p in places:
            point = (round(p.latitude, 3), round(p.longitude, 3))
            if for_point(*point) == self._provider:
                covered.append((p.id, point))
        ids = [i for i, _ in covered]
        points = [point for _, point in covered]
        generation = self._generation
        entries, analysis_time = self._entries, self._analysis_time
        provider_name = self._provider

        def work():
            series = nowcast.series_many(
                entries, analysis_time, points, cancelled=lambda: generation != self._generation
            )
            if series is None:
                return
            texts = {i: nowcast.short(values) for i, values in zip(ids, series, strict=False)}
            GLib.idle_add(
                self._done,
                generation,
                texts,
                analysis_time,
                provider_name,
                priority=GLib.PRIORITY_DEFAULT,
            )

        threading.Thread(target=work, name="places-rain", daemon=True).start()

    def _done(self, generation, texts, analysis_time, provider_name):
        if generation == self._generation:
            for place_id, text in texts.items():
                self._status[place_id] = Status(text, analysis_time, provider_name)
            self._publish()
        return GLib.SOURCE_REMOVE

    def _publish(self):
        """Drop removed places, and statuses from the other radar that
        are out of date, then show the rest."""
        now = self._now()
        self._status = {
            place_id: status
            for place_id, status in self._status.items()
            if place_id in self._place_ids
            and (status.provider == self._provider or not is_stale(status.analysis_time, now))
        }
        self._callback({place_id: s.text for place_id, s in self._status.items()})
