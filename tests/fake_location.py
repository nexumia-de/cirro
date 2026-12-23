"""A stand-in for the location portal in tests of the real window."""

from gi.repository import GObject


class FakeLocation(GObject.Object):
    """Stands in for phosh_toolkit's Location; `error` fails at once."""

    __gsignals__ = {
        "changed": (GObject.SignalFlags.RUN_FIRST, None, (float, float, float)),
        "failed": (GObject.SignalFlags.RUN_FIRST, None, (str,)),
    }
    error = None

    def __init__(self, distance_m):
        super().__init__()
        self.starts = 0

    def start(self, window):
        self.starts += 1
        if self.error:
            self.emit("failed", self.error)

    def stop(self):
        pass
