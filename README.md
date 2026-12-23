# Weather Radar (Cirro)

*Weather Radar* is the name you see in the app grid; the code name
*Cirro* is used for the repository, app id and package. It is named
after cirrus clouds (*cirro-* as in cirrostratus), the high
clouds that often announce rain a day ahead. Formerly *Wetterblick*.

Adaptive GTK4/libadwaita weather app for [Phosh](https://phosh.mobi/)
phones, modelled on the feature set of DWD's WarnWetter app. Focus: the
**rain radar with a 2-hour forecast** (DWD RADVOR nowcast) on a map,
animated from the past hour to +2 h.

Status: milestone M3. The animated radar from −60 min to +2 h is
released (0.2.0). Next: a 2-hour rain forecast for the own location,
saved places as pins, or a searched town. See the
[milestones](https://github.com/nexumia-de/cirro/milestones) and
[docs/roadmap.md](docs/roadmap.md).

Cirro is an independent project and not affiliated with the
Deutscher Wetterdienst (DWD). Weather data: DWD open data. Map data:
© OpenStreetMap contributors.

## Install

On the phone, open <https://flatpak.nexumia.de/> and tap
Cirro; GNOME Software installs it and keeps it updated. Cirro is
updated with every release (tag `v<version>`); *Weather Radar (Nightly)*, which
installs next to it, with every push to `main`. See
[docs/release-channels.md](docs/release-channels.md).

## Support

Cirro is free for everyone. If you want to support its development
and more free apps, you can do so on
[Liberapay](https://liberapay.com/suitably). What the money pays for
and which fees each platform takes:
[support](https://github.com/nexumia-de/phosh-toolkit/blob/main/docs/support.md).

## Development

This repository uses
[phosh-toolkit](https://github.com/nexumia-de/phosh-toolkit), checked out
next to it:

```
workspace/
  phosh-toolkit/
  cirro/
```

```sh
[ -d phosh-toolkit ] || git clone https://github.com/nexumia-de/phosh-toolkit.git
bash phosh-toolkit/setup.sh
```

Run from the source tree with `python3 -m cirro`. Before every push, run
the tests and lint as CI does:

```sh
scripts/check.sh
```

Details, including the Flatpak build:
[docs/dev-environment.md](docs/dev-environment.md).

Agent rules: [AGENTS.md](AGENTS.md). Knowledge bundle:
[docs/index.md](docs/index.md).

## License

GNU Affero General Public License v3.0 or later
(`AGPL-3.0-or-later`), see [LICENSE](LICENSE). Anyone who distributes
the app or a modified version, or offers it over a network, must
publish the complete source under the same license. Why:
[license decision](docs/decisions/license.md).

Contributions are accepted only under the terms in
[CONTRIBUTING.md](CONTRIBUTING.md).
