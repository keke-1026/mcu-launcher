# MCULauncher App Specification (Draft v0.2.1 / Pre-hardware)

> **Status: Draft.** Not yet verified on real hardware. Function names, numbers, and rules may change.
> Project name: **MCULauncher** (repository: `mcu-launcher`). Raspberry Pi is a trademark of Raspberry Pi Ltd; this project is not affiliated with or endorsed by Raspberry Pi Ltd.

Read only this document and write **one `.py` file** at `/apps/<app_name>.py`. Do not read or modify the launcher. (日本語版: [APP_SPEC.ja.md](APP_SPEC.ja.md))

## Target & Placement

- **Hardware:** Raspberry Pi Pico 2 W (RP2350, MicroPython Pico 2 W build) + Waveshare Pico-LCD-1.3 (240x240, joystick + 4 buttons).
- **Execution model:** One app runs at a time. When `run(ctx)` returns, the launcher shows the menu again.
- **File layout:**
  - `/main.py` — launcher (do not edit)
  - `/config.py` — Wi-Fi, server URL, token (do not read or hardcode in apps)
  - `/apps/<name>.py` — one file = one app (copy to add, delete to remove; files starting with `_` are ignored)

## Required App Interface

- `NAME: str` — menu label (up to 4 Japanese full-width chars / 8 ASCII chars)
- `ICON: str` — optional built-in icon name (omit for default)
- `def run(ctx) -> None` — sole entry point. **Do not execute code at import time.**

## Allowed Imports & Constraints

- **Allowed imports:** MicroPython standard modules (`time`, `json`, `random`, `math`, `gc`) only.
- **Prohibited:** Direct access to pins, SPI, or Wi-Fi; secrets in apps; raw RGB565 integers; blocking waits longer than 100 ms (except `ctx.net`).
- **Memory (provisional):** Total chip SRAM is 520 KB, but a full-screen frame buffer (`240 x 240 x 2` bytes, ~112.5 KB), MicroPython, Wi-Fi driver, fonts, and the launcher leave much less for apps. Keep any single allocation under ~50 KB (to be finalized after measuring `gc.mem_free()` on hardware). Free large objects before returning. The launcher runs `gc.collect()` before and after each app.
- **Errors:** Uncaught exceptions are caught by the launcher (shows an error screen and returns to the menu). Still handle `None` from network and time calls yourself.

## `ctx` API Reference

The only API an app may use.

### `ctx.screen` (240x240 Display)

| Member / Method | Specification |
|---|---|
| `width`, `height` | `240`, `240` |
| `BLACK`, `WHITE`, `RED`, `GREEN`, `BLUE` | Built-in color constants |
| `rgb(r, g, b) -> Color` | 0–255 per channel. Returns an opaque color value (compare for equality only; do not do arithmetic or write raw RGB565 numbers; ST7789 byte order is handled by the launcher) |
| `clear(color=BLACK)` | Fill frame buffer |
| `text(s, x, y, color=WHITE, size=1)` | Draw text; `(x, y)` is top-left of the first character cell. No wrapping; clipped at screen edge |
| `text_width(s, size=1) -> int` | Width of `s` in pixels. Use for centering/alignment instead of hardcoding widths |
| `rect(x, y, w, h, color, fill=False)` | Draw rectangle |
| `show()` | Push frame buffer to display. Redraw only when something changes |

**Text metrics (provisional, depends on font choice):** At `size=1`, half-width (ASCII) is `8 x 16 px` and full-width (Japanese) is `16 x 16 px`. `size=N` multiplies both width and height by `N`.

| `size` | Half-width chars / line | Full-width chars / line | Lines / screen |
|---|---|---|---|
| 1 | 30 | 15 | 15 |
| 2 | 15 | 7 | 7 |
| 3 | 10 | 5 | 5 |

**Font status:** the launcher currently ships only a placeholder font (ASCII, 8 x 16 px). Japanese characters are drawn as empty boxes until a Japanese bitmap font is installed (see Open Decisions). Write apps against the metrics above anyway.

### `ctx.input` (Controls)

