# MCULauncher App Specification (v0.6 / tested on one device)

> **Status:** Matches launcher v1.6 (build `MCU.261205.010.S`). Display, buttons, menu, and Wi-Fi HTTP requests have been tried on real hardware; network timing, free RAM, and battery use have not been measured yet. Function names, numbers, and rules may still change.
> Project name: **MCULauncher** (repository: `mcu-launcher`). Raspberry Pi is a trademark of Raspberry Pi Ltd; this project is not affiliated with or endorsed by Raspberry Pi Ltd.

Read only this document and write **one `.py` file** at `/apps/<app_name>.py`. Do not read or modify the launcher. (日本語版: [APP_SPEC.ja.md](APP_SPEC.ja.md))

## Target & Placement

- **Hardware:** Raspberry Pi Pico 2 W (RP2350, MicroPython Pico 2 W build) + Waveshare Pico-LCD-1.3 (240x240, joystick + 4 buttons).
- **Execution model:** One app runs at a time. When `run(ctx)` returns, the launcher shows the menu again.
- **File layout:**
  - `/main.py` — launcher (do not edit)
  - `/config.py` — Wi-Fi, server URL, token (do not read or hardcode in apps)
  - `/apps/<name>.py` — one file = one app (copy or install via Store to add; delete via home edit menu, Store, or PC to remove; files starting with `_` are ignored)

## Required App Interface

- `NAME: str` — menu label. On the 1x1 home screen it is drawn at `size=2`, so up to 7 full-width (Japanese) or 15 half-width (ASCII) characters fit cleanly; longer names fall back to `size=1` and auto-scroll (marquee) when selected (2x2 and 3x3 grid modes also truncate and marquee long names). Write it as a plain string literal on one line (`NAME = "Clock"`); the launcher reads it from the file text without importing the app.
- `ICON: str` — optional dot-art icon, also a plain one-line string literal: `"<w>x<h>:<hex>"`. The data is 1 bit per pixel, rows from top to bottom, each row padded to whole bytes, most significant bit first (leftmost pixel). Up to 64x64; **32x32 is recommended** (128 bytes = 256 hex characters). Smaller icons are scaled up by whole numbers to fit a 64x64 area on 1x1 (and 32x32 on 2x2/3x3 grids, dock, and Store cards). Omit `ICON` to get a framed first letter of `NAME`.
- `def run(ctx) -> None` — sole entry point. **Do not execute code at import time.**

## Allowed Imports & Constraints

- **Allowed imports:** MicroPython standard modules (`time`, `json`, `random`, `math`, `gc`) only. Built-in apps such as Settings also import launcher internals; third-party apps must not.
- **Prohibited:** Direct access to pins, SPI, or Wi-Fi; secrets in apps; raw RGB565 integers; blocking waits longer than 100 ms (except `ctx.net` and `ctx.loading` callers noted below).
- **Memory (provisional):** Total chip SRAM is 520 KB, but a full-screen frame buffer (`240 x 240 x 2` bytes, ~112.5 KB), MicroPython, the Wi-Fi driver, and the launcher leave much less for apps. Keep any single allocation under ~50 KB (to be finalized after measuring free RAM; the Info tab in Settings shows it). Free large objects before returning. The launcher runs `gc.collect()` before and after each app.
- **Errors:** Uncaught exceptions are caught by the launcher (it shows an error screen and returns to the menu). Still handle `None` from network and time calls yourself.

## `ctx` API Reference

The only API an app may use.

### `ctx.screen` (240x240 Display)

