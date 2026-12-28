# Study Bunny 🐰

An interactive desktop pet that keeps you company while you study, with a 25 / 5 Pomodoro timer
and music from YouTube, Bilibili and other websites. Written in C, about 3 MB.

## Download

See **[Releases](../../releases/latest)**:

- **Windows 10 / 11:** run `StudyBunny-windows-setup.exe`. It needs no
  administrator rights. Uninstall it from **Settings → Apps** like any other program. A newer installer removes the older
  version first, shows you that it does, and keeps your music and settings. Windows may warn about an *unknown publisher*
  because the installer isn't signed: **More info → Run anyway**. There is also a `.zip` that runs without installing.
- **macOS 11 or newer:** `StudyBunny-mac-apple-silicon.zip` or `...-mac-intel.zip` (the same app, for both kinds of Mac).
  Unzip and open it. It isn't notarized by Apple, so the first time macOS says it *can't be opened*:
  click **OK**, open **System Settings → Privacy & Security**, scroll down and click **Open Anyway**.
- **Linux (x86-64):** `StudyBunny-linux-x86_64.AppImage` (Ubuntu 22.04, Debian 12, Fedora 36 or newer).
  `chmod +x` it and run it; `--install` adds it to your app menu and `--uninstall` removes it.
  Music uses your system's WebKitGTK (`libwebkit2gtk-4.1-0`, on Fedora `webkit2gtk4.1`).
  If it says FUSE is missing, install `libfuse2` (`libfuse2t64` on Ubuntu 24.04+, `fuse-libs` on Fedora).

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

Right-click her for the menu (start/pause, reset, skip, hop around on/off, music, today's sessions and carrots, exit).

## Music from any website

Right-click the bunny → **Music** → paste a link. Links copied from a phone app's *Share* button work too.

| Site | Checked on Windows |
|---|---|
| YouTube videos and playlists, Bilibili, NetEase Cloud Music, SoundCloud, Dailymotion, links to audio files | play, pause and volume |
| Other sites | The page opens in the player window and the bunny controls whatever video or sound it finds. Not every site has been tried. |

Choose **Show player** to see the page, sign in or pick something else. Sites that need an account or a
subscription still do, and what plays is up to each site. The music pauses on breaks and resumes for work.

The bunny uses the web engine your system already has (Edge WebView2, WebKit), so it doesn't bring a browser of its own.

## Build

`python build.py` compiles it into `dist/`.

- **Windows:** `pip install ziglang==0.17.1` provides the compiler; [Inno Setup](https://jrsoftware.org/isinfo.php) makes the
  installer from `packaging/windows/installer.iss`.
- **macOS:** Xcode command-line tools, then `bash packaging/mac/bundle.sh`.
- **Linux:** `gcc`, `libgtk-3-dev`, `libfontconfig1-dev`.

GitHub Actions builds and tests all of it, including installing, upgrading and uninstalling; a tag such as `v2.0.0` publishes a release.

`src/bunny.c` is the bunny and `src/petkit/` the part shared with [Professor Cat](https://github.com/yunyu97/professor-cat-desktop-pet):
windows, drawing and the music player. `--shots DIR` draws every pose to PNG files and `--test-link URL` tries a music link, muted.
The sprites in `sprites/` are made from `art/` by `prepare_bunny_sprites.py` (front-view puppet parts)
and `prepare_side_sprites.py` (side-view hop frames); those two scripts need `opencv-python`, `numpy` and `pillow`.

Uses [plutovg](https://github.com/sammycage/plutovg) (MIT) and the Microsoft WebView2 SDK; licenses are in `third_party/`.
The older Python version is in the history.

© 2026 yunyu97. All rights reserved.
