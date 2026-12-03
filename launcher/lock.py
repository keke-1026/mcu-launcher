import time
from launcher.ctx import ICON_BACKSPACE_HEX
from launcher.net import DEFAULT_DEVICE_NAME
from launcher.storage import Storage

ICON_LOGIN_HEX = "000000000000000000000000000000000000ffe00000fff00000fff0000000700000007000000070000e0070000f0070000780700003c0700003e0700fffe0700ffff0700003e0700003c07000078070000f0070000e00700000007000000070000000700000fff00000fff00000ffe000000000000000000000000000000000"

WEEKDAYS = ("月", "火", "水", "木", "金", "土", "日")

KEYPAD = (
    ("1", "2", "3"),
    ("4", "5", "6"),
    ("7", "8", "9"),
    ("del", "0", "ok"),
)

_manual_sleep = False
_auto_sleep_lock = True
_last_screen_on = True
_locked = False
_unlocking = False
_just_unlocked = False
_raw_poll = None


def set_raw_poll(fn):
    global _raw_poll
    _raw_poll = fn


def _poll(ctx):
    if _raw_poll is not None:
        return _raw_poll()
    return ctx.input.poll()


def set_auto_sleep_lock(enabled):
    global _auto_sleep_lock
    _auto_sleep_lock = bool(enabled)


def notify_manual_sleep():
    global _manual_sleep
    _manual_sleep = True


def is_locked():
    return _locked


def is_unlocking():
    return _unlocking


def consume_unlocked():
    global _just_unlocked
    if _just_unlocked:
        _just_unlocked = False
        return True
    return False


def on_sleep(ctx):
    global _manual_sleep, _locked
    if _manual_sleep:
        _manual_sleep = False
        _locked = True
        return
    if _auto_sleep_lock:
        _locked = True


def sync_screen_state(ctx):
    global _last_screen_on
    is_on = ctx.power.screen_on()
    if _last_screen_on and not is_on:
        on_sleep(ctx)
    _last_screen_on = is_on