- **`poll() -> str | None`**: Non-blocking. Returns the oldest queued event (queue holds up to 8; new events are dropped when full), or `None`.
- **Polling requirement:** Buttons are read **only inside `poll()`**. Presses starting and ending between calls can be missed, so call `poll()` every 20–50 ms.
- **Trigger model:** Edge-triggered (fires once on press / stick push). No auto-repeat and no release events in v0.
- **Events:** `"up"`, `"down"`, `"left"`, `"right"`, `"press"` (stick press), `"a"`, `"b"`, `"x"`, `"y"`, `"back"`.
- **Navigation:** `"back"` always exits the app (return from `run` promptly). Use `"b"` to go up one level inside sub-screens. If `"back"` shares a physical button via long press, the short-press event fires on release instead of press (provisional).

### `ctx.net` (Network)

| Method | Specification |
|---|---|
| `connected() -> bool` | `True` if Wi-Fi is connected (returns immediately) |
| `post_json(path, data) -> Any \| None` | POST `data` (`dict`) to `SERVER_URL + path`. Returns parsed JSON, or `None` on failure/timeout |
| `get_json(path) -> Any \| None` | GET and parse JSON. Returns `None` on failure/timeout |

- **Blocking & timeout:** Both calls block until completion or timeout. Timeout is set by the launcher (provisional: 5 seconds **per network step**; DNS + TLS can make one call take 6–8 seconds).
- **Input during calls:** Input is **not read** while blocked; button presses during a call (including `"back"`) are **lost**, not queued.
- **Required pattern:** Draw a "sending" screen and call `show()` **before** calling `post_json` / `get_json`. Empty JSON such as `{}` is a valid success, so always check `is not None` (never truthiness).

### `ctx.storage` (Persistent Storage)

- **`load(key, default=None) -> Any`**: Read a JSON-compatible value scoped to this app.
- **`save(key, value) -> None`**: Write a JSON-compatible value. **Call only when the value has changed** (never every loop, to prevent flash wear).

### `ctx.time` (Clock)

- **`now() -> tuple[int, ...] | None`**: `(year, month, day, hour, minute, second)` in JST. Returns `None` until the launcher has synced the clock; always check for `None`.

### `ctx.power` (Backlight & Idle)

- The launcher turns off the backlight after inactivity (provisional: 60 seconds). Any button press wakes it, and **that waking press is consumed** (not delivered to the app).
- **`keep_awake(on: bool)`**: `True` keeps the backlight on while running (for clocks/timers). Automatically reset to `False` when `run` returns.
- **`screen_on() -> bool`**: `True` while the backlight is on. The app keeps running while off; skip redraws when `False`.
- No power-off or deep-sleep API in v0.

## Core Rules & Pre-Finish Checklist

1. **No blocking in the app loop:** Call `ctx.input.poll()` with at most `time.sleep_ms(20)` per iteration (never longer than 100 ms). For longer waits (e.g., 800 ms), use `time.ticks_add()` / `time.ticks_diff()` while continuing to poll. Only `ctx.net.post_json` / `get_json` may block.
2. **Always honor `"back"`:** Return from `run` immediately when received.
3. **Redraw only on change** (and skip redraws when `ctx.power.screen_on()` is `False`).

- [ ] Defines `NAME` and `run(ctx)`, with nothing running at import time
- [ ] Polls `ctx.input.poll()` in the loop and returns promptly on `"back"`
- [ ] No single wait longer than 100 ms (uses `time.ticks_ms()` helpers for longer waits)
- [ ] Draws a "sending" screen and calls `show()` before every network call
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

def run(ctx):
    s = ctx.screen
    s.clear()
    s.text("Hello", 80, 110, s.WHITE, 2)
    s.show()
    while True:
        if ctx.input.poll() == "back":
            return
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
            draw_message(ctx, "送信中...")
            res = ctx.net.post_json("/send", {"text": PRESETS[index]})
            draw_message(ctx, "OK" if res is not None else "NG")
            result_until = time.ticks_add(time.ticks_ms(), 800)

        time.sleep_ms(20)
```

## Open Decisions (To Settle on Real Hardware)

- Japanese bitmap font choice and character coverage (determines final text metrics)
- Physical button mapping for `"back"` (long press candidate)
- Real free RAM (`gc.mem_free()` with launcher running) and final single-allocation limit
- Final network timeout value and whether `"back"` should cancel pending calls
- Whether `ctx.input` adds directional auto-repeat or `held(name)`
- Whether `ctx.screen` adds an icon-drawing helper
- Idle backlight timeout, waking-press consumption behavior, and deep sleep (after battery current measurement)
- Whether to move button polling to a background timer interrupt so presses during `ctx.net` calls are queued instead of lost
