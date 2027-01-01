"""Looks up the default names of places in a worker thread
(docs/places.md, names). Only when a place is created or moved, never per
frame or pan; offline it retries later, and the place shows its
coordinates meanwhile."""

import logging
import queue
import threading

from gi.repository import GLib

from cirro.nominatim import GEOCODER
from cirro.places import PlaceStore, coordinates

log = logging.getLogger(__name__)

RETRY_SECONDS = 300


class Namer:
    def __init__(self, store, enabled=True):
        self._store = store
        self._enabled = enabled
        self._queue = queue.Queue()
        self._pending = set()
        self._retry = 0
        self._thread = None
        self._stopped = False

    def request(self, place):
        if self._stopped or not self._enabled or not place.has_position or place in self._pending:
            return
        self._pending.add(place)
        self._queue.put((place, place.position))
        if self._thread is None:
            self._thread = threading.Thread(target=self._work, name="namer", daemon=True)
            self._thread.start()

    def request_unnamed(self):
        for place in self._store.unnamed():
            self.request(place)

    def stop(self):
        """The window is closed for good. Lookups that were asked for still
        end and are saved, then the worker thread ends; what failed is
        looked up again by the next window."""
        self._stopped = True
        self._queue.put(None)
        if self._retry:
            GLib.source_remove(self._retry)
            self._retry = 0

    def _work(self):
        while True:
            item = self._queue.get()
            if item is None:
                return
            place, position = item
            try:
                name = GEOCODER.reverse(*position)
                if name is not None and not isinstance(name, str):
                    raise ValueError("the name is not a text")
            except Exception as error:  # network, server, an answer of another shape
                # Whatever it is, the next lookup needs this thread.
                log.info("no place name for %s: %s", position, error)
                GLib.idle_add(self._failed, place, priority=GLib.PRIORITY_DEFAULT)
                continue
            GLib.idle_add(self._named, place, position, name, priority=GLib.PRIORITY_DEFAULT)

    def _named(self, place, position, name):
        self._pending.discard(place)
        if self._stopped:
            # Another window may have changed the places since: into the
            # file as it is now, not over it.
            store = PlaceStore(self._store.path, self._store.read_only)
            place = store.get(place.id)
            if place is None:
                return GLib.SOURCE_REMOVE
        # A place moved in the meantime gets its own lookup.
        if place.position != position:
            self.request(place)
        elif not place.default_name:
            # Nowhere (e.g. at sea): keep the coordinates as the name so
            # that it is not looked up again.
            place.default_name = name or coordinates(*position)
        return GLib.SOURCE_REMOVE

    def _failed(self, place):
        self._pending.discard(place)
        if not self._retry and not self._stopped:
            self._retry = GLib.timeout_add_seconds(RETRY_SECONDS, self._on_retry)
        return GLib.SOURCE_REMOVE

    def _on_retry(self):
        self._retry = 0
        self.request_unnamed()
        return GLib.SOURCE_REMOVE
