# MCULauncher

A small launcher and app library for a Wi-Fi handheld gadget, written in MicroPython. One file = one app, and the app contract is short enough that a person (or an AI) can write a new app from a single spec document.

Wi-Fiつきの小さな携帯ガジェット向けの、MicroPython製ランチャーとアプリ集です。「1ファイル = 1アプリ」で、アプリの約束は短い1つの仕様書にまとまっています。人間でもAIでも、それを読むだけで新しいアプリを書けることを目指しています。

> **Status: v1.3.0 (build `MCU.261203.001.S`) / early.**
> Display, buttons, the launcher menu, Wi-Fi, and HTTP apps have been tried on one real device (Pico 2 WH + Pico-LCD-1.3). Long-term free RAM behavior and battery use are **not yet measured**. Specifications and APIs may still change.
>
> **状態：v1.3.0（ビルド `MCU.261203.001.S`）／開発初期。**
> 画面・ボタン・メニュー・Wi-Fi・HTTP連携アプリは、実機1台（Pico 2 WH + Pico-LCD-1.3）で動作を確認しました。長時間の空きRAM推移や電池の持ちは**まだ測っていません**。仕様やAPIは、今後変わる可能性があります。

<!-- TODO: Add a photo / short GIF of the device -->

## What it does / できること

Built-in apps / 入っているアプリ:

| App | アプリ | Notes |
|---|---|---|
| Clock | 時計 | Time (JST, synced by NTP), timer, stopwatch |
| Weather | 天気 | 3-day & hourly forecast (Open-Meteo), place search, IP location, offline cache |
| 2048 | 2048 | Sliding tile puzzle with animations, endless mode, auto-save |
| Calculator | 電卓 | |
| Memo | メモ | Text entry with an on-screen Japanese/English keyboard |
| Settings | 設定 | Wi-Fi, passcode, theme color, brightness, auto-sleep, animation, device info, credits |

Launcher features / ランチャーの機能:

- Home screen: one app per page with a 32x32 dot-art icon, Wi-Fi strength (top left), clock (top right), slide animation (can be turned off)
- Timer and stopwatch keep running in the background; the timer shows a pop-up when it ends
- Lock screen with a passcode (4 or 6 digits), optional lock on auto-sleep
- On-screen Japanese/English keyboard with a built-in help pop-up (`?` icon)
- Japanese text (Misaki Gothic 8x8, drawn at 16x16) and a changeable theme color
- Developer mode (see below)
- ホーム画面で **Xボタン** を押すとスリープ（画面を消す）、**Yボタン長押し** で「戻る」

## Key concepts / 基本の考え方

- **One file = one app.** Put a `.py` file in `/apps` to add an app; delete it to remove it.
- **Apps only touch `ctx`.** (`screen`, `input`, `net`, `storage`, `time`, `power`, plus `timer`, `sw`, `loading`.) No direct pins, SPI, Wi-Fi, or secrets.
- **Offline-first.** The menu appears right away; Wi-Fi connects in the background.
- **AI-friendly spec.** Short rules and a checklist in [`docs/APP_SPEC.md`](docs/APP_SPEC.md).

## Target hardware / 対象

- Board: Raspberry Pi Pico 2 W / Pico 2 WH (RP2350, MicroPython **Pico 2 W** build)
- Display: Waveshare Pico-LCD-1.3 (240x240 IPS, joystick + 4 buttons)

## Install / 入れ方

1. Flash the MicroPython **Pico 2 W** build. Hold BOOTSEL, plug in USB, and copy the `.uf2` to the `RPI-RP2` drive. The drive disappears by itself after copying; that is normal.
2. In Thonny, set the interpreter to "MicroPython (Raspberry Pi Pico)".
3. Copy `config.example.py` to `config.py` and fill it in (the Wi-Fi can also be set later in the Settings app).
4. Upload to the **device root `/`**: `main.py`, `config.py`, `launcher/`, `apps/`, `data/`, `assets/`.
5. Reset the board. The launcher starts automatically.

1. MicroPythonの**Pico 2 W用**ビルドを書き込みます。BOOTSELを押しながらUSBをつなぎ、`RPI-RP2` ドライブに `.uf2` をコピーします。コピーが終わるとドライブが自然に消えますが、正常です。
2. Thonnyのインタープリターを「MicroPython (Raspberry Pi Pico)」にします。
3. `config.example.py` を `config.py` にコピーして、値を書きます（Wi-Fiは、あとで設定アプリからも変えられます）。
4. **ボードのルート `/`** に、`main.py`、`config.py`、`launcher/`、`apps/`、`data/`、`assets/` をアップロードします。
5. ボードをリセットします。ランチャーが自動で起動します。

> **Common mistake / よくある間違い:** uploading while the file pane is inside `/launcher` puts everything in the wrong folder. Check that the menu says "Upload to /".
> ファイルのパネルが `/launcher` の中にあるままアップロードすると、全部が違う場所に入ります。メニューが「Upload to /」になっているか確認してください。

