# Changelog

Development stopped on 2026-12-26.

## After v1.6.1
- 2026-12-26: Settings (Developer mode) now uses the same GitHub catalog URL as the Store
- Added Dot Editor (`apps/dot_editor.py`, ドット絵) and listed it in the Store catalog

## v1.6.1 (`MCU.261206.005`, 2026-12-06)
- The Store's built-in catalog URL now points to `apps/catalog.json` in this GitHub repository
- Reduced Store peak RAM usage (`ENOMEM` mitigation): lazy-import and release `launcher.keyboard` on search, stream catalog downloads to `/data/_catalog.tmp` and parse JSON after closing TLS and running `gc.collect()`
- Widened dock cards so 4-character Japanese labels like アルバム / スリープ fit on one line without scrolling

## v1.6 (`MCU.261206.002`, 2026-12-06)
- Added App Store (`apps/store.py`): dark Google Play-inspired layout, category tabs, keyword search, 32x32 icons, download progress bar, install/update/uninstall (keep or delete app data), default app restore, custom catalog URL in Developer mode
- Added home screen grid modes (1x1 / 2x2 / 3x3), folders (create/move/rename/dissolve), icon reordering, dock customization, and app uninstall from the home/folder edit menu (`/data/home.json`)
- Added auto-scrolling marquee (`launcher/marquee.py`) across launcher and apps (home, store, settings, memo, QR maker, metronome, weather)
- Added Othello (`apps/othello.py`), QR Maker (`apps/qr_maker.py`), Metronome (`apps/metronome.py`), and Dice (`apps/dice.py`)
- Added customizable device name in Settings and updated data reset to preserve default apps while removing non-default apps, `/data/`, and `/shots/`

## v1.4 (`MCU.261203.005.S`, 2026-12-03)
- Control Center (Up on the home screen): brightness, Wi-Fi reconnect, NTP sync, auto-sleep time
- Dock (Down on the home screen): Album, Settings, Sleep
- Screenshots: hold Y, then press A; saved to `/shots/` (up to 9 files)
- Album (`launcher/album.py`): grid, preview, delete, multi-select, and transfer over a temporary Wi-Fi hotspot with QR codes (`launcher/qrcode.py`); the page converts pictures to PNG in the browser
- Partial screen updates (`Screen.show_rows()`) for smoother small changes

## v1.3.0 (`MCU.261203.001.S`, 2026-12-03)
- Added Weather app (`apps/weather.py`): 3-day & hourly forecasts via Open-Meteo, place search, IP geolocation, offline cache
- Added 2048 game (`apps/game2048.py`) with animations, endless play, and auto-save
- Increased per-app storage limit (`launcher/storage.py`) from 4 KB to 32 KB
- Improved on-screen keyboard (`launcher/keyboard.py`): removed overlapping bottom hint and added a `?` help pop-up
- Fixed accidental A-button input right after unlocking the lock screen

## v1.2 (`MCU.261202.100.S`, 2026-12-02)
- Developer mode, login (lock) screen, passcode
- Memo and calculator apps
- Changeable theme color, animation on/off, "lock on auto-sleep" setting
- Pop-up when the timer ends
- Credits screen, minor bug fixes

## v1.1 (2026-12-02)
- Japanese font (Misaki), dot-art icons from a hex string
- Timer and stopwatch in the Clock app
- Wi-Fi can be changed on the device; brightness and auto-sleep time are adjustable
- Device info (free RAM, free storage, Wi-Fi, IP, version, uptime)
- Sleep from the home screen, clock (top right) and Wi-Fi strength (top left), slide animation
