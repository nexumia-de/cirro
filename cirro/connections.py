"""urllib.request.urlopen() that keeps the connection to a server open for
the next request of the same thread, so that only the first one waits for
the TLS handshake. Everything else is urllib's: proxies from the
environment, redirects, `file:` URLs, HTTPError. GET only, no GTK."""

import functools
import http.client
import select
import socket
import threading
import urllib.error
import urllib.request
from typing import Any

from cirro.back_to_now import boot_seconds

# Seconds a connection may lie unused. Short, because one that broke without
# a word lets a request on it hang until its timeout.
IDLE = 15


class _Kept(dict):
    """(class, server, tunnelled server) → (connection, unused since) of
    one thread. Goes with the thread, and closes them then."""

    def __del__(self):
        for connection, _since in self.values():
            connection.close()


class _Thread(threading.local):
    def __init__(self):
        self.kept = _Kept()


_thread = _Thread()


class _Response(http.client.HTTPResponse):
    """Closing it closes the connection, unless keep() was called."""

    connection: Any = None
    key = None
    whole = False

    def close(self):
        connection, self.connection = self.connection, None
        super().close()
        if connection is None:
            return
        if self.whole and not self.will_close:
            _thread.kept[self.key] = (connection, boot_seconds())
        else:
            connection.close()


def keep(response):
    """Call before closing a `response` whose body was read to its end:
    the next request can use the connection. With a rest of the body
    still to come it cannot."""
    if isinstance(response, _Response):
        response.whole = True


def limit_wait(response, seconds):
    """Let each read of the rest of `response` wait at most `seconds`.
    → False when its connection cannot be kept anyway."""
    if not isinstance(response, _Response) or response.will_close:
        return False
    response.connection.sock.settimeout(seconds)
    return True


def _same_network(sock):
    """Whether this machine would still reach the server of `sock` from the
    same address. A phone that went from Wi-Fi to mobile data does not, and
    nothing tells its old connections. Connecting UDP sends nothing."""
    try:
        with socket.socket(sock.family, socket.SOCK_DGRAM) as probe:
            probe.connect(sock.getpeername())
            return probe.getsockname()[0] == sock.getsockname()[0]
    except OSError:  # no way to the server, or the connection is gone
        return False


def _take(key):
    """A kept connection that should still work, or None."""
    connection, since = _thread.kept.pop(key, (None, 0))
    if connection is None:
        return None
    if boot_seconds() - since < IDLE:
        poll = select.poll()
        poll.register(connection.sock, select.POLLIN)
        # Nothing was asked: what is there to read is the server's goodbye.
        if not poll.poll(0) and _same_network(connection.sock):
            return connection
    connection.close()
    return None


def _ask(connection, request, headers):
    try:
        try:
            connection.request(request.get_method(), request.selector, headers=headers)
        except OSError as error:  # as urllib does
            raise urllib.error.URLError(error) from error
        return connection.getresponse()
    except BaseException:
        connection.close()
        raise


def _closed_by_server(error):
    """Whether a request failed because its connection was no longer one.
    Not a timeout: the server may be slow, and has had its time."""
    cause = error.reason if isinstance(error, urllib.error.URLError) else error
    return not isinstance(cause, TimeoutError)


class _Handler(urllib.request.HTTPHandler, urllib.request.HTTPSHandler):
    """urllib's handlers, whose do_open() opens a connection for each
    request and has the server close it."""

    def do_open(self, http_class, req, **options):
        headers = {**req.headers, **req.unredirected_hdrs}
        headers = {name.title(): value for name, value in headers.items()}
        tunnel = req._tunnel_host  # the server, where `host` is the proxy
        for_proxy = {}
        if tunnel and "Proxy-Authorization" in headers:
            for_proxy["Proxy-Authorization"] = headers.pop("Proxy-Authorization")

        response = None
        key = (http_class, req.host, tunnel)
        connection = _take(key)
        if connection:
            connection.sock.settimeout(req.timeout)
            try:
                response = _ask(connection, req, headers)
            except (OSError, http.client.BadStatusLine) as error:
                if not _closed_by_server(error):
                    raise
        if response is None:
            connection = http_class(req.host, timeout=req.timeout, **options)
            connection.response_class = _Response
            if tunnel:
                connection.set_tunnel(tunnel, headers=for_proxy)
            response = _ask(connection, req, headers)
        response.connection, response.key = connection, key
        # What urllib's other handlers and HTTPError expect.
        response.url = req.get_full_url()
        response.msg = response.reason
        return response


@functools.cache
def _opener():
    return urllib.request.build_opener(_Handler)


def urlopen(request, timeout):
    """As urllib.request.urlopen(). Close the response, after keep() when
    its body was read to the end."""
    return _opener().open(request, timeout=timeout)
