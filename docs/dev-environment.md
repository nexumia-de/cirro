---
type: Playbook
title: Development environment
description: Network hosts, host packages, and how to run, test, screenshot and Flatpak-build Cirro.
tags: [development, network, cloud, testing]
generated: { by: claude-code/2.1.310, at: 2026-10-24T21:40:00Z }
---

# Required hosts

The app and its development need outbound HTTPS to:

| Host | Used for |
|---|---|
| `opendata.dwd.de` | RV radar composite, warnings, MOSMIX |
| `maps.dwd.de` | DWD GeoServer WMS (fallback radar, extra layers) |
| `www.dwd.de` | DWD product documentation |
| `api.brightsky.dev`, `brightsky.dev` | Bright Sky API and docs |
| `tile.openstreetmap.org` | Base map tiles |
| `nominatim.openstreetmap.org` | Place names and place search (M3); answered on 2026-10-26 |
| `operations.osmfoundation.org`, `osmfoundation.org` | Nominatim usage policy and OSM attribution guidelines (docs only); proxy `403` on 2026-10-26, no connection on 2026-11-22 |
| `nominatim.org` | Nominatim API documentation (docs only); proxy `403` on 2026-10-26 |
| `wiki.osmfoundation.org`, `www.openstreetmap.org` | OSM attribution guidelines and copyright page (docs only); proxy `403` on 2026-10-26 |
| `raw.githubusercontent.com` | Nominatim service switch `data/services.json` ([decision](decisions/service-switch.md)); answered on 2026-12-22 |
| `opendataapi.dmi.dk` | DMI radar API and downloads ([DMI decision](decisions/dmi-radar.md)); allowed and answering since 2026-11-22 |
| `www.dmi.dk` | DMI open data documentation and terms; answering since 2026-11-22 |
| `nexumia.de` | Only Flathub's linter (`appid-url-not-reachable`, excepted in CI); the cloud proxy refused it (`403`, 2026-10-25) |

Plus the toolkit's needs (Flathub, apt, GitHub). In a fresh container,
`flatpak-builder --user` needs a user remote first:
`flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo`.
In a cloud agent
environment the hosts above go under the environment's network access settings
(allowed domains). On 2026-10-24 the default policy first blocked all
DWD, Bright Sky and OSM hosts (proxy answered `403` to `CONNECT`); after
they were allowed, `opendata.dwd.de`, `maps.dwd.de`, `api.brightsky.dev`
and `tile.openstreetmap.org` answered normally (21:15 UTC). Building the
Flatpak also needs `download.gnome.org`, `github.com` (protobuf-c,
HDF5, and the git tag for the Flathub manifest) and
`files.pythonhosted.org` (numpy and h5py source archives, build tool
wheels; see [dependencies](dependencies.md)).

Checking for updates locally with flatpak-external-data-checker (see
[dependencies](dependencies.md)) also needs `pypi.org`,
`api.github.com` and, to pull the checker's container image,
`pkg-containers.githubusercontent.com`. On 2026-10-25 the cloud proxy
refused `pkg-containers.githubusercontent.com` (`403`), and
`api.github.com` answered `403` for repositories outside the session,
so the protobuf-c check only runs in CI; the checker ran from a source
checkout instead of the image.

# Working without the network

- Keep recorded sample data in `tests/data/` (one real
  `composite_rv_*.tar`, trimmed if large, plus WMS capabilities) once it
  has been downloaded, so parsing and rendering tests run offline.
- Never replace missing live data with invented sample files: tests
  must use real recorded responses.

# Host packages

On top of `../phosh-toolkit/setup.sh` (Ubuntu 24.04):

```sh
sudo apt-get install --no-install-recommends \
  python3-h5py python3-numpy python3-pytest gir1.2-shumate-1.0 \
  gir1.2-xdp-1.0 gir1.2-xdpgtk4-1.0 hdf5-tools python3-pyproj
```

