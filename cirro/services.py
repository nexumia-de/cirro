"""Endpoints the project can switch without a software update
(docs/decisions/service-switch.md). Reads data/services.json from the
repository at most once a day, only right before a request to such a
service, keeps the last good copy in the cache directory and falls back
to the built-in values. No GTK, so it runs in worker threads and tests."""

import json
import logging
import os
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from cirro import USER_AGENT

REMOTE_URL = "https://raw.githubusercontent.com/nexumia-de/cirro/main/data/services.json"
# Fetched at most once a day; after a failure, tried again after an hour.
MAX_AGE = 24 * 3600
RETRY_AFTER = 3600
TIMEOUT = 5
MAX_BYTES = 16 * 1024
# Overrides the switch file, e.g. for a local Nominatim or "off".
NOMINATIM_ENV = "CIRRO_NOMINATIM_URL"

log = logging.getLogger(__name__)


class ServiceOff(OSError):
    """The project switched the service off for now."""


@dataclass(frozen=True)
class Endpoint:
    url: str
    off: bool = False


DEFAULTS = {"nominatim": Endpoint("https://nominatim.openstreetmap.org/")}


def _base_url(url):
    return url if url.endswith("/") else url + "/"


def parse(data):
    """The valid entries of a switch file, by service name; anything
    malformed or unknown is left out, so the built-in value stays."""
    found: dict[str, Endpoint] = {}
    if not isinstance(data, dict):
        return found
    for name in DEFAULTS:
        entry = data.get(name)
        if not isinstance(entry, dict):
            continue
        url, off = entry.get("url"), entry.get("off", False)
        if isinstance(url, str) and url.startswith("https://") and isinstance(off, bool):
            found[name] = Endpoint(_base_url(url), off)
    return found


def cache_path():
    root = os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache"
    return Path(root) / "cirro" / "services.json"


class Switch:
    """The current endpoints, refreshed from REMOTE_URL when older than a
    day. Safe to call from several threads."""

    def __init__(self, path=None, url=REMOTE_URL):
        self._path = Path(path) if path else None
        self._url = url
        self._lock = threading.Lock()
        self._endpoints = None
        self._retry_at = 0.0

    def endpoint(self, name):
        with self._lock:
            path = self._path or cache_path()
            if self._endpoints is None:
                self._endpoints = self._read(path)
            if self._is_due(path):
                self._fetch(path)
            return self._endpoints.get(name, DEFAULTS[name])

    def _read(self, path):
        try:
            return parse(json.loads(path.read_text()))
        except (OSError, ValueError):
            return {}

    def _is_due(self, path):
        now = time.time()
        if now < self._retry_at:
            return False
        try:
            return now - path.stat().st_mtime >= MAX_AGE
        except OSError:
            return True

    def _fetch(self, path):
        request = urllib.request.Request(self._url, headers={"User-Agent": USER_AGENT})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
                body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES:
                raise ValueError("switch file too large")
            data = json.loads(body)
            if not isinstance(data, dict):
                raise ValueError("switch file is not an object")
        except (OSError, ValueError) as error:
            # Keep the cached or built-in endpoints until the next try.
            log.info("service switch not loaded: %s", error)
            self._retry_at = time.time() + RETRY_AFTER
            return
        self._endpoints = parse(data)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_suffix(".part")
            partial.write_bytes(body)
            partial.replace(path)
        except OSError as error:
            log.info("service switch not cached: %s", error)
            self._retry_at = time.time() + MAX_AGE


_switch = Switch()


def nominatim():
    """Base URL of the Nominatim instance to use, ending with "/".
    Raises ServiceOff when the project switched it off."""
    override = os.environ.get(NOMINATIM_ENV, "").strip()
    if override:
        endpoint = Endpoint("", True) if override == "off" else Endpoint(_base_url(override))
    else:
        endpoint = _switch.endpoint("nominatim")
    if endpoint.off:
        raise ServiceOff("Nominatim is switched off")
    return endpoint.url
