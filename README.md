# Faugus Launcher SE

Synaelle's edition, a fork of [Faugus Launcher](https://github.com/Faugus/faugus-launcher), a Linux launcher that runs Windows games with Proton and native Linux games.

## Changes from Faugus

- Settings, the game editor, the appearance editor and dialogs open in their own windows, so the main window never changes size.
- The penguin icon is back.
- The list has folders. Drag a game onto another one to make a folder, or right-click it.
- Each game can use the global [GOverlay](https://github.com/benjamimgois/goverlay) configuration or its own, and GOverlay lists the games.

Everything else comes from Faugus, up to 29 December 2026.

## Install on Arch

Download the package from the [latest release](https://github.com/Synaelle/faugus-launcher-se/releases/latest), then install it.

```bash
sudo pacman -U faugus-launcher-se-*.pkg.tar.zst
```

This replaces the `faugus-launcher` package, and `synaelle-launcher`, the name used up to 2.7.2.5. Your settings and games are copied on first start, and the originals are left alone.

## Versions

2.7.2.1 is the first release based on Faugus 2.7.2, and 2.7.2.2 the second.

## License

[MIT](LICENSE), except some icons under [CC BY 4.0](assets/LICENSE). Faugus Launcher and its icons are made by [Faugus](https://github.com/Faugus).