`hdf5-tools` (`h5dump`) is only needed to inspect radar files;
`python3-pyproj` also lets a test compare the projection with PROJ.
`python3-gi` is built for `/usr/bin/python3.12`; if
`python3` is another version, call `python3.12` explicitly.

# Run, test, screenshot

Clone with `--recurse-submodules` (or run `git submodule update --init`):
`toolkit/` holds phosh-toolkit at the pinned tag ([dependencies](dependencies.md)).

```sh
PYTHONPATH=toolkit/lib python3.12 -m cirro   # from the source tree
../phosh-toolkit/scripts/screenshot.sh -o shot.png -e PYTHONPATH=$PWD/toolkit/lib -- python3.12 -m cirro
../phosh-toolkit/scripts/screenshot.sh -W 1000 -H 700 -o wide.png -e PYTHONPATH=$PWD/toolkit/lib -- python3.12 -m cirro
```

Before every push:

```sh
scripts/check.sh
```

It is the command CI's jobs `test` and `lint` call
([check command](../../phosh-toolkit/docs/check-command.md)): it installs
missing apt packages, checks out the submodule `toolkit/`, validates the
metadata, runs the tests, Ruff and the type check, and prints
`check: passed.` at the end. `scripts/check.sh test` and
`scripts/check.sh lint` run one job; arguments after `test` go to pytest:

```sh
scripts/check.sh test tests/test_places.py -k restore
```

- The Flatpak build, REUSE and the changelog check are not part of it.
- `lint` needs `python3-venv`, which it does not install; CI and the cloud
  hosts have it.
- It puts `toolkit/` back to the committed commit: after moving the
  submodule to another tag, `git add toolkit` first.
