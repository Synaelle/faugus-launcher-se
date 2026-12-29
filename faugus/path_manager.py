#!/usr/bin/python3

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

IS_FLATPAK = 'FLATPAK_ID' in os.environ or os.path.exists('/.flatpak-info')
APPIMAGE_PATH = os.environ.get('APPIMAGE')
APP_ID = 'io.github.Synaelle.faugus-launcher-se'
TRAY_BUS_NAME = f'{APP_ID}.Tray'

if IS_FLATPAK:
    os.environ.setdefault('AURELIA_DAEMON_SOCKET', os.path.join(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'), 'app', APP_ID, 'aurelia.sock'))
    os.environ.setdefault('AURELIA_NO_SPAWN', '1')

TRAY_OBJECT_PATH = '/io/github/Synaelle/faugus_launcher_se/Tray'
TRAY_INTERFACE = 'io.github.Synaelle.Tray'

FAUGUS_SOURCE_ROOT = str(Path(__file__).resolve().parent.parent)


def subprocess_env():
    env = os.environ.copy()
    existing = env.get('PYTHONPATH', '')
    env['PYTHONPATH'] = FAUGUS_SOURCE_ROOT + (os.pathsep + existing if existing else '')
    return env




class PathManager:
    @staticmethod
    def user_home(*relative_paths):
        if IS_FLATPAK:
            home_dir = Path(os.getenv('HOST_HOME', Path.home()))
        else:
            home_dir = Path(os.getenv('HOME', Path.home()))
        return str(home_dir.joinpath(*relative_paths))

    @staticmethod
    def system_data(*relative_paths):
        xdg_data_dirs = os.getenv('XDG_DATA_DIRS', '/usr/local/share:/usr/share').split(':')
        for data_dir in xdg_data_dirs:
            path = Path(data_dir).joinpath(*relative_paths)
            if path.exists():
                return str(path)
        return str(Path(xdg_data_dirs[0]).joinpath(*relative_paths))

    @staticmethod
    def user_data(*relative_paths):
        xdg_data_home = Path(os.getenv('XDG_DATA_HOME', Path.home() / '.local/share'))
        return str(xdg_data_home.joinpath(*relative_paths))

    @staticmethod
    def user_config(*relative_paths):
        xdg_config_home = Path(os.getenv('XDG_CONFIG_HOME', Path.home() / '.config'))
        return str(xdg_config_home.joinpath(*relative_paths))

    @staticmethod
    def user_state(*relative_paths):
        xdg_state_home = Path(os.getenv('XDG_STATE_HOME', Path.home() / '.local/state'))
        return str(xdg_state_home.joinpath(*relative_paths))

    @staticmethod
    def find_binary(binary_name):
        paths = os.getenv('PATH', '').split(':')
        for path in paths:
            binary_path = Path(path) / binary_name
            if binary_path.exists():
                return str(binary_path)
        return ""

    @staticmethod
    def get_asset(filename):
        source_path = os.path.join(FAUGUS_SOURCE_ROOT, 'assets', filename)
        if os.path.exists(source_path):
            return source_path
        # the meson project keeps the Faugus name: it sits beside the version line,
        # and renaming it made every Faugus release a merge conflict
        return PathManager.system_data('faugus-launcher', filename)

    @staticmethod
    def get_icon(icon_name):
        icon_paths = [
            os.path.join(FAUGUS_SOURCE_ROOT, 'assets', icon_name),
            PathManager.user_data('icons', icon_name),
            PathManager.system_data('icons/hicolor/scalable/actions', icon_name),
            PathManager.system_data('icons/hicolor/scalable/apps', icon_name),
            PathManager.system_data('icons', icon_name)
        ]
        for path in icon_paths:
            if Path(path).exists():
                return path
        return icon_paths[-1]

    @staticmethod
    def get_compatibilitytools():
        base_dir = Path(os.getenv('HOST_XDG_DATA_HOME', Path.home() / '.local' / 'share'))
        native_steam = base_dir / 'Steam'
        flatpak_steam = Path(PathManager.user_home('.var/app/com.valvesoftware.Steam/.local/share/Steam'))
        if not native_steam.is_dir() and flatpak_steam.is_dir():
            return str(flatpak_steam / 'compatibilitytools.d')
        return str(native_steam / 'compatibilitytools.d')

    @staticmethod
    def get_compatibilitytools_dirs():
        base_dir = Path(os.getenv('HOST_XDG_DATA_HOME', Path.home() / '.local' / 'share'))
        native_steam = base_dir / 'Steam' / 'compatibilitytools.d'
        flatpak_steam = Path(
            PathManager.user_home('.var/app/com.valvesoftware.Steam/.local/share/Steam')
        ) / 'compatibilitytools.d'

        dirs = [native_steam]
        if flatpak_steam != native_steam:
            dirs.append(flatpak_steam)
        return [str(d) for d in dirs]

    @staticmethod
    def get_applications():
        base_dir = Path(os.getenv('HOST_XDG_DATA_HOME', Path.home() / '.local' / 'share'))
        return str(base_dir / 'applications')

    @staticmethod
    def user_desktop():
        config_file = Path(PathManager.user_config('user-dirs.dirs'))

        if config_file.exists():
            with open(config_file, 'r', encoding='utf-8') as f:
                for line in f:
                    if line.startswith('XDG_DESKTOP_DIR='):
                        value = line.split('=', 1)[1].strip().strip('"')

                        if value.startswith('$HOME/'):
                            relative_path = value.replace('$HOME/', '')
                            return PathManager.user_home(relative_path)
                        elif value == '$HOME':
                            return PathManager.user_home()

                        return value

        return PathManager.user_home('Desktop')


def import_faugus_data():
    locations = (PathManager.user_data, PathManager.user_state, PathManager.user_config)
    # the first releases were named synaelle-launcher
    renamed = os.path.isdir(PathManager.user_data('synaelle-launcher'))
    previous = 'synaelle-launcher' if renamed else 'faugus-launcher'
    folders = [(locate(previous), locate('faugus-launcher-se')) for locate in locations]
    for old, new in folders:
        if os.path.exists(new) or not os.path.isdir(old):
            continue
        # copied beside the target and renamed, so a copy cut short is never taken for a finished one
        temp = tempfile.mkdtemp(prefix='faugus-launcher-se-import-', dir=os.path.dirname(new))
        try:
            shutil.copytree(old, temp, symlinks=True, dirs_exist_ok=True)
            for path in Path(temp).glob('*.json'):
                # a link leads to a file outside the copy, such as the games shared with GOverlay
                if path.is_symlink():
                    continue
                text = original = path.read_text(encoding='utf-8')
                for old_folder, new_folder in folders:
                    text = text.replace(f'{old_folder}/', f'{new_folder}/')
                if text != original:
                    path.write_text(text, encoding='utf-8')
            os.rename(temp, new)
        except OSError:
            # another process of the launcher finished the same import first
            if not os.path.isdir(new):
                raise
        finally:
            shutil.rmtree(temp, ignore_errors=True)


import_faugus_data()

LSFGVK_FLATPAK_PATHS = [
    Path("/usr/lib/extensions/vulkan/lsfgvk/lib/liblsfg-vk.so"),
    Path(os.path.expanduser('~/.local/lib/liblsfg-vk.so')),
    Path("/usr/lib/extensions/vulkan/lsfgvk/lib/liblsfg-vk-layer.so"),
    Path(os.path.expanduser('~/.local/lib/liblsfg-vk-layer.so')),
]
LSFGVK_NATIVE_PATHS = [
    Path("/usr/lib/liblsfg-vk.so"),
    Path("/usr/lib64/liblsfg-vk.so"),
    Path("/usr/local/lib/liblsfg-vk.so"),
    Path(os.path.expanduser('~/.local/lib/liblsfg-vk.so')),
    Path("/usr/lib/liblsfg-vk-layer.so"),
    Path("/usr/lib64/liblsfg-vk-layer.so"),
    Path(os.path.expanduser('~/.local/lib/liblsfg-vk-layer.so')),
]

_LSFGVK_CANDIDATES = LSFGVK_FLATPAK_PATHS if IS_FLATPAK else LSFGVK_NATIVE_PATHS
LSFGVK_PATH = next((p for p in _LSFGVK_CANDIDATES if p.exists()), _LSFGVK_CANDIDATES[-1])

FAUGUS_PNG = PathManager.get_icon('io.github.Synaelle.faugus-launcher-se.svg') if IS_FLATPAK else PathManager.get_icon('faugus-launcher.svg')

FAUGUS_PNG_RASTER = PathManager.get_asset('faugus-launcher-raster.png')
COVERS_DIR = PathManager.user_data('faugus-launcher-se/covers')
BANNERS_DIR = PathManager.user_data('faugus-launcher-se/banners')
BACKUP_DIR = PathManager.user_data("faugus-launcher-se/games-backup")
FAUGUS_MONO_ICON = PathManager.get_icon('faugus-mono.svg')
EAC_DIR = PathManager.user_data("faugus-launcher-se/components/eac")
BE_DIR = PathManager.user_data("faugus-launcher-se/components/be")
DOWNLOAD_DIR = PathManager.user_data('faugus-launcher-se/components')
VOICES_DIR = PathManager.user_data('faugus-launcher-se/voices')
SHORTCUT_ICONS_DIR = PathManager.user_data('faugus-launcher-se/icons-nolauncher')
FAUGUS_LAUNCHER_DIR = PathManager.user_config('faugus-launcher-se')
PREFIXES_DIR = PathManager.user_home('Faugus')
CONFIG_FILE_DIR = PathManager.user_config('faugus-launcher-se/config.json')
LOGS_DIR = PathManager.user_data('faugus-launcher-se/logs')
ENVAR_DIR = PathManager.user_config('faugus-launcher-se/envar.json')
GAMES_JSON = PathManager.user_data('faugus-launcher-se/games.json')
PRESETS_FILE = PathManager.user_data('faugus-launcher-se/presets.json')
LATEST_GAMES = PathManager.user_state('faugus-launcher-se/latest-games.json')
RECENT_RUN_FILES = PathManager.user_state('faugus-launcher-se/recent-run-files.json')
STEAM_LIBRARIES = PathManager.user_state('faugus-launcher-se/steam-libraries.json')
CATEGORIES_FILE = PathManager.user_data('faugus-launcher-se/categories.json')
OPEN_FOLDERS = PathManager.user_state('faugus-launcher-se/open-folders.json')
CUSTOM_ORDER = PathManager.user_data('faugus-launcher-se/custom-order.json')
FAUGUS_LAUNCHER_SHARE_DIR = PathManager.user_data('faugus-launcher-se')
FAUGUS_LAUNCHER_STATE_DIR = PathManager.user_state('faugus-launcher-se')
FAUGUS_TEMP = PathManager.user_state('faugus-launcher-se/faugus_temp')
RUNNING_GAMES = PathManager.user_state('faugus-launcher-se/running-games.json')
FILECHOOSER_FOLDERS_FILE = PathManager.user_state('faugus-launcher-se/filechooser_folders.json')
ICONS_DIR = PathManager.user_data('faugus-launcher-se/icons')
PROTON_CACHYOS = PathManager.system_data('steam/compatibilitytools.d/proton-cachyos-slr/')
UMU_RUN = PathManager.user_data('faugus-launcher-se/umu-run')
AURELIA = PathManager.user_data('faugus-launcher-se/aurelia')
os.environ.setdefault('AURELIA_DAEMON_IDLE_TIMEOUT', '1')
LEGENDARY = PathManager.user_data('faugus-launcher-se/legendary')
LEGENDARY_CONFIG = PathManager.user_config('faugus-launcher-se/legendary')
os.environ['LEGENDARY_CONFIG_PATH'] = LEGENDARY_CONFIG
GOGDL = PathManager.user_data('faugus-launcher-se/gogdl')
FAKE_EPIC_EXE = PathManager.user_data('faugus-launcher-se/EpicGamesLauncher.exe')
GOG_CONFIG = PathManager.user_config('faugus-launcher-se/gog')
GOG_REDIST = PathManager.user_data('faugus-launcher-se/gog-redist')
SAVES_STATE = PathManager.user_state('faugus-launcher-se/saves.json')
os.environ['GOGDL_CONFIG_PATH'] = GOG_CONFIG
LAZYPEON = PathManager.user_data('faugus-launcher-se/lazypeon')
BNET_HELPER = PathManager.user_data('faugus-launcher-se/openbnet-gamelogin.exe')
BNET_CONFIG = PathManager.user_config('faugus-launcher-se/battlenet')
os.environ['LAZYPEON_CONFIG_PATH'] = BNET_CONFIG
COMPATIBILITY_DIR = Path(PathManager.get_compatibilitytools())
COMPATIBILITY_DIRS = [Path(p) for p in PathManager.get_compatibilitytools_dirs()]


def find_compatibilitytool(name):
    for compat_dir in COMPATIBILITY_DIRS:
        candidate = compat_dir / name
        if candidate.is_dir():
            return candidate
    return None
MANGOHUD_DIR = PathManager.find_binary('mangohud')
GAMEMODERUN = PathManager.find_binary('gamemoderun')
if APPIMAGE_PATH:
    LAUNCHER_PATH = APPIMAGE_PATH
    LAUNCHER_MODULE_ARGS = ""
else:
    LAUNCHER_PATH = PathManager.find_binary('faugus-launcher-se')
    if LAUNCHER_PATH:
        LAUNCHER_MODULE_ARGS = ""
    else:
        LAUNCHER_PATH = sys.executable
        LAUNCHER_MODULE_ARGS = "-m faugus.launcher "
APP_DIR = Path(PathManager.get_applications())
DESKTOP_DIR = PathManager.user_desktop()


def appmenu_shortcut_path(name):
    return f"{APP_DIR}/{APP_ID}.{name}.desktop" if IS_FLATPAK else f"{APP_DIR}/{name}.desktop"


BACKUP_ITEMS = {
    "covers": COVERS_DIR,
    "banners": BANNERS_DIR,
    "games-backup": BACKUP_DIR,
    "icons": ICONS_DIR,
    "config.json": CONFIG_FILE_DIR,
    "envar.json": ENVAR_DIR,
    "games.json": GAMES_JSON,
    "latest-games.json": LATEST_GAMES,
    "recent-run-files.json": RECENT_RUN_FILES,
    "categories.json": CATEGORIES_FILE,
    "custom-order.json": CUSTOM_ORDER,
    "presets.json": PRESETS_FILE,
    "filechooser_folders.json": FILECHOOSER_FOLDERS_FILE,
}

LEGACY_BACKUP_DIR_ITEMS = {
    "heroes": BANNERS_DIR,
}


def _parse_kv_file(path):
    data = {}
    try:
        with open(path, 'r', encoding='utf-8') as f:
            for line in f.read().splitlines():
                if '=' in line:
                    key, value = line.split('=', 1)
                    data[key.strip()] = value.strip().strip('"')
    except OSError:
        pass
    return data


def _parse_lines_file(path):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return [line.strip() for line in f if line.strip()]
    except OSError:
        return []


def _write_json_atomic(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp_path = path + '.tmp'
    with open(tmp_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=4, ensure_ascii=False)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_path, path)


LEGACY_FORMAT_ITEMS = {
    'config.ini': (CONFIG_FILE_DIR, 'kv'),
    'envar.txt': (ENVAR_DIR, 'lines'),
    'latest-games.txt': (LATEST_GAMES, 'lines'),
    'categories.txt': (CATEGORIES_FILE, 'lines'),
}


def convert_legacy_format_file(old_path, new_path, kind):
    data = _parse_kv_file(old_path) if kind == 'kv' else _parse_lines_file(old_path)
    _write_json_atomic(new_path, data)
