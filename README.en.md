# MCULauncher

[日本語](README.md) | **English**

A small launcher and app library for a Wi-Fi handheld gadget (Raspberry Pi Pico 2 W + 1.3" LCD), written in MicroPython. One file = one app, and the app contract fits in a single spec document, so that a person (or an AI) can write a new app from that document alone.

> [!IMPORTANT]
> **Development stopped on December 26, 2026.**
> From here on, ask an AI and add your own apps ([how](#build-an-app-with-an-ai)).
> The default apps are served from GitHub and the author's server, so you can download them any time.

**Final version: v1.6.1 (build `MCU.261206.005`)**

## Features

### Default apps (kept on data reset)

| App | Notes |
|---|---|
| Settings | Device name, Wi-Fi, passcode, theme color, home grid (1x1 / 2x2 / 3x3), brightness, auto-sleep, animation, device info, credits, data reset |
| Store | Search, install, update, uninstall (keep or delete app data), restore default apps |
| Clock | Time (JST, synced by NTP), timer, stopwatch (keep running in the background) |
| Memo | On-screen Japanese/English keyboard (up to 30 notes) |
| Weather | 3-day and hourly forecast (Open-Meteo), place search, IP location, offline cache |
| Calculator | Basic math, `%`, `+/-`, auto-saved state |

### Optional apps (from the Store, or copy into `/apps/`)

| App | Notes |
|---|---|
| 2048 | Sliding tile puzzle with animations, 1-step undo, auto-save |
| Othello | 3-level CPU and 2-player modes, move guide, mid-game save, CPU record |
| QR Maker | Create and save QR codes for text, URLs and Wi-Fi sharing (up to 20) |
| Dot Editor (ドット絵) | 32x32, 16 colors, fill, eyedropper, mirror, transforms, up to 16 works; save as PNG or copy an app `ICON` string over Wi-Fi |
| Metronome | Tap BPM, time signatures, pendulum bar and frame flash, presets (up to 12) |
| Dice | D4-D100 in 2D, 3D rolling for D4/D6/D8, up to 4 dice, roll history |

### Launcher

- **Home screen:** 1x1 / 2x2 / 3x3 layouts, 32x32 dot-art icons, Wi-Fi strength and clock, slide animation (can be turned off)
- **Organizing:** create, rename and dissolve folders, reorder icons, pin to the dock, uninstall apps (protected apps cannot be removed)
- **Control Center:** brightness, Wi-Fi reconnect, NTP sync, auto-sleep time, large clock and date
- **Dock:** Album, Settings and Sleep by default; pin any app
- **Screenshots and Album:** capture any screen (up to 9) and send pictures to a phone or PC over a temporary Wi-Fi hotspot
- **Lock screen:** 4- or 6-digit passcode, optional lock on auto-sleep
- **Also:** timer pop-up, marquee scrolling for long labels, Japanese text (Misaki Gothic 2), custom device name and theme color

The UI is in Japanese.

### Key ideas

- **One file = one app.** Put a `.py` file in `/apps` to add an app; delete it to remove it.
- **Apps only touch `ctx`.** No direct pins, SPI, Wi-Fi or secrets (built-in apps such as Settings are the exception).
- **Offline-first.** The menu appears right away; Wi-Fi connects in the background.

## Hardware

- Raspberry Pi Pico 2 W / Pico 2 WH (RP2350, MicroPython **Pico 2 W** build)
- Waveshare Pico-LCD-1.3 (240x240 IPS, joystick + 4 buttons)

## Install

1. Hold BOOTSEL, plug in USB, and copy the MicroPython **Pico 2 W** `.uf2` to the `RPI-RP2` drive. The drive disappearing afterwards is normal.
2. In Thonny, set the interpreter to "MicroPython (Raspberry Pi Pico)".
3. Copy `config.example.py` to `config.py` and fill it in. Set `WIFI_SSID` and `WIFI_PASSWORD` to `""` to manage Wi-Fi only from the Settings app. Do **not** delete `config.py`; it is imported at boot.
4. Upload `main.py`, `config.py`, `launcher/`, `apps/`, `data/` and `assets/` to the **device root `/`**.
5. Reset the board. The launcher starts automatically.

> [!TIP]
> Uploading while Thonny's file pane is inside `/launcher` puts everything in the wrong folder. Check that the menu says "Upload to /".

## Controls

| Input | Action |
|---|---|
| Stick left / right (also up / down in 2x2, 3x3) | Move cursor, switch page |
| A | Open an app or folder |
| Stick press (home / folder / dock) | Edit menu |
| Stick up (top row of home) | Control Center |
| Stick down (bottom row of home) | Dock |
| X (home screen) | Sleep |
| Y long press (~0.6 s) | Back / leave the app |
| Hold Y, then press A | Screenshot |
| B | Up one level / close folder |

**Album:** A previews, Y marks, X sends, B goes back. Scan the first QR code to join the Wi-Fi, then the second to open the page and save PNGs.

**Store:** left / right switches tabs, up / down selects, A opens details, X searches, stick press opens the store menu, B goes back.

**Dot Editor:** A draws, B undoes, X picks a color, Y switches tools, stick press opens the edit menu (transfer, works list and more).

## Build an app with an AI

1. Give the whole of [docs/APP_SPEC.md](docs/APP_SPEC.md) to an AI.
2. Describe the app, for example: "Following this spec, write a rock-paper-scissors app as `janken.py`."
3. Copy the file to `/apps/janken.py` on the device.
4. Open it from the home screen. If it shows an error, give the message to the AI and ask for a fix.

You can draw an icon in the Dot Editor and copy its `ICON` string from the transfer page.

## Developer mode

In Settings, open the Info tab and press A on the **Build** row 7 times. The "Dev" tab offers RAM release, on-device file editing, and changing or resetting the Store catalog URL. Editing files can break the launcher, so keep a copy.

**Store catalog URL**

- With nothing configured, the Store uses [`apps/catalog.json`](apps/catalog.json) from this repository.
- "Reset" in Developer mode sets `https://cdn.ke2.jp/file/catalog.json` (the author's server). The Dev tab also shows this URL initially.

## Documentation

| Document | Description |
|---|---|
| [docs/APP_SPEC.md](docs/APP_SPEC.md) | App rules and API (English) |
| [docs/APP_SPEC.ja.md](docs/APP_SPEC.ja.md) | App rules and API (Japanese) |
| [docs/LAUNCHER_DESIGN.md](docs/LAUNCHER_DESIGN.md) | Internals, pins, verification status (Japanese) |
| [CHANGELOG.md](CHANGELOG.md) | Change history |

## Verification status

Display, buttons, menu, Wi-Fi, HTTP apps and the Store have been tried on one real device (Pico 2 WH + Pico-LCD-1.3). Home editing, marquee, Control Center, screenshots, album transfer and the low-RAM Store changes are implemented, but full test results are not recorded. Long-term free RAM and battery use have not been measured.

## Security notes

- `config.py` and the contents of `data/` hold your Wi-Fi password, token and passcode. They are in `.gitignore`; **never commit them**.
- Wi-Fi password and passcode entered in Settings are stored as **plain text** in `/data/settings.json`. The passcode is a convenience lock, not strong protection.
- The Store runs downloaded `.py` files **without signature verification**. Only use a catalog URL you trust.
- Screenshots are stored unencrypted in `/shots/` and may show password fields. Delete them when you no longer need them.
- Album transfer uses a temporary hotspot (`MCU-XXXX`, 8-digit password). The page has no login.
- Dot Editor transfer in "same Wi-Fi" mode lets **anyone on that network** open the page. In direct mode the hotspot name is the device name (if ASCII). Close the transfer screen when done.

## Credits and license

The code is under the [MIT License](LICENSE). Bundled assets and services have their own terms.

- [MicroPython](https://micropython.org/) (MIT License)
- [Misaki Font](https://littlelimit.net/misaki.htm) (Misaki Gothic 2, [license](https://littlelimit.net/font.htm))
- [Google Material Icons](https://github.com/google/material-design-icons) (Apache License 2.0)
- [Open-Meteo](https://open-meteo.com/) (weather data)

Raspberry Pi is a trademark of Raspberry Pi Ltd. This project is not affiliated with or endorsed by Raspberry Pi Ltd.
