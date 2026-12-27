# Synaelle Launcher

A fork of [Faugus Launcher](https://github.com/Faugus/faugus-launcher), a lightweight game launcher for Linux. It runs Windows games with Proton, starts native Linux games, and keeps them all in one list with their prefixes and shortcuts.

## Changes from Faugus

- Settings, the game editor and dialogs open in their own windows, so the main window never changes size.
- The appearance editor has its own window too.
- The penguin icon is back.
- The list has folders. Drag a game onto another one to make a folder, or right-click it.
- Settings and games from Faugus are copied over on first start. The originals are left alone.

Everything else comes from Faugus, up to 26 December 2026.

## Installation on Arch

Download the package from the [latest release](https://github.com/Synaelle/synaelle-launcher/releases/latest), then install it with pacman.

```bash
sudo pacman -U synaelle-launcher-*.pkg.tar.zst
```

This replaces the `faugus-launcher` package if it is installed.

## Versions

The first three numbers are the Faugus version a release is based on, and the last one counts the releases made here. 2.7.2.1 is the first release based on Faugus 2.7.2.

## Credits

Faugus Launcher is made by [Faugus](https://github.com/Faugus). Both are under the [MIT license](LICENSE).
