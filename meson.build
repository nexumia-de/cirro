project('cirro',
  version: '0.9.2',
  meson_version: '>= 1.0',
  license: 'AGPL-3.0-or-later',
)

base_id = 'de.nexumia.Cirro'
# Nightly app next to the stable one (docs/release-channels.md).
nightly = get_option('profile') == 'development'
app_id = nightly ? base_id + '.Devel' : base_id

python = import('python').find_installation('python3')
pythondir = python.get_install_dir()

python.install_sources(
  'cirro/__init__.py',
  'cirro/__main__.py',
  'cirro/about.py',
  'cirro/add_place_bar.py',
  'cirro/attribution.py',
  'cirro/back_to_now.py',
  'cirro/banner_box.py',
  'cirro/colors.py',
  'cirro/connections.py',
  'cirro/data_saver.py',
  'cirro/decoding.py',
  'cirro/dmi.py',
  'cirro/dmi_source.py',
  'cirro/dwd.py',
  'cirro/fetch.py',
  'cirro/forward_swipe.py',
  'cirro/frames.py',
  'cirro/legend.py',
  'cirro/locating.py',
  'cirro/main.py',
  'cirro/map_area.py',
  'cirro/map_buttons.py',
  'cirro/map_press.py',
  'cirro/namer.py',
  'cirro/nominatim.py',
  'cirro/nowcast.py',
  'cirro/nowcast_view.py',
  'cirro/pins.py',
  'cirro/places.py',
  'cirro/place_details.py',
  'cirro/place_zoom.py',
  'cirro/places_rain.py',
  'cirro/places_view.py',
  'cirro/playback.py',
  'cirro/playback_speed.py',
  'cirro/polling.py',
  'cirro/preferences.py',
  'cirro/projection.py',
  'cirro/provider.py',
  'cirro/radar.py',
  'cirro/radar_frame.py',
  'cirro/radar_layer.py',
  'cirro/radar_source.py',
  'cirro/radar_status.py',
  'cirro/renderer.py',
  'cirro/sampling.py',
  'cirro/set_aside.py',
  'cirro/settings_file.py',
  'cirro/side_panel.py',
  'cirro/source.py',
  'cirro/source_base.py',
  'cirro/source_switch.py',
  'cirro/sun.py',
  'cirro/time_axis.py',
  'cirro/time_text.py',
  'cirro/timebar.py',
  'cirro/toasts.py',
  'cirro/wind_watch.py',
  'cirro/wind.py',
  subdir: 'cirro',
)
python.install_sources(
  'cirro/geoserver/__init__.py',
  'cirro/geoserver/demo.py',
  'cirro/geoserver/timeaxis.py',
  'cirro/geoserver/wfs.py',
  'cirro/geoserver/wms.py',
  subdir: 'cirro/geoserver',
)
python.install_sources(
  'cirro/layers/__init__.py',
  'cirro/layers/answers.py',
  'cirro/layers/base_legend.py',
  'cirro/layers/cache.py',
  'cirro/layers/catalogue.py',
  'cirro/layers/control.py',
  'cirro/layers/geometry.py',
  'cirro/layers/info.py',
  'cirro/layers/legend.py',
  'cirro/layers/legend_data.py',
  'cirro/layers/manager.py',
  'cirro/layers/map_area.py',
  'cirro/layers/memory.py',
  'cirro/layers/overlay_notes.py',
  'cirro/layers/overlay_row.py',
  'cirro/layers/picker.py',
  'cirro/layers/retries.py',
  'cirro/layers/settings.py',
  'cirro/layers/shown_now.py',
  'cirro/layers/station_layer.py',
  'cirro/layers/station_view.py',
  'cirro/layers/tap_values.py',
  'cirro/layers/value_kinds.py',
  'cirro/layers/variant_row.py',
  'cirro/layers/view.py',
  subdir: 'cirro/layers',
)
python.install_sources(
  'cirro/window/__init__.py',
  'cirro/window/actions.py',
  'cirro/window/breakpoints.py',
  'cirro/window/own_location.py',
  'cirro/window/own_state.py',
  'cirro/window/place_actions.py',
  'cirro/window/place_panel.py',
  'cirro/window/place_pick.py',
  'cirro/window/place_selection.py',
  'cirro/window/radar_view.py',
  'cirro/window/timeline.py',
  'cirro/window/widgets.py',
  subdir: 'cirro/window',
)
python.install_sources(
  'cirro/notify/__init__.py',
  'cirro/notify/alerts.py',
  'cirro/notify/background.py',
  'cirro/notify/rain.py',
  'cirro/notify/watcher.py',
  subdir: 'cirro/notify',
)
python.install_sources(
  'cirro/warnings/__init__.py',
  'cirro/warnings/cap.py',
  'cirro/warnings/source.py',
  'cirro/warnings/text.py',
  'cirro/warnings/view.py',
  subdir: 'cirro/warnings',
)
# Loaded next to the Python files, also from the source tree.
install_data('cirro/style.css', install_dir: pythondir / 'cirro')

conf = configuration_data()
conf.set('PYTHON', python.full_path())
conf.set('PYTHONDIR', get_option('prefix') / pythondir)
configure_file(
  input: 'data/cirro.in',
  output: 'cirro',
  configuration: conf,
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'rwxr-xr-x',
)

config = configuration_data()
config.set('APP_ID', app_id)
config.set('BUILD_LABEL', get_option('build_label'))
configure_file(
  input: 'cirro/config.py.in',
  output: 'config.py',
  configuration: config,
  install: true,
  install_dir: pythondir / 'cirro',
)

if nightly
  variant = [python, files('build-aux/nightly.py'), '@INPUT@', '@OUTPUT@', app_id]
  desktop = configure_file(input: 'data' / base_id + '.desktop',
    output: app_id + '.desktop', command: variant)
  metainfo = configure_file(input: 'data' / base_id + '.metainfo.xml',
    output: app_id + '.metainfo.xml', command: variant)
else
  desktop = files('data' / base_id + '.desktop')
  metainfo = files('data' / base_id + '.metainfo.xml')
endif
install_data(desktop, install_dir: get_option('datadir') / 'applications')
install_data(metainfo, install_dir: get_option('datadir') / 'metainfo')
install_data('data/icons/hicolor/scalable/apps' / base_id + '.svg',
  install_dir: get_option('datadir') / 'icons/hicolor/scalable/apps',
  rename: app_id + '.svg')
install_data('data/icons/hicolor/symbolic/apps' / base_id + '-layers-symbolic.svg',
  install_dir: get_option('datadir') / 'icons/hicolor/symbolic/apps')

desktop_file_validate = find_program('desktop-file-validate', required: false)
if desktop_file_validate.found()
  test('validate-desktop', desktop_file_validate, args: [desktop])
endif
appstreamcli = find_program('appstreamcli', required: false)
if appstreamcli.found()
  test('validate-metainfo', appstreamcli,
    args: ['validate', '--no-net', metainfo])
endif
