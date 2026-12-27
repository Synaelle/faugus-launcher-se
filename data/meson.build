install_data(
  'io.github.Synaelle.synaelle-launcher.metainfo.xml',
  install_dir: get_option('datadir') / 'metainfo',
)

icon_name = 'io.github.Synaelle.synaelle-launcher'

faugus_launcher_out = 'io.github.Synaelle.synaelle-launcher.desktop'
faugus_shortcut_out = 'io.github.Synaelle.synaelle-launcher.shortcut.desktop'

faugus_launcher_desktop = configure_file(
  input: 'io.github.Synaelle.synaelle-launcher.desktop.in',
  output: faugus_launcher_out,
  configuration: {
    'ICON': icon_name,
    'EXEC': 'synaelle-launcher',
  }
)

faugus_shortcut_desktop = configure_file(
  input: 'io.github.Synaelle.synaelle-launcher.shortcut.desktop.in',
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
