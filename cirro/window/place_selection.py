"""Which place the window is about: a saved place, an unsaved point (a
search result, a long press) or none, and what to call it
(docs/places.md). It keeps the pins and the list in step and hands what
is shown to the window."""

from dataclasses import dataclass

from cirro import locating

PICK_HINT = "Pan the map to the new place"


@dataclass(frozen=True)
class Shown:
    """What the header and the nowcast say about the selection."""

    title: str
    label: str  # next to the nowcast: "My location", "Not saved"
    position: tuple[float, float] | None
    place: object | None  # the saved place, for its actions
    unsaved: bool
    hint: str | None  # the nowcast's sentence without a position
    picking: bool


class PlaceSelection:
    def __init__(self, places, pins, sidebar, place_zoom, own, show_map, show):
        """`own`: the OwnState; `show_map()` brings the map to the front
        on the phone; `show(shown)` displays a `Shown`."""
        self.selected = None  # id of the selected place
        self.point = None  # unsaved point: (name, latitude, longitude)
        self.picking = False  # choosing a new place on the map
        self._places = places
        self._pins = pins
        self._sidebar = sidebar
        self._place_zoom = place_zoom
        self._own = own
        self._show_map = show_map
        self._show = show
        self._handlers = [
            (places, places.connect("changed", self._on_places_changed)),
            (pins, pins.connect("activated", lambda _, place_id: self.select(place_id))),
        ]

    def release(self):
        """The window is closed for good."""
        for owner, handler in self._handlers:
            owner.disconnect(handler)
        self._handlers = []

    @property
    def nothing(self):
        return self.selected is None and self.point is None

    def place(self, place_id):
        return self._places.get(place_id) if place_id else None

    def select(self, place_id, centre=False, show=True):
        place = self.place(place_id)
        # While choosing a new place, pins and rows don't change the
        # selection.
        if place is None or self.picking:
            return
        self.point = None
        self._pins.show_point(None)
        self.selected = place.id
        self._pins.select(place.id)
        self._sidebar.select(place.id)
        if centre and place.has_position:
            self._place_zoom.go_to(place.latitude, place.longitude)
        if show:
            self._show_map()
        self.update()

    def show_point(self, name, latitude, longitude, centre=False):
        """An unsaved point: a search result."""
        self.point = (name, latitude, longitude)
        self.selected = None
        self._pins.select(None)
        self._sidebar.select(None)
        self._pins.show_point((latitude, longitude))
        if centre:
            self._place_zoom.go_to(latitude, longitude)
        self._show_map()
        self.update()

    def _on_places_changed(self, _store):
        if self.selected and not self._places.get(self.selected):
            # The selected place was deleted.
            self.selected = None
            start = self._places.default
            if start.has_position:
                self.select(start.id, show=False)
                return
        self.update()

    def update(self):
        """Header title, nowcast place and the place's actions."""
        hint = None
        place = self.place(self.selected)
        if self.point:
            name, latitude, longitude = self.point
            title, label, position = name or "Selected Point", "Not saved", (latitude, longitude)
            place = None
        elif place:
            title, position = place.title, place.position
            label = locating.label(place, self._own.live) if place.own else ""
            if place.own and not position:
                hint = locating.hint(self._own.searching)
        else:
            title, label, position = "Weather Radar", "", None
        if self.picking:
            # The nowcast of the place selected before says nothing
            # about the one being chosen.
            label, position, hint = "", None, PICK_HINT
        self._show(Shown(title, label, position, place, bool(self.point), hint, self.picking))
