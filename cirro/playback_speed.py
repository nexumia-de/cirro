"""The playback speed the user chose, kept in settings.ini
(`[playback] speed=`). No GTK."""

from cirro.settings_file import SETTINGS, load_double, save_double

# Playback speeds offered in the preferences: (label, factor).
SPEEDS = (("Slow", 0.5), ("Normal", 1.0), ("Fast", 2.0))


def load_speed(path=SETTINGS):
    speed = load_double("playback", "speed", 1.0, path)
    return speed if speed in (factor for _, factor in SPEEDS) else 1.0


def save_speed(speed, path=SETTINGS):
    save_double("playback", "speed", speed, path)