## Controls / 操作

| Input | Action |
|---|---|
| Stick left / right | Switch app (home screen) |
| Stick press or A | Open the app |
| X (home screen) | Sleep (screen off) |
| Y long press (~0.6 s) | Back / leave the app |
| B | Go up one level inside a screen |

## Developer mode / 開発者モード

In Settings, open the Info tab and press A on the **Build** row 7 times. A "Dev" tab appears with: releasing RAM (garbage collection), editing internal files on the device, and resetting `/data/` (this erases all saved settings, including the passcode and Wi-Fi). Editing files can break the launcher; keep a copy.

設定アプリの「情報」タブで、「ビルド」の行で A を7回押すと、「開発」タブが出ます。RAM解放、内部ファイルの書き換え、`/data/` の初期化（パスコードとWi-Fiを含む、保存した設定がすべて消えます）ができます。ファイルを書き換えるとランチャーが動かなくなることがあるので、控えを取っておいてください。

## Documentation / ドキュメント

| Document | Audience | Description |
|---|---|---|
| [docs/APP_SPEC.md](docs/APP_SPEC.md) | App authors (human / AI) | Rules and API to write an app (English) |
| [docs/APP_SPEC.ja.md](docs/APP_SPEC.ja.md) | App authors (human / AI) | アプリを書くためのルールとAPI（日本語） |
| [docs/LAUNCHER_DESIGN.md](docs/LAUNCHER_DESIGN.md) | Launcher developers | Internals, pins, verification status (Japanese) |

## Layout / 構成

```text
/main.py            Entry point / 起動
/config.py          Wi-Fi, server URL, token, timeouts (gitignored) / 設定（Git管理外）
/config.example.py  Template for config.py / 設定の見本
/launcher/          Launcher modules / ランチャー本体
/apps/              Apps, one .py file each / アプリ（1ファイル1アプリ）
/data/              Saved settings and app data (JSON, gitignored) / 保存先（Git管理外）
/assets/            font.bin (Japanese bitmap font), credits.txt
/docs/              Specifications / 仕様書
```

## Security notes / セキュリティの注意

- `config.py` and everything in `/data/` (`settings.json` etc.) are in `.gitignore`. **Never commit them.** They contain your Wi-Fi password, server token, and passcode.
- Wi-Fi password and passcode set in the Settings app are stored on the device as **plain text** in `/data/settings.json`. The passcode is a convenience lock, not strong protection: anyone who connects the device to a PC can read the file.
- `config.py` と `/data/` の中身（`settings.json` など）は、`.gitignore` に入っています。**絶対にコミットしないでください。** Wi-Fiのパスワード、サーバーのトークン、パスコードが入っています。
- 設定アプリで入れたWi-Fiのパスワードとパスコードは、`/data/settings.json` に**平文で**保存されます。パスコードは、手軽なロックであって、強い保護ではありません。ボードをPCにつなげば、中身は読めます。

## Changes / 変更履歴

**v1.3.0 (`MCU.261203.001.S`, 2026-12-03)**
- Added Weather app (`apps/weather.py`): 3-day & hourly forecasts via Open-Meteo, place search, IP geolocation, offline cache
- Added 2048 game (`apps/game2048.py`) with animations, endless play, and auto-save
- Increased per-app storage limit (`launcher/storage.py`) from 4 KB to 32 KB
- Improved on-screen keyboard (`launcher/keyboard.py`): removed overlapping bottom hint and added a `?` help pop-up
- Fixed accidental A-button input right after unlocking the lock screen

**v1.2 (`MCU.261202.100.S`, 2026-12-02)**
- Developer mode, login (lock) screen, passcode
- Memo and calculator apps
- Changeable theme color, animation on/off, "lock on auto-sleep" setting
- Pop-up when the timer ends
- Credits screen, minor bug fixes

**v1.1 (2026-12-02)**
- Japanese font (Misaki), dot-art icons from a hex string
- Timer and stopwatch in the Clock app
- Wi-Fi can be changed on the device; brightness and auto-sleep time are adjustable
- Device info (free RAM, free storage, Wi-Fi, IP, version, uptime)
- Sleep from the home screen, clock (top right) and Wi-Fi strength (top left), slide animation

## Credits / クレジット

MicroPython, Misaki Gothic 2 (8x8 font), Google Fonts Icons, Open-Meteo, and original icons. See [`assets/credits.txt`](assets/credits.txt).

## Trademark / 商標

Raspberry Pi is a trademark of Raspberry Pi Ltd. This project is not affiliated with or endorsed by Raspberry Pi Ltd.

Raspberry Piは、Raspberry Pi Ltdの商標です。このプロジェクトは、Raspberry Pi Ltdとは関係がなく、承認も受けていません。

## License / ライセンス

MIT. See [`LICENSE`](LICENSE). Bundled fonts and icons have their own terms (see `assets/credits.txt`).
