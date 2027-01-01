"""The timing of the radar's playback, in pure functions: how far the
playhead moves with a tick of the frame clock, what it waits for and
which two frames are blended (docs/radar-architecture.md, smooth
playback). No GTK."""

import math
import os

# Seconds per 5-min step at normal speed, and the pause at the end (in
# steps) before playback loops.
STEP_SECONDS = 0.4
END_PAUSE_FRAMES = 3
# Playback redraws the radar at most this often. 30 per second looks
# smooth for a crossfade and halves the drawing work of a 60 Hz display.
FPS = 30
# With GTK's software renderer (cairo: no usable GPU) every crossfade is
# blended by the CPU, so update less often (docs/radar-architecture.md,
# measurements).
SOFTWARE_FPS = 10


def fps_override(environ=os.environ):
    """`CIRRO_FPS=<n>` (1–60) sets the update rate for measurements on
    the phone (issue #33); None without a valid value."""
    try:
        value = int(environ.get("CIRRO_FPS", ""))
    except ValueError:
        return None
    return value if 1 <= value <= 60 else None


# A longer gap between two frame clock ticks (a stall, a hidden window)
# does not make the playhead jump.
MAX_TICK_SECONDS = 0.1


def advance(position, frames, count, ready, hold=END_PAUSE_FRAMES):
    """The playhead `frames` (fractional) later on a timeline of `count`
    frames. Past the last frame it holds that frame for `hold` steps, then
    loops to 0. It does not move into a frame that `ready(index)` says is
    not rendered yet: it waits on the frame before it instead."""
    last = count - 1
    target = position + frames
    if target >= last + hold:
        return 0.0
    # Showing a position between i and i + 1 needs frame i + 1.
    for i in range(math.floor(position) + 1, min(math.floor(target) + 1, last) + 1):
        if not ready(i):
            return max(position, float(i - 1))
    return target


def blend(position, count):
    """(index, fraction) to draw for a playhead: frame `index` crossfaded
    into the next one by `fraction` (0 shows `index` alone)."""
    last = count - 1
    index = min(math.floor(position), last)
    return index, (position - index if index < last else 0.0)


def due(elapsed_us, fps=FPS):
    """Whether a frame clock tick `elapsed_us` µs after the last update
    should update again. The 20 % tolerance absorbs tick jitter, so a
    60 Hz clock updates on every second tick, a 120 Hz one on every
    fourth."""
    return elapsed_us >= 0.8e6 / fps


def step_frames(seconds, speed):
    """Frames the playhead moves in `seconds` of frame clock time."""
    return min(seconds, MAX_TICK_SECONDS) * speed / STEP_SECONDS