| Member / Method | Specification |
|---|---|
| `width`, `height` | `240`, `240` |
| `BLACK`, `WHITE`, `RED`, `GREEN`, `BLUE` | Built-in color constants. `GREEN` is the user's **theme color** (default `#00FF00`), so use it for accents and selection |
| `rgb(r, g, b) -> Color` | 0–255 per channel. Returns an opaque color value (compare for equality only; do not do arithmetic or write raw RGB565 numbers; ST7789 byte order is handled by the launcher) |
| `clear(color=BLACK)` | Fill frame buffer |
| `text(s, x, y, color=WHITE, size=1)` | Draw text; `(x, y)` is top-left of the first character cell. No wrapping; clipped at screen edge |
| `text_width(s, size=1) -> int` | Width of `s` in pixels. Use for centering/alignment instead of hardcoding widths |
| `rect(x, y, w, h, color, fill=False)` | Draw rectangle |
| `bitmap(w, h, data, x, y, color=WHITE, scale=1)` | Draw a 1-bit image in one color. `data` is `bytes` or a hex string (same layout as `ICON`). `scale` enlarges each pixel to `scale x scale`. Off-screen parts are clipped |
| `show()` | Push frame buffer to display. Redraw only when something changes |
| `show_rows(y, h)` | Push only `h` rows starting at row `y` (faster for small changes). It does not draw the timer pop-up; use `show()` for normal redraws |

**Text metrics:** At `size=1`, half-width (ASCII) is `8 x 16 px` and full-width (Japanese) is `16 x 16 px`. `size=N` multiplies both width and height by `N`.

| `size` | Half-width chars / line | Full-width chars / line | Lines / screen |
|---|---|---|---|
| 1 | 30 | 15 | 15 |
| 2 | 15 | 7 | 7 |
| 3 | 10 | 5 | 5 |

**Font:** Full-width characters come from the Misaki Gothic 8x8 bitmap font (drawn at double size, JIS X 0208 level, about 6,900 glyphs); ASCII uses MicroPython's built-in 8x8 font stretched to 8x16. A character that is not in the font is drawn as an empty box. Text is not anti-aliased, and half-width and full-width look slightly different in weight.

### `ctx.input` (Controls)

- **`poll() -> str | None`**: Non-blocking in normal use. Returns the oldest queued event (queue holds up to 8; new events are dropped when full), or `None`.
- **Polling requirement:** Buttons are read **only inside `poll()`**. Presses starting and ending between calls can be missed, so call `poll()` every 20–50 ms.
- **Trigger model:** Edge-triggered: fires once on press. There are no release events. The four stick directions (`"up"`, `"down"`, `"left"`, `"right"`) **auto-repeat** while held (first repeat after about 0.55 s, then about every 0.13 s).
- **Events:** `"up"`, `"down"`, `"left"`, `"right"`, `"press"` (stick press), `"a"`, `"b"`, `"x"`, `"y"`, `"back"`, `"wake"`.
- **`"back"`:** A long press (about 0.6 s) of the **Y** button. It always means "leave the app": return from `run` promptly. A short press of Y fires `"y"` on release instead. Use `"b"` to go up one level inside sub-screens.
- **Reserved combination (screenshot):** Holding **Y** and pressing **A** (within about 0.6 s of pressing Y) takes a screenshot on any screen. The launcher consumes that A press, and the Y press is delivered neither as `"y"` nor as `"back"`. Apps cannot use Y+A for their own purposes.
- **`"wake"`:** Delivered after the screen was turned back on from sleep, or after the user unlocked the device. The press that woke the screen is **consumed** (it is not delivered as a normal event). On `"wake"`, **redraw the whole screen** and refresh anything time-dependent. While the lock screen is shown, `poll()` does not return until the user has unlocked, then returns `"wake"`.
- **`"x"`:** On the home screen, X puts the device to sleep. Inside an app, X is a normal event.

### `ctx.net` (Network)

| Method | Specification |
|---|---|
| `connected() -> bool` | `True` if Wi-Fi is connected (returns immediately) |
| `post_json(path, data) -> Any \| None` | POST `data` (`dict`) to `SERVER_URL + path`. Returns parsed JSON, or `None` on failure/timeout |
| `get_json(path) -> Any \| None` | GET and parse JSON. Returns `None` on failure/timeout |

