"""What the app says about the own location while it is searched for,
when that failed and before the first fix (docs/places.md, own location;
issue #147)."""

import gi

gi.require_version("Adw", "1")
from gi.repository import Adw  # noqa: E402

from cirro import toasts  # noqa: E402

FINDING = "Finding your location…"
UNKNOWN = "Your location is not known yet"
UNAVAILABLE = "Location unavailable"
TURN_ON = "Turn on location in the system settings"

# How a refusal reads in the message of `Location.failed`. libportal
# 0.7.1 (libportal/location.c) says "StartLocation canceled" when the
# user denied access and "StartLocation failed" when GeoClue did not
# start, as with location switched off; NotAllowed is the portal's error
# when a policy disables location (xdg-desktop-portal 1.18.4,
# src/location.c). Any other error means there is no working portal,
# where the settings do not help.
REFUSALS = (
    "StartLocation canceled",
    "StartLocation failed",
    "org.freedesktop.portal.Error.NotAllowed",
    "The location portal refused",
)


def label(place, live):
    """What the nowcast row says next to the own location; `live` is
    whether there is a fix from this session."""
    if not place.has_position:
        return ""
    return "My location" if live else "My location, last known"


def hint(searching):
    """The nowcast's sentence for an own location without a position."""
    return FINDING if searching else UNKNOWN


def refused(message):
    """Whether the portal answered and said no."""
    return any(text in message for text in REFUSALS)


def failed_toast(message):
    """The toast for a search the user asked for; Search is the way on
    without a location."""
    toast = Adw.Toast(title=UNAVAILABLE, button_label="_Search", action_name="win.search")
    if refused(message):
        toasts.set_text(toast, UNAVAILABLE, TURN_ON, toasts.CHARS_WITH_BUTTON)
    return toast
