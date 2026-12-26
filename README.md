# MCULauncher
# 注意 : 2026/12/26 を持って､更新を停止しました あとはAIとかに聞いて自分でアプリ追加してみてくれよな (標準アプリはGitHubと自分のサーバー経由だからいつでもダウンロード可能だよ)

A small launcher and app library for a Wi-Fi handheld gadget, written in MicroPython. One file = one app, and the app contract is short enough that a person (or an AI) can write a new app from a single spec document.

Wi-Fiつきの小さな携帯ガジェット向けの、MicroPython製ランチャーとアプリ集です。「1ファイル = 1アプリ」で、アプリの約束は短い1つの仕様書にまとまっています。人間でもAIでも、それを読むだけで新しいアプリを書けることを目指しています。

> **Status: v1.6 (build `MCU.261206.002`) / early.**
> Display, buttons, the launcher menu, Wi-Fi, HTTP apps, and the App Store have been tried on one real device (Pico 2 WH + Pico-LCD-1.3). Recent additions (home grid/folders/dock editing, marquee scrolling, control center, screenshots, album transfer, and low-RAM store optimizations) are implemented, but full test results are **not yet recorded**. Long-term free RAM behavior and battery use are **not yet measured**. Specifications and APIs may still change.
>
> **状態：v1.6（ビルド `MCU.261206.002`）／開発初期。**
> 画面・ボタン・メニュー・Wi-Fi・HTTP連携アプリ・アプリストアは、実機1台（Pico 2 WH + Pico-LCD-1.3）で動作を確認しました。直近で追加した機能（ホームのグリッド／フォルダ／ドック編集、マーキー表示、コントロールセンター、スクリーンショット、アルバム転送、ストアの省メモリ対策）は実装済みですが、全体の確認結果は**まだ記録していません**。長時間の空きRAM推移や電池の持ちも**まだ測っていません**。仕様やAPIは、今後変わる可能性があります。

<!-- TODO: Add a photo / short GIF of the device -->

## What it does / できること

Default apps (kept on data reset) / デフォルトアプリ（データ初期化時も残る）:

| App | アプリ | Notes |
|---|---|---|
| Settings | 設定 | Device name, Wi-Fi, passcode, theme color, home grid (1x1/2x2/3x3), brightness, auto-sleep, animation, device info, credits, data reset |
| Store | ストア | Search, install, update, uninstall (keep or delete app data), restore default apps from a catalog server |
| Clock | 時計 | Time (JST, synced by NTP), timer, stopwatch (background) |
| Memo | メモ | Text entry with an on-screen Japanese/English keyboard (up to 30 notes) |
| Weather | 天気 | 3-day & hourly forecast (Open-Meteo), place search, IP location, offline cache |
| Calculator | 電卓 | Basic math, `%`, `+/-`, auto-saved state |

Optional apps (installable via Store or `/apps/`) / 追加アプリ（ストアまたは `/apps/` から追加）:

| App | アプリ | Notes |
|---|---|---|
| 2048 | 2048 | Sliding tile puzzle with animations, 1-step undo, auto-save |
| Othello | オセロ | 3-level CPU & 2-player modes, move guide, mid-game save, CPU record |
| QR Maker | QRコード | Generate and save QR codes for text, URLs, and Wi-Fi sharing (up to 20 items) |
| Metronome | メトロノーム | Tap BPM, time signatures, pendulum bar & frame flash, presets (up to 12) |
| Dice | サイコロ | D4–D100 in 2D, 3D rolling for D4/D6/D8, up to 4 dice at once, roll history |

Launcher features / ランチャーの機能:

- **Home screen:** switchable 1x1 / 2x2 / 3x3 layout with 32x32 dot-art icons, Wi-Fi strength (top left), clock (top right), slide animation (can be turned off)
- **Folders, reordering & app removal:** press the stick on the home screen or inside a folder to move apps into folders, rename or dissolve folders, swap icon positions, pin/unpin dock items, or uninstall apps (with a choice to keep or remove app data; protected apps are locked in `/data/home.json`)
- **App Store (`apps/store.py`):** dark-themed store UI with category tabs, keyword search, icons, download progress bar, updates, uninstall, default app restore from a catalog JSON (default `https://cdn.ke2.jp/file/catalog.json`; editable in Developer mode), and low-RAM loading (lazy keyboard import and temp-file JSON parsing)
- **Auto-scrolling text (Marquee, `launcher/marquee.py`):** long truncated labels scroll horizontally after resting the cursor on them
- Timer and stopwatch keep running in the background; the timer shows a pop-up when it ends
- Lock screen with a passcode (4 or 6 digits), optional lock on auto-sleep
- On-screen Japanese/English keyboard with a built-in help pop-up (`?` icon)
- **Control Center** (press Up on the home screen): brightness, Wi-Fi reconnect, NTP sync, auto-sleep time, plus a large clock and the date
- **Dock** (press Down on the home screen): Album, Settings, Sleep by default (4-character Japanese labels fit cleanly on one line); customizable with pinned apps and reorderable
- **Screenshots** (hold Y, then press A): saved to the device (up to 9, raw RGB565), from any screen
- **Album**: browse, preview, delete, and send screenshots to a phone or PC over a temporary Wi-Fi hotspot (QR codes for joining and for the page)
- Japanese text (Misaki Gothic 8x8, drawn at 16x16), changeable device name, and changeable theme color
- Developer mode (see below)
- ホーム画面で **Xボタン** を押すとスリープ（画面を消す）、**Yボタン長押し** で「戻る」