- **Blocking & timeout:** Both calls block until completion or timeout. Timeout is set by the launcher (provisional: 5 seconds **per network step**; DNS + TLS can make one call take 6–8 seconds, and a Wi-Fi library that ignores the timeout can make it longer).
- **Input during calls:** Input is **not read** while blocked; button presses during a call (including `"back"`) are **lost**, not queued.
- **Required pattern:** Show a "sending" screen **before** calling `post_json` / `get_json`: either draw your own and call `show()`, or call `ctx.loading("...")`. Empty JSON such as `{}` is a valid success, so always check `is not None` (never truthiness).

**System-oriented methods** (used by the Settings app; ordinary apps rarely need them; blocking calls lose input while running):

| Method | Specification |
|---|---|
| `scan_wifi() -> list[(ssid, rssi, auth)]` | Scan nearby access points, strongest first. Takes a few seconds |
| `connect_now(ssid, password, timeout_ms=10000) -> bool` | Connect now and wait up to `timeout_ms`. The credentials are kept for reconnects |
| `sync_time() -> bool` | Sync the clock with NTP now |
| `set_hostname(name)` | Update the device hostname (ASCII names only) |
| `current_ssid() -> str`, `wifi_state() -> "ok" \| "off"`, `wifi_rssi() -> int \| None`, `wifi_bars() -> 0..4` | Quick status (return immediately) |

### `ctx.storage` (Persistent Storage)

- **`load(key, default=None) -> Any`**: Read a JSON-compatible value scoped to this app. Lists and dicts are returned as copies.
- **`save(key, value) -> None`**: Write a JSON-compatible value. **Call only when the value has changed** (never every loop, to prevent flash wear). The launcher also skips identical writes. One app can store up to about 32 KB (32,768 bytes) in total; larger data raises `ValueError`.
- Data is plain text in `/data/<app>.json`. Do not store secrets you would not want read from a PC. When the user uninstalls an app from the Store or home edit menu, they can choose to keep or delete its saved data.

### `ctx.time` (Clock)

- **`now() -> tuple[int, ...] | None`**: `(year, month, day, hour, minute, second)` in JST. Returns `None` until the launcher has synced the clock; always check for `None`.

### `ctx.power` (Backlight & Idle)

- The launcher turns off the backlight after inactivity (the user sets the time in Settings; default 60 seconds, `0` means never). The app keeps running while the screen is off. The waking press is consumed and replaced by a `"wake"` event (see `ctx.input`).
- **`keep_awake(on: bool)`**: `True` keeps the backlight on while running (for clocks/timers). Automatically reset to `False` when `run` returns.
- **`screen_on() -> bool`**: `True` while the backlight is on. Skip redraws when `False`.
- **For settings-type apps only:** `get_brightness() -> int` / `set_brightness(pct)` (10–100) and `get_idle_seconds() -> int` / `set_idle_seconds(seconds)`. Normal apps should not change the user's settings.
- If "lock on auto-sleep" is on (the default), waking the device shows the lock screen first: press A, then enter the passcode if one is set. The launcher handles this inside `poll()`.
- No power-off or deep-sleep API.

### `ctx.timer` and `ctx.sw` (Shared background timer and stopwatch)

One timer and one stopwatch are shared by all apps and keep running when you leave an app. The launcher shows their state at the bottom of the 1x1 home screen (or top center in 2x2/3x3 grid mode), and draws a pop-up over any screen when the timer ends.

| Object | Members |
|---|---|
| `ctx.timer` | `duration_ms`, `running`, `alarm_at` (`None` unless the alarm is showing), `set_duration(ms)`, `start()`, `pause()`, `toggle()`, `reset()`, `remaining_ms()`, `dismiss_alarm() -> bool` |
| `ctx.sw` | `running`, `start()`, `pause()`, `toggle()`, `reset()`, `current_ms()` |

The pop-up is drawn automatically inside `show()`; apps do not draw it. Pressing any button dismisses it.

### `ctx.loading(msg="loading...", sync=False)`

Clears the screen and shows a loading icon with `msg` (centered, `size=1`), then calls `show()`. It is a static picture, not an animation (a blocking call cannot animate). Use it right before a blocking call (`ctx.net`, `scan_wifi`, ...). `sync=True` shows a "sync" icon instead. It also counts as activity, so the backlight does not turn off at that moment.

