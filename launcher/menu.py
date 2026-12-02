import gc
import os
import sys
import time

try:
    from binascii import unhexlify
except ImportError:
    from ubinascii import unhexlify

from launcher import lock
from launcher.storage import Storage

APPS_DIR = "/apps"
SLIDE_STEPS = (64, 136, 196, 228)
ENTER_STEPS = (84, 44, 18, 5)
LAUNCH_STEPS = (-24, -68, -124, -172)


def _anim_enabled():
    return bool(Storage("settings").load("animation", True))


def _read_meta(path):
    name = None
    icon = None
    try:
        with open(path) as f:
            for _ in range(40):
                line = f.readline()
                if not line:
                    break
                if line.startswith("NAME") and "=" in line:
                    name = _literal(line)
                elif line.startswith("ICON") and "=" in line:
                    icon = _literal(line)
    except OSError:
        pass
    return name, icon


def _literal(line):
    rest = line.split("=", 1)[1].split("#", 1)[0].strip()
    if len(rest) >= 2 and rest[0] in "\"'" and rest[-1] == rest[0]:
        return rest[1:-1]
    return None


def scan():
    apps = []
    try:
        files = sorted(os.listdir(APPS_DIR))
    except OSError:
        files = []
    for fn in files:
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        mod = fn[:-3]
        name, icon = _read_meta(APPS_DIR + "/" + fn)
        apps.append((mod, name or mod, icon))
    return apps


