"""The own location in the window: the search the user asks for with
"Show My Location" or "Current Location", the fixes of the location
portal, and what the map and the list say meanwhile (docs/places.md, own
location)."""

from cirro import locating


class OwnLocation:
    def __init__(
        self,
        location,
        parent,
        places,
        namer,
        pins,
        selection,
        state,
        map_buttons,
        sidebar,
        page_toasts,
        add_place_here,
    ):
        """`location`: the portal's, started for the window `parent`;
        `state`: the OwnState; `add_place_here()` saves a place at the
        own location."""
        self._location = location
        self._parent = parent
        self._places = places
        self._namer = namer
        self._pins = pins
        self._selection = selection
        self._state = state
        self._map_buttons = map_buttons
        self._sidebar = sidebar
        self._page_toasts = page_toasts
        self._add_place_here = add_place_here
        # Once the portal gave a fix, follow the own location from the
        # start (issue #41).
        self.wanted = places.location_enabled
        self._handlers = [
            (location, location.connect("changed", self._on_location)),
            (location, location.connect("failed", self._on_failed)),
            (map_buttons, map_buttons.connect("locate", self.locate)),
        ]

    def release(self):
        """The window is closed for good: the portal answers nobody."""
        self._location.stop()
        for owner, handler in self._handlers:
            owner.disconnect(handler)
        self._handlers = []

    @property
    def searching(self):
        return self._state.searching

    def set_active(self, active):
        """Track the location only while the window can be seen."""
        if not active:
            self._location.stop()
        elif self.wanted:
            self._location.start(self._parent)

    def locate(self, *_):
        """ "Show My Location"."""
        own = self._places.own
        if own.has_position or self._selection.nothing:
            # The last known position until the fix arrives; without one
            # a place selected before stays until then.
            self._selection.select(own.id, centre=True)
        self.find()

    def find(self):
        """Go to the own location on the first fix of this session."""
        if not self._state.live:
            self._state.centre_on_fix = True
        self._start()

    def add_current(self, _=None):
        """A saved place at the own location; waits for a fix if there is
        none from this session."""
        if self._state.live:
            self._add_place_here()
        else:
            self._state.add_on_fix = True
            self._start()

    def _start(self):
        self.wanted = True
        # Before the start, which may fail at once.
        self._show_searching()
        self._location.start(self._parent)

    def _show_searching(self):
        self._map_buttons.set_searching(self.searching)
        self._sidebar.set_searching(self.searching)
        self._selection.update()

    def _on_location(self, location, latitude, longitude, accuracy):
        own = self._places.own
        state = self._state
        if self._places.update_own(latitude, longitude):
            self._namer.request(own)
        if not state.live:
            state.live = True
            self._pins.set_live(True)
        if self._selection.nothing:
            self._selection.select(own.id, show=False)
        if state.centre_on_fix:
            state.centre_on_fix = False
            self._selection.select(own.id, centre=True)
        if state.add_on_fix:
            state.add_on_fix = False
            self._add_place_here()
        self._show_searching()

    def _on_failed(self, location, message):
        # The own pin keeps its last known position.
        self.wanted = False
        if self.searching:
            self._state.centre_on_fix = self._state.add_on_fix = False
            self._show_searching()
            self._page_toasts.add_toast(locating.failed_toast(message))