def _weekday(y, m, d):
    if m < 3:
        y -= 1
        m += 12
    w = (y + y // 4 - y // 100 + y // 400 + (13 * m + 8) // 5 + d) % 7
    return WEEKDAYS[(w + 6) % 7]


def _draw_wifi(s, bars):
    dim = s.rgb(70, 70, 70)
    heights = (4, 7, 10, 13)
    for i in range(4):
        bh = heights[i]
        col = s.WHITE if i < bars else dim
        s.rect(8 + i * 5, 20 - bh, 3, bh, col, True)
    if bars == 0:
        for d in range(5):
            s.rect(29 + d, 14 + d, 2, 2, s.RED, True)
            s.rect(33 - d, 14 + d, 2, 2, s.RED, True)


def _get_device_name():
    name = Storage("settings").load("device_name", DEFAULT_DEVICE_NAME)
    if isinstance(name, str) and name.strip():
        return name.strip()
    return DEFAULT_DEVICE_NAME


def _fit_text(s, text, max_w):
    if s.text_width(text, 1) <= max_w:
        return text
    ell = "..."
    ew = s.text_width(ell, 1)
    out = ""
    w = 0
    for ch in text:
        cw = s.text_width(ch, 1)
        if w + cw + ew > max_w:
            break
        out += ch
        w += cw
    return out + ell


def get_passcode():
    code = Storage("settings").load("passcode", None)
    if isinstance(code, str) and len(code) in (4, 6) and code.isdigit():
        return code
    return None


def draw_login_screen(ctx):
    s = ctx.screen
    s.clear()
    _draw_wifi(s, ctx.net.wifi_bars())

    dev_name = _fit_text(s, _get_device_name(), 184)
    s.text(dev_name, 234 - s.text_width(dev_name, 1), 6, s.rgb(190, 190, 190), 1)

    t = ctx.time.now()
    if t is None:
        hm = "--:--"
        dt = "時刻未同期"
    else:
        hm = "%02d:%02d" % (t[3], t[4])
        wd = _weekday(t[0], t[1], t[2])
        dt = "%04d/%02d/%02d (%s)" % (t[0], t[1], t[2], wd)

    s.text(hm, (240 - s.text_width(hm, 4)) // 2, 46, s.WHITE, 4)
    s.text(dt, (240 - s.text_width(dt, 1)) // 2, 118, s.rgb(190, 190, 190), 1)

    bg = ctx.timer.status_text() or ctx.sw.status_text()
    if bg:
        col = s.RED if ctx.timer.alarm_at is not None else s.GREEN
        s.text(bg, (240 - s.text_width(bg, 1)) // 2, 142, col, 1)

    bw, bh = 138, 40
    bx = (240 - bw) // 2
    by = 168
    s.rect(bx, by, bw, bh, s.rgb(35, 55, 40), True)
    s.rect(bx, by, bw, bh, s.GREEN, False)

    label = "ログイン"
    tw = s.text_width(label, 1)
    gap = 6
    cw = tw + gap + 32
    cx = bx + (bw - cw) // 2
    s.text(label, cx, by + (bh - 16) // 2, s.WHITE, 1)
    s.bitmap(32, 32, ICON_LOGIN_HEX, cx + tw + gap, by + (bh - 32) // 2, s.GREEN, 1)

    hint = "A / 押込:ログイン"
    s.text(hint, (240 - s.text_width(hint, 1)) // 2, 218, s.rgb(150, 150, 150), 1)
    s.show()


def prepare_wake(ctx):
    if _locked and not ctx.power.screen_on():
        draw_login_screen(ctx)
        return True
    return False


def _wait_login(ctx, already_drawn=False):
    dirty = not already_drawn
    was_on = ctx.power.screen_on()
    last_tick = time.ticks_ms()

    while True:
        is_on = ctx.power.screen_on()
        if is_on and not was_on:
            dirty = True
        was_on = is_on

        if dirty and is_on:
            draw_login_screen(ctx)
            dirty = False

        e = _poll(ctx)
        if e in ("a", "press"):
            ctx.input.clear()
            return

        now = time.ticks_ms()
        if time.ticks_diff(now, last_tick) >= 500:
            last_tick = now
            dirty = True

        time.sleep_ms(20)


def input_pin(ctx, length=4, title="パスコード", allow_cancel=False, msg=""):
    s = ctx.screen
    pin = ""
    kx = 1
    ky = 0
    dirty = True
    was_on = ctx.power.screen_on()

    while True:
        is_on = ctx.power.screen_on()
        if is_on and not was_on:
            dirty = True
        was_on = is_on

        if dirty and is_on:
            s.clear()
            s.text(title, (240 - s.text_width(title, 1)) // 2, 6, s.GREEN, 1)
            s.rect(0, 26, 240, 1, s.rgb(50, 50, 50), True)

            bw = 26 if length == 4 else 22
            gap = 8 if length == 4 else 6
            total_w = bw * length + gap * (length - 1)
            x0 = (240 - total_w) // 2
            by = 32
            bh = 20

            for i in range(length):
                bx = x0 + i * (bw + gap)
                filled = (i < len(pin))
                cur = (i == len(pin))
                if filled:
                    s.rect(bx, by, bw, bh, s.GREEN, True)
                else:
                    s.rect(bx, by, bw, bh, s.rgb(25, 25, 32), True)
                    s.rect(bx, by, bw, bh, s.WHITE if cur else s.rgb(85, 85, 85), False)

            if msg:
                s.text(msg, (240 - s.text_width(msg, 1)) // 2, 56, s.RED, 1)
            else:
                t_txt = ctx.timer.status_text()
                if t_txt:
                    col = s.RED if ctx.timer.alarm_at is not None else s.rgb(160, 160, 160)
                    s.text(t_txt, (240 - s.text_width(t_txt, 1)) // 2, 56, col, 1)

            kw, kh = 68, 31
            gx, gy = 6, 3
            px0 = (240 - (kw * 3 + gx * 2)) // 2
            py0 = 76

            for r in range(4):
                for c in range(3):
                    x = px0 + c * (kw + gx)
                    y = py0 + r * (kh + gy)
                    sel = (c == kx and r == ky)
                    key = KEYPAD[r][c]
                    bg = s.GREEN if sel else s.rgb(34, 38, 46)
                    s.rect(x, y, kw, kh, bg, True)
                    s.rect(x, y, kw, kh, s.WHITE if sel else s.rgb(70, 75, 85), False)

                    if key == "del":
                        ic_col = s.BLACK if sel else s.WHITE
                        s.bitmap(32, 32, ICON_BACKSPACE_HEX, x + (kw - 32) // 2, y, ic_col, 1)
                    elif key == "ok":
                        ready = (len(pin) == length)
                        col = s.BLACK if sel else (s.GREEN if ready else s.rgb(95, 95, 95))
                        s.text("OK", x + (kw - s.text_width("OK", 1)) // 2, y + 7, col, 1)
                    else:
                        col = s.BLACK if sel else s.WHITE
                        s.text(key, x + (kw - s.text_width(key, 1)) // 2, y + 7, col, 1)

            hint = "A:入力 B:削除 Y長押:中止" if allow_cancel else "上下左右:選択 A:入力 B:削除"
            s.text(hint, (240 - s.text_width(hint, 1)) // 2, 217, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = _poll(ctx)
        if e == "back" and allow_cancel:
            return None
        elif e == "right":
            kx = (kx + 1) % 3
            dirty = True
        elif e == "left":
            kx = (kx - 1) % 3
            dirty = True
        elif e == "down":
            ky = (ky + 1) % 4
            dirty = True
        elif e == "up":
            ky = (ky - 1) % 4
            dirty = True
        elif e in ("a", "press"):
            key = KEYPAD[ky][kx]
            if key == "del":
                if pin:
                    pin = pin[:-1]
                    msg = ""
                    dirty = True
            elif key == "ok":
                if len(pin) == length:
                    return pin
            else:
                if len(pin) < length:
                    pin += key
                    msg = ""
                    if len(pin) == length:
                        return pin
                    dirty = True
        elif e == "b":
            if pin:
                pin = pin[:-1]
                msg = ""
                dirty = True
            elif allow_cancel:
                return None

        time.sleep_ms(15)


def require_unlock(ctx, already_drawn=False):
    global _locked, _unlocking, _just_unlocked
    if _unlocking:
        return
    _unlocking = True
    try:
        ctx.input.clear()
        _wait_login(ctx, already_drawn=already_drawn)
        code = get_passcode()
        if not code:
            _locked = False
            _just_unlocked = True
            ctx.input.clear()
            return
        msg = ""
        while True:
            entered = input_pin(ctx, len(code), title="ロック解除", allow_cancel=True, msg=msg)
            ctx.input.clear()
            if entered is None:
                msg = ""
                _wait_login(ctx, already_drawn=False)
                continue
            if entered == code:
                _locked = False
                _just_unlocked = True
                ctx.input.clear()
                return
            msg = "パスコードが違います"
    finally:
        _unlocking = False