def _parse_icon(icon):
    if not icon or ":" not in icon:
        return None
    head, hex_data = icon.split(":", 1)
    if "x" not in head:
        return None
    try:
        w_s, h_s = head.strip().split("x", 1)
        w, h = int(w_s), int(h_s)
        if w <= 0 or h <= 0 or w > 64 or h > 64:
            return None
        raw = unhexlify(hex_data.strip())
        if len(raw) < ((w + 7) // 8) * h:
            return None
        return (w, h, raw)
    except Exception:
        return None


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


def _clock_text(ctx):
    t = ctx.time.now()
    if t is None:
        return "--:--"
    return "%02d:%02d" % (t[3], t[4])


def _bg_lines(ctx):
    s = ctx.screen
    lines = []
    t_txt = ctx.timer.status_text()
    if t_txt:
        lines.append((t_txt, s.RED if ctx.timer.alarm_at is not None else s.WHITE))
    s_txt = ctx.sw.status_text()
    if s_txt:
        lines.append((s_txt, s.WHITE))
    return lines


def _draw_status_bar(s, bars, clock_str):
    _draw_wifi(s, bars)
    s.text(clock_str, s.width - s.text_width(clock_str, 1) - 6, 6, s.WHITE, 1)


def _draw_footer(s, index, total, bg_lines):
    if len(bg_lines) == 1:
        txt, col = bg_lines[0]
        s.text(txt, (s.width - s.text_width(txt, 1)) // 2, 182, col, 1)
    elif len(bg_lines) >= 2:
        t1, c1 = bg_lines[0]
        t2, c2 = bg_lines[1]
        s.text(t1, (s.width - s.text_width(t1, 1)) // 2, 174, c1, 1)
        s.text(t2, (s.width - s.text_width(t2, 1)) // 2, 192, c2, 1)
    counter = "%d/%d" % (index + 1, total)
    s.text(counter, (s.width - s.text_width(counter)) // 2, 214, s.WHITE, 1)


def _draw_item(s, name, parsed_icon, ox, oy=0):
    if parsed_icon is not None:
        w, h, raw = parsed_icon
        scale = max(1, min(64 // w, 64 // h))
        dw, dh = w * scale, h * scale
        ix = 80 + (80 - dw) // 2 + ox
        iy = 44 + (80 - dh) // 2 + oy
        s.bitmap(w, h, raw, ix, iy, s.WHITE, scale)
    else:
        bx = 80 + ox
        by = 44 + oy
        if bx + 80 > 0 and bx < s.width and by + 80 > 0 and by < s.height:
            s.rect(bx, by, 80, 80, s.WHITE)
        first = name[0]
        s.text(first, 120 - s.text_width(first, 3) // 2 + ox, 64 + oy, s.WHITE, 3)
    ty = 136 + oy
    if -32 < ty < s.height:
        s.text(name, (s.width - s.text_width(name, 2)) // 2 + ox, ty, s.GREEN, 2)


def _draw(ctx, apps, index, bars, clock_str, bg_lines):
    s = ctx.screen
    s.clear()
    if not apps:
        msg = "No apps"
        s.text(msg, (s.width - s.text_width(msg, 2)) // 2, 110, s.WHITE, 2)
    else:
        _, name, icon = apps[index]
        _draw_item(s, name, _parse_icon(icon), 0, 0)
        _draw_footer(s, index, len(apps), bg_lines)
    _draw_status_bar(s, bars, clock_str)
    s.show()


def _animate(ctx, apps, old_idx, new_idx, direction, bars, clock_str, bg_lines):
    if len(apps) <= 1 or old_idx == new_idx:
        return
    s = ctx.screen
    old_name = apps[old_idx][1]
    new_name = apps[new_idx][1]
    old_icon = _parse_icon(apps[old_idx][2])
    new_icon = _parse_icon(apps[new_idx][2])
    total = len(apps)
    for d in SLIDE_STEPS:
        s.clear()
        _draw_item(s, old_name, old_icon, -d * direction, 0)
        _draw_item(s, new_name, new_icon, (s.width - d) * direction, 0)
        _draw_footer(s, new_idx, total, bg_lines)
        _draw_status_bar(s, bars, clock_str)
        s.show()


def _animate_enter(ctx, apps, index, bars, clock_str, bg_lines):
    if not apps or not ctx.power.screen_on():
        return
    s = ctx.screen
    _, name, icon = apps[index]
    parsed = _parse_icon(icon)
    total = len(apps)
    for oy in ENTER_STEPS:
        s.clear()
        _draw_item(s, name, parsed, 0, oy)
        _draw_footer(s, index, total, bg_lines)
        _draw_status_bar(s, bars, clock_str)
        s.show()


def _animate_launch(ctx, apps, index, bars, clock_str, bg_lines):
    if not apps or not ctx.power.screen_on():
        return
    s = ctx.screen
    _, name, icon = apps[index]
    parsed = _parse_icon(icon)
    total = len(apps)
    for oy in LAUNCH_STEPS:
        s.clear()
        _draw_item(s, name, parsed, 0, oy)
        _draw_footer(s, index, total, bg_lines)
        _draw_status_bar(s, bars, clock_str)
        s.show()


def show_error(ctx, e):
    s = ctx.screen
    s.clear()
    s.text("Error", 4, 4, s.RED, 2)
    msg = str(e)[:60]
    for i in range(0, len(msg), 29):
        s.text(msg[i:i + 29], 4, 50 + (i // 29) * 18, s.WHITE, 1)
    s.text("press any button", 4, 210, s.WHITE, 1)
    s.show()
    ctx.input.clear()
    while ctx.input.poll() is None:
        time.sleep_ms(20)


def launch(mod, ctx):
    gc.collect()
    try:
        m = __import__("apps." + mod, None, None, ("run",))
        ctx.for_app(mod)
        m.run(ctx)
    except Exception as e:
        show_error(ctx, e)
    finally:
        sys.modules.pop("apps." + mod, None)
        ctx.power.keep_awake(False)
        ctx.storage = None
        gc.collect()


def loop(ctx):
    apps = scan()
    index = 0
    anim = _anim_enabled()
    bars = ctx.net.wifi_bars()
    clock_str = _clock_text(ctx)
    bg_lines = _bg_lines(ctx)
    lock.consume_unlocked()
    if anim:
        _animate_enter(ctx, apps, index, bars, clock_str, bg_lines)
    dirty = True
    last_status_at = time.ticks_ms()
    while True:
        e = ctx.input.poll()
        if e == "wake":
            bars = ctx.net.wifi_bars()
            clock_str = _clock_text(ctx)
            bg_lines = _bg_lines(ctx)
            if lock.consume_unlocked() and anim and ctx.power.screen_on():
                _animate_enter(ctx, apps, index, bars, clock_str, bg_lines)
            dirty = True
            continue

        if e is not None and ctx.timer.alarm_at is not None:
            ctx.timer.reset()
            bg_lines = _bg_lines(ctx)
            dirty = True
        if e == "x":
            lock.notify_manual_sleep()
            ctx.power.backlight(False)
            ctx.input.clear()
            dirty = True
            time.sleep_ms(120)
            continue
        elif e == "right" and apps:
            old = index
            index = (index + 1) % len(apps)
            if ctx.power.screen_on():
                if anim:
                    _animate(ctx, apps, old, index, 1, bars, clock_str, bg_lines)
                _draw(ctx, apps, index, bars, clock_str, bg_lines)
                ctx.input.clear()
                dirty = False
            else:
                dirty = True
        elif e == "left" and apps:
            old = index
            index = (index - 1) % len(apps)
            if ctx.power.screen_on():
                if anim:
                    _animate(ctx, apps, old, index, -1, bars, clock_str, bg_lines)
                _draw(ctx, apps, index, bars, clock_str, bg_lines)
                ctx.input.clear()
                dirty = False
            else:
                dirty = True
        elif e in ("press", "a") and apps:
            if anim:
                _animate_launch(ctx, apps, index, bars, clock_str, bg_lines)
            ctx.input.clear()
            launch(apps[index][0], ctx)
            apps = scan()
            index = min(index, max(len(apps) - 1, 0))
            anim = _anim_enabled()
            bars = ctx.net.wifi_bars()
            clock_str = _clock_text(ctx)
            bg_lines = _bg_lines(ctx)
            lock.consume_unlocked()
            if anim:
                _animate_enter(ctx, apps, index, bars, clock_str, bg_lines)
            _draw(ctx, apps, index, bars, clock_str, bg_lines)
            ctx.input.clear()
            dirty = False
        elif e is not None:
            dirty = True

        now = time.ticks_ms()
        interval = 250 if ctx.sw.running else (500 if ctx.timer.running else 1000)
        if time.ticks_diff(now, last_status_at) >= interval:
            last_status_at = now
            new_bars = ctx.net.wifi_bars()
            new_clock = _clock_text(ctx)
            new_bg = _bg_lines(ctx)
            if new_bars != bars or new_clock != clock_str or new_bg != bg_lines:
                bars = new_bars
                clock_str = new_clock
                bg_lines = new_bg
                dirty = True

        if dirty and ctx.power.screen_on():
            _draw(ctx, apps, index, bars, clock_str, bg_lines)
            dirty = False

        time.sleep_ms(20)