## Key concepts / 基本の考え方

- **One file = one app.** Put a `.py` file in `/apps` (or install from the Store) to add an app; delete it from the home menu, Store, or PC to remove it.
- **Apps only touch `ctx`.** (`screen`, `input`, `net`, `storage`, `time`, `power`, plus `timer`, `sw`, `loading`.) No direct pins, SPI, Wi-Fi, or secrets.
- **Offline-first.** The menu appears right away; Wi-Fi connects in the background.
- **AI-friendly spec.** Short rules and a checklist in [`docs/APP_SPEC.md`](docs/APP_SPEC.md).

## Target hardware / 対象

- Board: Raspberry Pi Pico 2 W / Pico 2 WH (RP2350, MicroPython **Pico 2 W** build)
- Display: Waveshare Pico-LCD-1.3 (240x240 IPS, joystick + 4 buttons)

## Install / 入れ方

1. Flash the MicroPython **Pico 2 W** build. Hold BOOTSEL, plug in USB, and copy the `.uf2` to the `RPI-RP2` drive. The drive disappears by itself after copying; that is normal.
2. In Thonny, set the interpreter to "MicroPython (Raspberry Pi Pico)".
3. Copy `config.example.py` to `config.py` and fill it in. Leave `WIFI_SSID = ""` and `WIFI_PASSWORD = ""` if you want to manage Wi-Fi only through the Settings app (and clear Wi-Fi cleanly on data reset). Do **not** delete `config.py` itself, as `main.py` imports it at boot.
4. Upload to the **device root `/`**: `main.py`, `config.py`, `launcher/`, `apps/`, `data/`, `assets/`.
5. Reset the board. The launcher starts automatically.

1. MicroPythonの**Pico 2 W用**ビルドを書き込みます。BOOTSELを押しながらUSBをつなぎ、`RPI-RP2` ドライブに `.uf2` をコピーします。コピーが終わるとドライブが自然に消えますが、正常です。
2. Thonnyのインタープリターを「MicroPython (Raspberry Pi Pico)」にします。
3. `config.example.py` を `config.py` にコピーして、値を書きます。Wi-Fiを設定アプリだけで管理したい（データ初期化時にWi-Fiも未設定へ戻したい）場合は、`WIFI_SSID = ""`・`WIFI_PASSWORD = ""` の空文字にしてください。`main.py` が起動時に読み込むため、**`config.py` ファイル自体は消さないでください**。
4. **ボードのルート `/`** に、`main.py`、`config.py`、`launcher/`、`apps/`、`data/`、`assets/` をアップロードします。
5. ボードをリセットします。ランチャーが自動で起動します。

> **Common mistake / よくある間違い:** uploading while the file pane is inside `/launcher` puts everything in the wrong folder. Check that the menu says "Upload to /".
> ファイルのパネルが `/launcher` の中にあるままアップロードすると、全部が違う場所に入ります。メニューが「Upload to /」になっているか確認してください。

## Controls / 操作

| Input | Action |
|---|---|
| Stick left / right (and up / down in 2x2, 3x3) | Move cursor / switch app or page |
| A | Open the selected app or folder |
| Stick press (home / folder / dock) | Open edit menu (move to folder, swap, dock pin/unpin, uninstall app) |
| Stick up (home screen, top row) | Open the Control Center |
| Stick down (home screen, bottom row) | Open the Dock |
| X (home screen) | Sleep (screen off) |
| Y long press (~0.6 s) | Back / leave the app |
| Hold Y, then press A | Take a screenshot (works on any screen) |
| B | Go up one level inside a screen / close folder |

**Album:** stick moves the cursor, A opens a preview, Y marks / unmarks a picture, X sends the marked pictures (or the one under the cursor) to a phone or PC, B goes back. On the send screens, follow the two QR codes: join the `MCU-XXXX` Wi-Fi, then open the page and save the pictures as PNG.

**Store:** stick left / right switches tabs (`すべて` / `ゲーム` / `ツール` / `管理`), up / down selects an app, A opens details, X searches by keyword, stick press opens the store menu (reload catalog / restore defaults / clear search), B goes back.

## Developer mode / 開発者モード

In Settings, open the Info tab and press A on the **Build** row 7 times. A "Dev" tab appears with: releasing RAM (garbage collection), editing internal files on the device, changing the Store catalog URL, and resetting the Store URL to default. Editing files can break the launcher; keep a copy. (Data reset is in the Settings tab: it clears `/data/`, `/shots/`, and non-default apps while keeping default apps. Note that if Wi-Fi credentials are written in `/config.py`, the device falls back to them after reset unless those fields are left empty.)

