# GOverlay keeps one configuration for every game and, for some, one of their own.
# Each has a bgmod wrapper beside it that starts a game with that configuration.
import configparser
import os
import re

from faugus.path_manager import GAMES_JSON, PathManager

GOVERLAY_DIR = PathManager.user_data('goverlay')
BGMOD = os.path.join(GOVERLAY_DIR, 'bgmod', 'bgmod')
# where GOverlay looks for the games of Faugus Launcher
FAUGUS_GAMES_JSON = PathManager.user_home('.config/faugus-launcher/games.json')


def share_games():
    # a link left by the time this launcher was named synaelle-launcher
    if os.path.islink(FAUGUS_GAMES_JSON) and os.readlink(FAUGUS_GAMES_JSON) == PathManager.user_data('synaelle-launcher/games.json'):
        os.unlink(FAUGUS_GAMES_JSON)
    if os.path.isdir(GOVERLAY_DIR) and not os.path.lexists(FAUGUS_GAMES_JSON):
        os.makedirs(os.path.dirname(FAUGUS_GAMES_JSON), exist_ok=True)
        os.symlink(GAMES_JSON, FAUGUS_GAMES_JSON)


# the folder name GOverlay makes from a title, which it cleans byte by byte
def profile_dir(title):
    name = re.sub(rb'[^a-zA-Z0-9_\-. +()\[\]]', b'_', title.strip().encode())
    name = re.sub(rb'_+', b'_', name).decode().strip() or 'game'
    return os.path.join(GOVERLAY_DIR, 'gameconfig', name)


# the shared wrapper switches to the game's own configuration while GOverlay has it on
def set_profile_enabled(profile, enabled):
    path = os.path.join(profile, 'goverlay-profile.conf')
    config = configparser.RawConfigParser(strict=False)
    config.optionxform = str
    config.read(path, encoding='utf-8')
    value = '1' if enabled else '0'
    if config.get('Profile', 'ENABLED', fallback=None) == value:
        return
    if not config.has_section('Profile'):
        config.add_section('Profile')
    config.set('Profile', 'ENABLED', value)
    with open(path, 'w', encoding='utf-8') as file:
        config.write(file, space_around_delimiters=False)


def own_bgmod(title):
    path = os.path.join(profile_dir(title), 'bgmod')
    return path if os.path.exists(path) else None


def wrapper(title, choice):
    own = own_bgmod(title)
    if own:
        set_profile_enabled(os.path.dirname(own), choice == 'game')
        if choice == 'game':
            return own
    return BGMOD if os.path.exists(BGMOD) else None
