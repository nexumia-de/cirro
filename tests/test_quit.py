"""The process ends when Python exits while worker threads decode radar
frames (issue #155). Each case runs in a process of its own: a hang or a
crash at exit shows only there."""

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCAN = ROOT / "tests/data/demo/composite_rv_20261024_1840.tar"
# Far more than a start and a quit need, far less than for ever.
TIMEOUT = 15

START = f"""
import tarfile, threading, time
from cirro import radar

with tarfile.open({str(SCAN)!r}) as tar:
    data = tar.extractfile(tar.next()).read()
decoded = threading.Semaphore(0)

def work(read):
    while True:
        try:
            read()
        except Exception:
            pass
        decoded.release()
"""


def run(code, **env):
    parts = [str(ROOT), str(ROOT / "toolkit/lib"), os.environ.get("PYTHONPATH")]
    path = os.pathsep.join(filter(None, parts))
    return subprocess.run(
        [sys.executable, "-c", START + textwrap.dedent(code)],
        env={**os.environ, "PYTHONPATH": path, **env},
        capture_output=True,
        text=True,
        timeout=TIMEOUT,
    )


@pytest.mark.parametrize(
    "read",
    [
        "radar.decode(data)",
        "radar.peek(data)",
        "radar.sample(data, 51.0, 7.0)",
        "radar.sample_points(data, [(51.0, 7.0), (52.5, 13.4)])",
        # A broken file: the error keeps the HDF5 objects a little longer.
        "radar.decode(data[:-1000])",
    ],
)
def test_the_process_ends_while_threads_decode(read):
    done = run(f"""
        for _ in range(3):
            threading.Thread(target=work, args=(lambda: {read},), daemon=True).start()
        for _ in range(6):
            decoded.acquire()
        print("quit", flush=True)
    """)
    assert done.returncode == 0, done.stderr[-2000:]
    assert done.stdout == "quit\n"


def test_quitting_stops_the_workers_without_an_error():
    """A worker that asks for a frame after the quit ends silently: an
    ordinary exception would be logged, and FrameStore.load_cache() would
    delete the cached file it was reading."""
    done = run("""
        from cirro import decoding

        thread = threading.Thread(target=work, args=(lambda: radar.peek(data),), daemon=True)
        thread.start()
        decoded.acquire()
        decoding.stop()
        thread.join(10)
        print("alive" if thread.is_alive() else "ended")
    """)
    assert (done.returncode, done.stdout, done.stderr) == (0, "ended\n", "")


def test_quitting_does_not_wait_for_ever_for_a_stuck_worker():
    done = run("""
        from cirro import decoding

        decoding.TIMEOUT = 0.2
        started = threading.Event()

        @decoding.guarded
        def stuck():
            started.set()
            time.sleep(3600)

        threading.Thread(target=stuck, daemon=True).start()
        started.wait()
        print("quit")
    """)
    assert (done.returncode, done.stdout) == (0, "quit\n")


@pytest.mark.parametrize("how", ["window.close()", "app.activate_action('quit')"])
def test_the_app_ends_without_an_error(how, tmp_path):
    """Its last window is freed before Python shuts down (issue #174)."""
    pytest.importorskip("gi")
    done = run(
        f"""
        from tests import offline

        offline.block()  # the real window shows a map
        from cirro import main
        from gi.repository import Gio, GLib

        def leave():
            app = Gio.Application.get_default()
            window = app.props.active_window
            if window is None or not window.get_mapped():
                return True
            {how}
            return False

        GLib.timeout_add(100, leave)
        print("status", main.main(["cirro"]))
    """,
        CIRRO_DEMO_DATA=str(tmp_path / "no-radar"),
        **{f"XDG_{name}_HOME": str(tmp_path) for name in ("CACHE", "CONFIG", "DATA", "STATE")},
    )
    assert (done.returncode, done.stdout) == (0, "status 0\n"), done.stderr[-2000:]
    assert "excepthook" not in done.stderr
    assert "Traceback" not in done.stderr
