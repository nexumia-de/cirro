"""Cuts this process off from the network, for the tests (issue #208):
what a test sees must not depend on whether the servers answer."""

import ipaddress
import os
import socket
import sys

PROXIES = ("http_proxy", "https_proxy", "all_proxy")


def _is_local(host):
    """This computer, where tests run servers of their own."""
    if host in (None, "", "localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:  # a name
        return False


def _refuse(event, args):
    """An audit hook: it also sees connections that do not go through
    `urllib`, and a test that replaces `urlopen` does not remove it."""
    if event == "socket.getaddrinfo":
        host = args[0]
    elif event == "socket.connect" and args[0].family in (socket.AF_INET, socket.AF_INET6):
        host = args[1][0]
    else:
        return
    if isinstance(host, bytes):
        host = host.decode()
    if not _is_local(host):
        raise OSError(f"no network in the tests: {host}")


def _map_without_a_server():
    """libshumate downloads the tiles itself, which no audit hook sees:
    the map gets its usual source, with addresses that name no server."""
    try:
        import gi

        gi.require_version("Gtk", "4.0")
        gi.require_version("Shumate", "1.0")
        from gi.repository import Shumate
    except (ImportError, ValueError):  # tests without GTK run without it
        return
    registry_class = Shumate.MapSourceRegistry
    with_defaults = registry_class.new_with_defaults

    def new_with_defaults():
        registry = with_defaults()
        real = registry.get_by_id(Shumate.MAP_SOURCE_OSM_MAPNIK)
        kept = {
            name: getattr(real.props, name)
            for name in (
                "id",
                "name",
                "license",
                "license_uri",
                "min_zoom_level",
                "max_zoom_level",
                "tile_size",
                "projection",
            )
        }
        tiles = Shumate.TileDownloader.new("offline:///{z}/{x}/{y}.png")
        registry.remove(real.get_id())
        registry.add(Shumate.RasterRenderer(data_source=tiles, **kept))
        return registry

    registry_class.new_with_defaults = staticmethod(new_with_defaults)


def block():
    """For the rest of the process. Call it once, before the first window."""
    for name in PROXIES:  # one on this computer would be a way out
        os.environ.pop(name, None)
        os.environ.pop(name.upper(), None)
    sys.addaudithook(_refuse)
    _map_without_a_server()
