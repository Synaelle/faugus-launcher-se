# Synaelle Launcher

A fork of [Faugus Launcher](https://github.com/Faugus/faugus-launcher), a lightweight game launcher for Linux. It runs Windows games with Proton, starts native Linux games, and keeps them all in one list with their prefixes and shortcuts.

## Changes from Faugus

- Settings, the game editor and dialogs open in their own windows, so the main window never changes size.
- The appearance editor has its own window too.
- The penguin icon is back.
- Settings and games from Faugus are copied over on first start. The originals are left alone.

Everything else comes from Faugus, up to 26 December 2026.

## Installation on Arch

```bash
git clone https://github.com/Synaelle/synaelle-launcher.git
cd synaelle-launcher/packaging/arch
makepkg -si
```

This replaces the `faugus-launcher` package if it is installed.

## Credits

Faugus Launcher is made by [Faugus](https://github.com/Faugus). Both are under the [MIT license](LICENSE).