設定アプリの「情報」タブで、「ビルド」の行で A を7回押すと、「開発」タブが出ます。RAM解放、内部ファイルの書き換え、ストアURLの変更、ストアURLの初期化ができます。ファイルを書き換えるとランチャーが動かなくなることがあるので、控えを取っておいてください。（データ初期化は「設定」タブにあり、デフォルトアプリを残したまま `/data/`・`/shots/`・追加アプリを消去して再起動します。なお、`/config.py` にWi-Fi情報が書かれている場合は再起動後にそちらへフォールバックされるため、初期化時にWi-Fiもリセットしたい場合は `config.py` 側のWi-Fi欄を空にして運用してください。）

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
/data/              Saved settings, layout, store metadata, and app data (JSON, gitignored) / 保存先（Git管理外）
/shots/             Screenshots, created on the device (up to 9 files) / スクリーンショット（ボード上に自動作成）
/assets/            font.bin (Japanese bitmap font), credits.txt
/docs/              Specifications / 仕様書
```

## Security notes / セキュリティの注意

- `config.py` and everything in `/data/` (`settings.json` etc.) are in `.gitignore`. **Never commit them.** They contain your Wi-Fi password, server token, and passcode.
- Wi-Fi password and passcode set in the Settings app are stored on the device as **plain text** in `/data/settings.json`. The passcode is a convenience lock, not strong protection: anyone who connects the device to a PC can read the file.
- The App Store downloads `.py` files from the configured catalog URL and runs them as MicroPython code without signature verification. Only use a catalog server you trust.
- Screenshots are stored unencrypted in `/shots/`, and may show anything that was on the screen (for example the Wi-Fi password field). Delete them in the Album when you no longer need them.
- The Album's send feature starts a temporary Wi-Fi hotspot with a random name (`MCU-XXXX`) and a random 8-digit password. The page itself has no login, so anyone who joins the hotspot during a transfer can download the selected pictures. Close the transfer screen when you are done.
- `config.py` と `/data/` の中身（`settings.json` など）は、`.gitignore` に入っています。**絶対にコミットしないでください。** Wi-Fiのパスワード、サーバーのトークン、パスコードが入っています。
- 設定アプリで入れたWi-Fiのパスワードとパスコードは、`/data/settings.json` に**平文で**保存されます。パスコードは、手軽なロックであって、強い保護ではありません。ボードをPCにつなげば、中身は読めます。
- アプリストアは、設定されたカタログURLから `.py` ファイルをダウンロードし、署名検証なしでMicroPythonコードとして実行します。信頼できるカタログサーバーのみを指定してください。
- スクリーンショットは、暗号化されずに `/shots/` に保存されます。画面に出ていたもの（例：Wi-Fiのパスワードの入力欄）が、そのまま写ることがあります。不要になったら、アルバムで消してください。
- アルバムの転送機能は、ランダムな名前（`MCU-XXXX`）とランダムな8桁のパスワードの、一時的なWi-Fiホットスポットを立ち上げます。ページ自体にログインはないので、転送中にホットスポットへ入った人は、選んだ画像を保存できます。終わったら、転送画面を閉じてください。

## Changes / 変更履歴

**v1.6 (`MCU.261206.002`, 2026-12-06)**
- Added App Store (`apps/store.py`): dark Google Play-inspired layout, category tabs, keyword search, 32x32 icons, download progress bar, install/update/uninstall (keep or delete app data), default app restore, custom catalog URL in Developer mode
- Reduced Store peak RAM usage (`ENOMEM` mitigation): lazy-import and release `launcher.keyboard` on search, stream catalog downloads to `/data/_catalog.tmp` and parse JSON after closing TLS and running `gc.collect()`
- Added home screen grid modes (1x1 / 2x2 / 3x3), folders (create/move/rename/dissolve), icon reordering, dock customization (widened dock cards so 4-character Japanese labels like アルバム / スリープ fit on one line without scrolling), and app uninstall from the home/folder edit menu (`/data/home.json`)
- Added auto-scrolling marquee (`launcher/marquee.py`) across launcher and apps (home, store, settings, memo, QR maker, metronome, weather)
- Added Othello (`apps/othello.py`), QR Maker (`apps/qr_maker.py`), Metronome (`apps/metronome.py`), and Dice (`apps/dice.py`)
- Added customizable device name in Settings and updated data reset to preserve default apps while removing non-default apps, `/data/`, and `/shots/`

**v1.4 (`MCU.261203.005.S`, 2026-12-03)**
- Control Center (Up on the home screen): brightness, Wi-Fi reconnect, NTP sync, auto-sleep time
- Dock (Down on the home screen): Album, Settings, Sleep
- Screenshots: hold Y, then press A; saved to `/shots/` (up to 9 files)
- Album (`launcher/album.py`): grid, preview, delete, multi-select, and transfer over a temporary Wi-Fi hotspot with QR codes (`launcher/qrcode.py`); the page converts pictures to PNG in the browser
- Partial screen updates (`Screen.show_rows()`) for smoother small changes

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