## Core Rules & Pre-Finish Checklist

1. **No blocking in the app loop:** Call `ctx.input.poll()` with at most `time.sleep_ms(20)` per iteration (never longer than 100 ms). For longer waits (e.g., 800 ms), use `time.ticks_add()` / `time.ticks_diff()` while continuing to poll. Only the network calls and the system-oriented methods may block.
2. **Always honor `"back"`:** Return from `run` immediately when received.
3. **Redraw on `"wake"` and on change** (and skip redraws when `ctx.power.screen_on()` is `False`).

- [ ] Defines `NAME` and `run(ctx)`, with nothing running at import time
- [ ] `NAME` (and `ICON`, if any) are plain one-line string literals
- [ ] Polls `ctx.input.poll()` in the loop and returns promptly on `"back"`
- [ ] Redraws everything on `"wake"`
- [ ] No single wait longer than 100 ms (uses `time.ticks_ms()` helpers for longer waits)
- [ ] Shows a "sending" screen (own drawing + `show()`, or `ctx.loading()`) before every network call
- [ ] Checks network results with `is not None`
- [ ] Checks `ctx.time.now()` for `None` before use
- [ ] Calls `ctx.storage.save()` only when the value has changed
- [ ] Uses `ctx.screen.rgb()` or constants (no raw RGB565 numbers)
- [ ] Uses `text_width()` and the text metrics table for layout
- [ ] No direct pin, SPI, or Wi-Fi code, no secrets, and only allowed imports

## Examples

### Minimal Example

```python
import time

NAME = "Hello"


def draw(ctx):
    s = ctx.screen
    s.clear()
    s.text("Hello", 80, 110, s.WHITE, 2)
    s.show()


def run(ctx):
    draw(ctx)
    while True:
        e = ctx.input.poll()
        if e == "back":
            return
        if e == "wake":
            draw(ctx)
        time.sleep_ms(20)
```

### Choose a Preset Message and Send It

```python
import time

NAME = "送信"
PRESETS = ["帰宅", "今から行く", "ありがとう"]


def draw(ctx, index):
    s = ctx.screen
    s.clear()
    for i, p in enumerate(PRESETS):
        color = s.GREEN if i == index else s.WHITE
        s.text(p, 20, 40 + i * 40, color, 2)
    s.show()


def draw_message(ctx, msg):
    s = ctx.screen
    s.clear()
    x = (s.width - s.text_width(msg, 2)) // 2
    s.text(msg, x, 110, s.WHITE, 2)
    s.show()


def run(ctx):
    index = 0
    result_until = None
    draw(ctx, index)
    while True:
        e = ctx.input.poll()
        if e == "back":
            return
        if e == "wake":
            draw(ctx, index)

        if result_until is not None:
            if time.ticks_diff(time.ticks_ms(), result_until) >= 0:
                result_until = None
                draw(ctx, index)
        elif e == "down":
            index = (index + 1) % len(PRESETS)
            draw(ctx, index)
        elif e == "up":
            index = (index - 1) % len(PRESETS)
            draw(ctx, index)
        elif e == "press":
            ctx.loading("送信中...")
            res = ctx.net.post_json("/send", {"text": PRESETS[index]})
            draw_message(ctx, "OK" if res is not None else "NG")
            result_until = time.ticks_add(time.ticks_ms(), 800)

        time.sleep_ms(20)
```

## Open Decisions

- Real free RAM with the launcher running and the final single-allocation limit
- Final network timeout and whether `"back"` should cancel pending calls
- Exposing text input, passcode entry, and marquee helpers in `ctx` (today `launcher.keyboard`, `launcher.lock`, and `launcher.marquee` are launcher internals imported directly by built-in apps)
- Whether to read buttons from a background timer so presses during `ctx.net` calls are queued instead of lost
- Whether `ctx.power` brightness/idle control should be split into a separate "system" API
- Encrypting or hashing the stored Wi-Fi password and passcode
- Deep sleep and battery operation (after measuring current)
- UI language switching (Japanese is the default; English is planned)
