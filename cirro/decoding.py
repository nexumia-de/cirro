"""Lets the process end while worker threads decode radar frames (issue
#155).

Radar members are read with h5py in daemon threads, which Python freezes
when it exits. One frozen inside h5py keeps h5py's global lock, and
h5py's own exit handler then waits for that lock for ever. So every
function that uses h5py is `guarded`, and stop() runs before h5py's
handler: it lets the running calls finish and allows no new ones.
"""

import functools
import logging
import threading
import traceback

log = logging.getLogger(__name__)

# Seconds stop() waits at most. One call takes 12–55 ms, the first one
# also imports h5py.
TIMEOUT = 5

_cond = threading.Condition()
_running = 0
_stopped = False


def guarded(function):
    """Decorator for a function that opens, reads and closes HDF5 data.
    It has to return plain values: freeing an h5py object takes h5py's
    lock too, so none may outlive the call."""

    @functools.wraps(function)
    def call(*args, **kwargs):
        global _running
        with _cond:
            if _stopped:
                # Ends the worker thread silently. Not an Exception: the
                # frame cache deletes files that raise one.
                raise SystemExit
            _running += 1
        try:
            return function(*args, **kwargs)
        except Exception as error:
            # The traceback would keep the function's h5py objects.
            traceback.clear_frames(error.__traceback__)
            raise
        finally:
            with _cond:
                _running -= 1
                _cond.notify_all()

    return call


def stop():
    """Refuse new calls and wait for the running ones. For the end of the
    process: there is no way back."""
    global _stopped
    with _cond:
        _stopped = True
        if not _cond.wait_for(lambda: not _running, TIMEOUT):
            log.warning("a radar frame is still being decoded at exit")
