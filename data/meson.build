install_data(
  'io.github.Synaelle.faugus-launcher-se.metainfo.xml',
  install_dir: get_option('datadir') / 'metainfo',
)

icon_name = 'io.github.Synaelle.faugus-launcher-se'

faugus_launcher_out = 'io.github.Synaelle.faugus-launcher-se.desktop'
faugus_shortcut_out = 'io.github.Synaelle.faugus-launcher-se.shortcut.desktop'

faugus_launcher_desktop = configure_file(
  input: 'io.github.Synaelle.faugus-launcher-se.desktop.in',
  output: faugus_launcher_out,
  configuration: {
    'ICON': icon_name,
    'EXEC': 'faugus-launcher-se',
  }
)

faugus_shortcut_desktop = configure_file(
  input: 'io.github.Synaelle.faugus-launcher-se.shortcut.desktop.in',
  output: faugus_shortcut_out,
  configuration: {
    'ICON': icon_name,
  }
)

install_data(
  faugus_launcher_desktop,
  faugus_shortcut_desktop,
  install_dir: get_option('datadir') / 'applications'
)