- The tests run through `toolkit/scripts/test-session.sh`: a session bus,
  a virtual display and an empty `XDG_RUNTIME_DIR` of their own, so the
  check can also run inside a desktop or Phosh session
  ([why](../../phosh-toolkit/docs/check-command.md#the-session-of-the-tests)).
- The tests keep their own config, cache, data and state directories:
  `tests/conftest.py` points `XDG_*_HOME` at a temporary directory when it
  is loaded, before `cirro` is imported, because the modules build their
  paths on import. The places, settings and caches of whoever runs them
  are neither read nor written (`tests/test_user_directories.py`).
- A test that waits for the main loop uses `tests/main_loop.py`:
  `run_until(condition)` fails when it times out, `run_for(seconds)` is
  for animations and layouts without a state to wait for, `run_pending()`
  does not wait.
- A test that something is freed uses `collect(condition)` from the same
  file and asserts the condition: it runs all that is ready in the main
  loop before each run of Python's cycle collector. One event per run was
  too few where the map loaded tiles (issue #207).
- Log records hold text only in the tests, no exception (issue #237):
  `tests/conftest.py` calls `log_records.keep_text_only()`
  (`tests/log_records.py`). pytest keeps the records until a test ends. A
  failed download answers in the main loop, so its exception refers to the
  frames of the test that runs the loop, and these to the dialog it
  closes: the dialog looked leaked. A test reads `caplog.text` or
  `record.getMessage()`; `record.args` and `record.exc_info` are empty.
- The suite must also pass
  [in the shipped runtime](#tests-in-the-shipped-runtime).
- No test reaches the network, whatever the order or selection (issue
  #208). `tests/conftest.py` calls `offline.block()` (`tests/offline.py`):
  a Python connection to another computer, or the lookup of its name,
  fails as without a network; servers a test starts on this computer work;
  proxy variables are removed; the map keeps its source's name and licence
  but has no tile server, because libshumate downloads through libsoup,
  which the block does not see. The shared application of the tests is
  made with warnings that never poll. A test that starts a process with
  a window or a download calls `offline.block()` in it. A test that needs
  an answer uses recorded data or a fake fetcher.
- To see every connection of the tests, also those of C libraries (only
  `127.0.0.1` may show; on 2027-01-01 the full suite had no other):

```sh
toolkit/scripts/test-session.sh strace -f -qq -e trace=connect -o /tmp/connect.txt /usr/bin/python3.12 -m pytest -q
grep AF_INET /tmp/connect.txt
```

Run from the source tree, the app adds `data/icons` to the icon theme
search path, because the icons are not installed. The folder is laid out
like the installed theme (`hicolor/scalable/apps`,
`hicolor/symbolic/apps`): GTK (4.14, 4.18) treats an icon lying directly in a
search path as a plain image even when its name ends in `-symbolic`, so
it keeps the file's dark fill instead of the text colour and is
invisible in dark style (issue #101; `tests/test_icons.py`). The lookup
test needs GdkPixbuf's SVG loader (`librsvg2-common`): without it GTK
finds no SVG icon at all, so the test is skipped; the CI test job
installs it so the test runs there. A new
symbolic icon goes into `hicolor/symbolic/apps` and gets an
`install_data` line in `meson.build`.

`CIRRO_DEBUG=1` logs downloads, place searches (never the query), render
timings, memory and CPU time
(see [radar architecture](radar-architecture.md), measurements). Frames
are cached in `~/.cache/cirro/frames` (in the Flatpak:
`~/.var/app/de.nexumia.Cirro/cache/cirro/frames`); delete it to test a
cold start. The flatpak build command below shares `/root/.cache` with
the sandbox, so host and sandbox runs share this cache in the dev
container.

Recorded places for screenshots: `CIRRO_DEMO_PLACES=tests/data/places-demo.json`
loads them read only and never looks names up; release.toml sets it for
the store screenshots. Without it, places are kept in
`~/.local/share/cirro/places.json` (in the Flatpak:
`~/.var/app/de.nexumia.Cirro/data/cirro/places.json`); delete it to
start without places.

The dev container has no location portal: "Show My Location" shows
"Location unavailable" there. To check the marker and the map
animation, call the `Location` object's `_on_updated()` with a fixed
position from a small driver script.

# Tests in the shipped runtime

CI's job `test` has Ubuntu's GTK 4.14, libadwaita 1.5 and Python 3.12;
users get GTK 4.24, libadwaita 1.10 and Python 3.14 from the GNOME 51
runtime. `.github/workflows/flatpak.yml` therefore sets
`runtime-tests: require` (issue #229): the jobs *Tests in the runtime
(x86_64)* and *(aarch64)* install the bundle the run just built and run
the suite in it, and a failure fails *Flatpak OK*, which the ruleset
requires. A test that needs something only the host has is skipped there
with the reason; a fault users see is fixed in the app.

The same run here, with the app installed (a bundle of a release or of
CI, or `flatpak-builder --user --install`; the stable one, not
`.Devel`). Code, tests and `phosh_toolkit` come from the checkout, the
bundled modules and the runtime from the installed app; arguments after
the app id go to pytest:

```sh
toolkit/scripts/test-in-runtime.sh de.nexumia.Cirro
```

How it works and what tests trip over:
[tests in the shipped runtime](../../phosh-toolkit/docs/runtime-tests.md).
The two tests that compare with PROJ are skipped there: the bundle has no
`pyproj`.

# Code quality

Ruff (lint and format) and mypy run with the exact versions of
`requirements-dev.txt` in a temporary venv (dev tools, not bundled;
Dependabot's `pip` entry updates them):

```sh
scripts/check.sh lint
```

To fix what it finds, install the same tools into a venv that stays:

```sh
python3 -m venv /tmp/lint && /tmp/lint/bin/pip install -r requirements-dev.txt
```

```sh
/tmp/lint/bin/ruff check --fix . && /tmp/lint/bin/ruff format .
```

```sh
PATH=/tmp/lint/bin:$PATH python3 build-aux/mypy_ratchet.py --update
```

The ratchet runs mypy (`check_untyped_defs`, settings in
`pyproject.toml`) and compares its errors, without line numbers, with
`build-aux/mypy-baseline.txt` (26 on 2026-11-22): a new error fails;
a fixed one also fails until `--update` shrinks the baseline, which is
committed with the fix. `--update` never adds errors. PyGObject has no
usable stubs here (`pygobject-stubs` builds PyGObject from source and
needs `girepository-2.0`), so `gi`, `numpy` and `h5py` are untyped
(`ignore_missing_imports`).

# Flatpak

```sh
flatpak-builder --user --install-deps-from=flathub --disable-rofiles-fuse \
  --force-clean --repo=repo build-dir de.nexumia.Cirro.yml
```

Inside the build directory without installing:

```sh
flatpak build build-dir python3 -c 'import gi; gi.require_version("Shumate", "1.0")'
```

Screenshot of the sandboxed app under Broadway: Broadway's socket lives
in `~/.cache` when `XDG_RUNTIME_DIR` is unset, so share it and pass the
display through:

```sh
../phosh-toolkit/scripts/screenshot.sh -o fp.png -- sh -c 'exec flatpak build \
  --share=ipc --filesystem=/root/.cache --env=XDG_RUNTIME_DIR=/root/.cache \
  --env=GDK_BACKEND=broadway --env=BROADWAY_DISPLAY="$BROADWAY_DISPLAY" \
  build-dir cirro'
```

Two things fail only in the cloud dev container, not on a device:

- **HTTPS from Python**: the agent proxy's CA is not in the runtime's
  trust store (`/etc/pki/tls/cert.pem`), so downloads fail with
  `CERTIFICATE_VERIFY_FAILED`. Add
  `--filesystem=/root/.ccr:ro --env=SSL_CERT_FILE=/root/.ccr/ca-bundle.crt`
  to `flatpak build`. With that, fetch → decode → reproject → colour
  takes 2.5 s in the sandbox (2026-10-24).
- **Map tiles**: GTK decodes the PNG tiles with glycin, which starts its
  loaders through `flatpak-spawn --sandbox`; under `flatpak build` in the
  container there is no Flatpak portal, so every tile fails with "Loader
  process exited early" and the map stays blank. Check tiles with the
  host run (`python3.12 -m cirro`) instead.

# Store screenshots

In demo mode (`CIRRO_DEMO_DATA`) the window starts maximized, as on
Phosh. Maximizing it later by a double-click on the header bar crashed
`gtk4-broadwayd` with `decode_nodes: assertion failed: (node != NULL)`
in 6 of 6 runs at 1000×700, both with Ubuntu's broadwayd and with the
one from `org.gnome.Platform//51` (GTK 4.24); with the maximized start,
12 of 12 shots passed (2026-10-27). Cause and limits: the toolkit's
[screenshot testing](../../phosh-toolkit/docs/screenshot-testing.md).
`flatpak run` needs a system bus in the dev container: `mkdir -p
/run/dbus && dbus-daemon --system --fork`.

After installing the Flatpak (`flatpak-builder --user --install …`, or
`--repo=repo` and `flatpak install --user` from it), take every shot
`release.toml` declares, as CI does:

```sh
python3 ../phosh-toolkit/scripts/release.py screenshots --out shots -- flatpak run de.nexumia.Cirro
```

Single states: `CIRRO_DEMO_DATA=$PWD/tests/data/demo` selects the
recorded radar data, `-a` activates an action:

```sh
../phosh-toolkit/scripts/screenshot.sh -s 2 -c dark -a 'app.step-time(12)' \
  -e CIRRO_DEMO_DATA=$PWD/tests/data/demo -F tests/data/demo \
  -o shot.png -- flatpak run de.nexumia.Cirro
```

In the cloud dev container `flatpak run` needs a system bus first
(`mkdir -p /run/dbus && dbus-daemon --system --fork`) and
`/run/user/$UID` (`mkdir -m 700 -p /run/user/$UID`). Map tiles load in
`flatpak run` (unlike `flatpak build` above); the demo data needs no
network (2026-10-25).

`--share=network` in the manifest is needed for radar data and map
tiles; no other permission beyond the toolkit defaults is used yet.
