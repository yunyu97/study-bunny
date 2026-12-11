# Study Bunny 🐰

An interactive desktop pet that keeps you company while you study, with a 25 / 5 Pomodoro timer.

## Download

See **[Releases](../../releases/latest)**:

- **Windows:** unzip `StudyBunny-windows.zip` and run `StudyBunny.exe` (keep the `_internal` folder next to it).
- **macOS:** `StudyBunny-mac-apple-silicon.zip` (M1–M4) or `StudyBunny-mac-intel.zip`. Unzip and open the app.
  It isn't notarized by Apple yet, so the first time macOS says it *can't be opened because Apple cannot
  check it*: click **OK**, open **System Settings → Privacy & Security**, scroll down and click **Open Anyway**.
- **Linux (x86-64):** `StudyBunny-linux-x86_64.AppImage`, a single file that runs without installing
  (Ubuntu 22.04, Debian 12, Fedora 36 or newer). Make it executable and run it:
  `chmod +x StudyBunny-linux-x86_64.AppImage && ./StudyBunny-linux-x86_64.AppImage`.
  Add `--install` to put it in your app menu (`--uninstall` removes it). On Wayland desktops it runs
  through XWayland so she can stay on top and hop around. If it says FUSE is missing, install `libfuse2`
  (`libfuse2t64` on Ubuntu 24.04+, `fuse-libs` on Fedora).

## What she does

| You… | She… |
|---|---|
| leave her be | hops along the taskbar (side view, paws at her chest) and looks toward your pointer |
| hover over her head / stroke it | closes her eyes happily, blushes; ears wiggle and hearts float up |
| click | jumps |
| double-click | starts / pauses the **25-minute** study timer (then a 5-minute break) |
| drag | picks her up; let go and she drops, or throw her |
| finish a session | cheers and earns a 🥕 — drag it from the badge to her mouth to feed her |
| take a break | droops her ears, looks sleepy and stretches |
| study 2 hours | says *"I need some rest now!"*, runs into a rabbit hole and naps (zzz) for 15 minutes — click the hole to wake her early |

Right-click her for the menu (start/pause, reset, skip, hop around on/off, today's sessions and carrots, exit).

## Run from source

```bash
pip install pyside6
python BunnyPet.py
```

## Build

`pyinstaller StudyBunny.spec` builds `dist/StudyBunny/StudyBunny.exe` on Windows or `dist/StudyBunny.app` on a Mac.
Pushing a tag like `v1.0.0` makes GitHub Actions build all three and publish a release.

The sprites in `sprites/` are made from `art/` by `prepare_bunny_sprites.py` (front-view puppet parts)
and `prepare_side_sprites.py` (side-view hop frames); those two scripts need `opencv-python`, `numpy` and `pillow`.

© 2026 yunyu97. All rights reserved.
