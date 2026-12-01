# MCULauncher

> **Status: Draft (Pre-hardware)**
> 追記 ver. 1.1 : 2026/12/02 1:20⇩<br>
> 変更点<br>
> ・アプリを時計､設定のみに<br>
> ・ﾆﾎﾝｺﾞフォント(美咲)<br>
> ・SVGを指定の方法で文字列にしアイコンと使用<br>
> ・時計アプリにタイマー､ストップウォッチ追加<br>
> ・WiFiかえれるように<br>
> ・明るさ､自動スリープ秒数の設定変更可能に<br>
> ・RAM空き､保存容量空き､WiFi､IP､Ver､稼働時間の詳細が見えるように<br>
> ・ホーム画面でYキーをおすとスリープに<br>
> ・時刻を右上､WiFiの強さを左上に出すように<br>
> ・ホーム画面移動時にアニメーションを付けた<br>
> 以上↑<br>
>  
> Not yet verified on real hardware. Specifications, file layouts, and APIs may change.
> The code in this repository has **not been run on real hardware yet.** Pin numbers, the display init sequence, and the font are unverified.

A minimal, single-file app launcher for **Raspberry Pi Pico 2 W (WH)** and **Waveshare Pico-LCD-1.3**, designed so that both humans and AI can write apps by reading a single specification document.

Raspberry Pi Pico 2 W（WH）と Waveshare Pico-LCD-1.3 向けのシンプルなランチャーシステムです。1つの仕様書を読むだけで、人間でもAIでも「1ファイル = 1アプリ」を書けることを目指しています。

<!-- TODO: Add hardware photo / menu demo GIF after real-device verification -->

## Key Concepts

- **One file = one app:** Drop a single `.py` file into `/apps` to add an app; delete it to remove.
- **Minimal `ctx` API:** Apps only touch `ctx` (`screen`, `input`, `net`, `storage`, `time`, `power`) — no direct pins, SPI, Wi-Fi, or secrets.
- **Offline-first boot:** The launcher shows the menu immediately without blocking on Wi-Fi.
- **AI-friendly spec:** Clear rules, explicit constraints, and a pre-finish checklist in `docs/APP_SPEC.md`.

## Target Hardware

- **Board:** Raspberry Pi Pico 2 W / Pico 2 WH (RP2350, MicroPython Pico 2 W build)
- **Display:** Waveshare Pico-LCD-1.3 (240x240 IPS LCD, joystick + 4 buttons)

## Documentation

| Document | Audience | Description |
|---|---|---|
| [docs/APP_SPEC.md](docs/APP_SPEC.md) | App authors (Human / AI) | Minimal API & rules to write an app (English) |
| [docs/APP_SPEC.ja.md](docs/APP_SPEC.ja.md) | App authors (Human / AI) | アプリ作成向けの仕様書・ルール（日本語） |
| [docs/LAUNCHER_DESIGN.md](docs/LAUNCHER_DESIGN.md) | Launcher developers | Internal architecture & hardware verification plan (Japanese) |

## Planned Device Layout

```text
/main.py            Entry point (starts the launcher)
/launcher/          Core modules (display, inputs, net, power, storage, menu, ctx)
/config.py          Wi-Fi, server URL, token, timeouts (gitignored)
/config.example.py  Template for config.py
/apps/              User apps (one .py file per app)
/data/              Per-app JSON storage
/assets/            Bitmap fonts and built-in icons
```

## Install

1. Flash the MicroPython **Pico 2 W** build (hold BOOTSEL, plug in USB, drop the `.uf2`).
2. Copy `config.example.py` to `config.py` and fill it in.
3. Copy `main.py`, `config.py`, `launcher/`, `apps/`, `data/` to the device root (Thonny, `mpremote`, etc.).
4. Reset the board.

## Trademark

Raspberry Pi is a trademark of Raspberry Pi Ltd. This project is not affiliated with or endorsed by Raspberry Pi Ltd.

Raspberry Piは、Raspberry Pi Ltdの商標です。このプロジェクトは、Raspberry Pi Ltdとは関係がなく、承認も受けていません。
