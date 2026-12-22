"""Cirro's Nominatim: the shared geocoder with Cirro's switch file, so
the project can move or pause the service without a software update
(docs/decisions/service-switch.md)."""

from phosh_toolkit import geocode, services

from cirro import REPO, USER_AGENT

SWITCH = services.Switch(
    f"https://raw.githubusercontent.com/{REPO}/main/data/services.json",
    USER_AGENT,
    "cirro",
    {"nominatim": geocode.NOMINATIM_URL},
    # A base URL or "off" instead of the file, for tests and own instances.
    env={"nominatim": "CIRRO_NOMINATIM_URL"},
)
# One for the whole app: it holds the session's search results.
GEOCODER = geocode.Geocoder(USER_AGENT, lambda: SWITCH.url("nominatim"))
