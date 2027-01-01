"""A request in a worker thread that waits, to show what it holds."""

import gc
import threading

from tests.main_loop import run_pending


class BlockedRequest:
    """Stands in for a function that asks the server: it waits until the
    `with` block ends or `go_on` is set, then it fails."""

    def __init__(self):
        self.started, self.go_on = threading.Event(), threading.Event()

    def __call__(self, *_args):
        self.started.set()
        self.go_on.wait(10)
        raise OSError("offline")

    def __enter__(self):
        return self

    def __exit__(self, *_error):
        self.go_on.set()


def check_freed(make, request):
    """What `make()` returns goes once closed, while its request still runs."""
    alive = {"it"}
    made = make()
    assert request.started.wait(5)
    made.weak_ref(alive.discard, "it")
    made.close()
    del made
    gc.collect()
    run_pending()
    held = bool(alive)
    request.go_on.set()
    assert not held
