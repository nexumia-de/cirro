---
type: Reference
title: Bundled dependencies
description: Every module the Flatpak bundles, with pinned version, licence, bundled sub-libraries and how updates are found.
tags: [dependencies, licensing, flatpak]
generated: { by: claude-code/2.1.310, at: 2027-01-01T15:30:00Z }
sources:
  - id: protobuf-c
    resource: https://github.com/protobuf-c/protobuf-c/releases/download/v1.5.2/protobuf-c-1.5.2.tar.gz
    title: protobuf-c 1.5.2 tarball (LICENSE)
  - id: libshumate
    resource: https://download.gnome.org/sources/libshumate/1.7/libshumate-1.7.1.tar.xz
    title: libshumate 1.7.1 tarball (COPYING, meson.build)
  - id: numpy
    resource: https://pypi.org/project/numpy/2.5.5/
    title: numpy 2.5.5 source archive (pyproject.toml license, LICENSE.txt and the vendored licences it lists)
  - id: h5py
    resource: https://pypi.org/project/h5py/3.16.0/
    title: h5py 3.16.0 source archive (LICENSE, licenses/)
  - id: hdf5
    resource: https://github.com/HDFGroup/hdf5/releases/tag/2.3.0
    title: HDF5 2.3.0 source archive (LICENSE)
  - id: build-tools
    resource: https://pypi.org/
    title: PyPI metadata of meson-python 0.22.1, pyproject-metadata 0.12.1, pkgconfig 1.6.0
  - id: dependabot
    resource: https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference
    title: Dependabot options reference, cooldown (read 2027-01-01)
---

# Rules

The shared rules are in
[../../phosh-toolkit/docs/licensing.md](../../phosh-toolkit/docs/licensing.md)
and
[../../phosh-toolkit/docs/dependency-updates.md](../../phosh-toolkit/docs/dependency-updates.md).
CI fails if a module of `de.nexumia.Cirro.yml` is missing here or
installs no licence files.

Cirro is `AGPL-3.0-or-later`. Every licence below allows redistribution
in a bundle with it. The GNOME runtime (GTK, libadwaita, libsoup,
json-glib, libportal, Python) is not bundled; Flathub distributes it under its own
terms.

# Modules

Checked against the pinned files on 2026-10-25, numpy and HDF5 on
2026-12-23 (checksums match the manifest). Everything compiled is built
from its source archive, as Flathub requires for bundled dependencies
(phosh-toolkit [Flathub readiness](../../phosh-toolkit/docs/flathub.md)).

| Module | Version | Licence | Bundled inside | Update check |
|--------|---------|---------|----------------|--------------|
| `protobuf-c` | 1.5.2 | BSD-2-Clause[^protobuf-c] | – (from `toolkit/flatpak/libshumate.yml`) | in phosh-toolkit |
| `libshumate` | 1.7.1 | LGPL-2.1-or-later[^libshumate] | – (from `toolkit/flatpak/libshumate.yml`) | in phosh-toolkit |
| `phosh-toolkit` | v0.33.0 (6d8db82) | GPL-3.0-or-later | – (`lib/phosh_toolkit/*.py`; Cirro uses `closing`, `location`, `feedback`, `geocode`, `http`, `place_search`, `release_notes`, `services`, `style`, `whats_new` and `widgets`) | git tags |
| `python3-build-tools` | meson-python 0.22.1, pyproject-metadata 0.12.1, pkgconfig 1.6.0 | MIT; MIT; MIT[^build-tools] | – (build only: pure-Python wheels, removed by `cleanup`, only the licence texts ship; Cython and packaging come from the GNOME SDK) | PyPI, one per wheel |
| `python3-numpy` | 2.5.5 | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0[^numpy] | – (built without BLAS/LAPACK) | PyPI sdist |
| `hdf5` | 2.3.0 | BSD-3-Clause[^hdf5] | – (zlib from the runtime; no szip) | GitHub releases (JSON checker) |
| `python3-h5py` | 3.16.0 | BSD-3-Clause[^h5py] | – (links the `hdf5` module) | PyPI sdist |

# Shared modules from phosh-toolkit

Since issue #49, `libshumate` with `protobuf-c` comes from the toolkit's
`flatpak/libshumate.yml` through the git submodule `toolkit/`, and the
own location from `phosh_toolkit.location.Location` (200 m distance,
set in `cirro/window/__init__.py`); `cirro/location.py` is gone. Since issue #139
the place search, geocoder and service switch come from it as well
(`cirro/nominatim.py`, [places](places.md)). The submodule, the
`phosh-toolkit` module and the three reusable workflows in
`.github/workflows/` (`@<commit> # <tag>`) pin the same tag, **v0.33.0**
(commit 6d8db82); move all five places together in one pull request, and
`python3 ../phosh-toolkit/scripts/check_pins.py --strict de.nexumia.Cirro.yml`
finds one that was left behind. Never pin a tag before v0.33.0: older
ones do not have the workflow input `runtime-tests`
([tests in the runtime](dev-environment.md#tests-in-the-shipped-runtime)),
and GitHub refuses a workflow with an unknown input.

Two bots propose a new tag, each only for its part: the update check for
the module, Dependabot for the workflows. Dependabot runs weekly and by
default leaves out releases younger than three days[^dependabot]. On
2026-12-27 it skipped v0.27.0 for that reason (two days old), so the
workflows were six tags behind on 2027-01-01 (issue #217).
`.github/dependabot.yml` therefore excludes the toolkit from that
waiting time; it stays for every other action. The workflows can still
be up to a week behind: for a fix that is needed sooner, move the pins by
hand.

The versions of the shared Flatpak modules are updated in phosh-toolkit,
not here. Tests and source-tree runs find the package at `toolkit/lib`
(`pyproject.toml`, `PYTHONPATH`).

# Licence texts in the bundle

All under `/app/share/licenses/de.nexumia.Cirro/<module>/`:

- `protobuf-c/LICENSE`, `libshumate/COPYING`, `hdf5/LICENSE`: installed
  by `post-install`.
- `python3-numpy/`, `python3-h5py/`: the `dist-info/licenses/` trees pip
  writes from the source archives, including the vendored code's texts.
- `python3-build-tools/<package>/`: the licence files of the build tools.

# Source availability

libshumate is LGPL. CI publishes the source bundle
`de.nexumia.Cirro.Sources` next to every app bundle; it contains every
source archive the build used.

# Build time and the runtime's Python

numpy, HDF5 and h5py compile in the Flatpak build; CI caches the result
per resolved manifest (with the included module files, such as
`toolkit/flatpak/libshumate.yml`), so only changes there pay for it. The source
archives do not depend on the runtime's Python version.

[^protobuf-c]: protobuf-c 1.5.2 tarball (LICENSE)
[^libshumate]: libshumate 1.7.1 tarball (COPYING, meson.build)
[^numpy]: numpy 2.5.5 source archive
[^h5py]: h5py 3.16.0 source archive
[^hdf5]: HDF5 2.3.0 source archive (LICENSE)
[^build-tools]: PyPI metadata of the build tools
[^dependabot]: Dependabot options reference, `cooldown`, and the log of the Dependabot run of 2026-12-27
