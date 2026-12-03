import gc
import os
import sys
import time

try:
    from binascii import unhexlify
except ImportError:
    from ubinascii import unhexlify

import config
from launcher import lock
from launcher.storage import Storage

APPS_DIR = "/apps"
SLIDE_STEPS = (64, 136, 196, 228)
ENTER_STEPS = (84, 44, 18, 5)
LAUNCH_STEPS = (-24, -68, -124, -172)
DOCK_STEPS = (48, 108, 168, 212)
CC_STEPS = (-184, -120, -60, -16)

WEEKDAYS = ("月", "火", "水", "木", "金", "土", "日")
IDLE_OPTIONS = (0, 30, 60, 120, 300)

ICON_ALBUM_HEX = (
    "000000000000000000000000007ffff0"
    "00fffff800e0003800e0001800e00018"
    "18e0001818e0001818e0001818e00018"
    "18e0001818e0081818e11c1818e39e18"
    "18e3ff1818e7ff1818efff9818e00018"
    "18e0001818fffff818fffff8187ffff0"
    "1800000018000000180000001fffff00"
    "0fffff00000000000000000000000000"
)

ICON_SLEEP_HEX = (
    "0000000000000000000000000003c000"
    "0003c0000003c0000003c0000063c600"
    "00e3c70001e3c78003c3c3c00783c1e0"
    "0783c1e00703c0e00e03c0700e03c070"
    "0e0000700e0000700e0000700e000070"
    "070000e0078001e003c003c001e00780"
    "00f00f00007ffe00003ffc00000ff000"
    "00000000000000000000000000000000"
)

ICON_SETTINGS_FALLBACK_HEX = (
    "00000000000000000003c0000003c000"
    "0007e00001c7e38003e7e7c007ffffe0"
    "03ffffc001fc3f8001f00f8003e007c0"
    "1fe007f83fc003fc3fc003fc3fc003fc"
    "3fc003fc3fc003fc3fc003fc1fe007f8"
    "03e007c001f00f8001fc3f8003ffffc0"
    "07ffffe003e7e7c001c7e3800007e000"
    "0003c0000003c0000000000000000000"
)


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


def _clock_text(ctx):
    t = ctx.time.now()
    if t is None:
        return "--:--"
    return "%02d:%02d" % (t[3], t[4])


def _date_text(ctx):
    t = ctx.time.now()
    if t is None:
        return "時刻未同期"
    wd = _weekday(t[0], t[1], t[2])
    return "%04d/%02d/%02d (%s)" % (t[0], t[1], t[2], wd)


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


def _draw_status_bar(s, bars, clock_str, show_top_bar=True, mask_bg=False):
    if mask_bg:
        s.rect(0, 0, s.width, 24, s.BLACK, True)
    _draw_wifi(s, bars)
    if show_top_bar:
        s.rect(104, 3, 32, 2, s.rgb(75, 80, 90), True)
    s.text(clock_str, s.width - s.text_width(clock_str, 1) - 6, 6, s.WHITE, 1)


def _draw_footer(s, index, total, bg_lines, oy=0, show_dock_bar=True):
    if len(bg_lines) == 1:
        txt, col = bg_lines[0]
        ty = 180 + oy
        if -16 < ty < s.height:
            s.text(txt, (s.width - s.text_width(txt, 1)) // 2, ty, col, 1)
    elif len(bg_lines) >= 2:
        t1, c1 = bg_lines[0]
        t2, c2 = bg_lines[1]
        y1 = 172 + oy
        y2 = 190 + oy
        if -16 < y1 < s.height:
            s.text(t1, (s.width - s.text_width(t1, 1)) // 2, y1, c1, 1)
        if -16 < y2 < s.height:
            s.text(t2, (s.width - s.text_width(t2, 1)) // 2, y2, c2, 1)
    counter = "%d/%d" % (index + 1, total)
    cy = 210 + oy
    if -16 < cy < s.height:
        s.text(counter, (s.width - s.text_width(counter, 1)) // 2, cy, s.WHITE, 1)
    if show_dock_bar:
        by = 233 + oy
        if 0 <= by < s.height:
            s.rect(104, by, 32, 2, s.rgb(75, 80, 90), True)


def _draw_item(s, name, parsed_icon, ox, oy=0):
    if parsed_icon is not None:
        w, h, raw = parsed_icon
        scale = max(1, min(64 // w, 64 // h))
        dw, dh = w * scale, h * scale
        ix = 80 + (80 - dw) // 2 + ox
        iy = 44 + (80 - dh) // 2 + oy
        if iy + dh > 0 and iy < s.height:
            s.bitmap(w, h, raw, ix, iy, s.WHITE, scale)
    else:
        bx = 80 + ox
        by = 44 + oy
        if bx + 80 > 0 and bx < s.width and by + 80 > 0 and by < s.height:
            s.rect(bx, by, 80, 80, s.WHITE)
        first = name[0]
        fy = 64 + oy
        if -48 < fy < s.height:
            s.text(first, 120 - s.text_width(first, 3) // 2 + ox, fy, s.WHITE, 3)
    ty = 136 + oy
    if -32 < ty < s.height:
        s.text(name, (s.width - s.text_width(name, 2)) // 2 + ox, ty, s.GREEN, 2)


def _draw_home_content(s, apps, index, bg_lines, oy=0):
    if not apps:
        msg = "No apps"
        ty = 110 + oy
        if -32 < ty < s.height:
            s.text(msg, (s.width - s.text_width(msg, 2)) // 2, ty, s.WHITE, 2)
    else:
        _, name, icon = apps[index]
        _draw_item(s, name, _parse_icon(icon), 0, oy)
        _draw_footer(s, index, len(apps), bg_lines, oy=oy)


def _draw(ctx, apps, index, bars, clock_str, bg_lines):
    s = ctx.screen
    s.clear()
    _draw_home_content(s, apps, index, bg_lines, 0)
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


def _get_dock_items(apps):
    settings_icon = None
    for mod, _, icon in apps:
        if mod == "settings" and icon:
            settings_icon = _parse_icon(icon)
            break
    if settings_icon is None:
        settings_icon = (32, 32, unhexlify(ICON_SETTINGS_FALLBACK_HEX))
    return (
        ("album", "アルバム", (32, 32, unhexlify(ICON_ALBUM_HEX))),
        ("settings", "設定", settings_icon),
        ("sleep", "スリープ", (32, 32, unhexlify(ICON_SLEEP_HEX))),
    )


def _draw_dock_content(s, dock_items, dock_idx, oy=0):
    bar_y = 30 + oy
    if 0 <= bar_y < s.height:
        s.rect(104, bar_y, 32, 2, s.rgb(75, 80, 90), True)

    title = "クイックメニュー"
    ty = 40 + oy
    if -16 < ty < s.height:
        s.text(title, (s.width - s.text_width(title, 1)) // 2, ty, s.rgb(170, 175, 185), 1)

    cw, ch, gap = 68, 96, 8
    x0 = (s.width - (cw * 3 + gap * 2)) // 2
    cy = 76 + oy

    for i, (_, label, icon_data) in enumerate(dock_items):
        cx = x0 + i * (cw + gap)
        sel = (i == dock_idx)
        bg = s.rgb(26, 40, 32) if sel else s.rgb(24, 28, 34)
        bd = s.GREEN if sel else s.rgb(65, 70, 80)
        if cy + ch > 0 and cy < s.height:
            s.rect(cx, cy, cw, ch, bg, True)
            s.rect(cx, cy, cw, ch, bd, False)
            if sel:
                s.rect(cx + 1, cy + 1, cw - 2, ch - 2, bd, False)

            w, h, raw = icon_data
            scale = max(1, min(32 // w, 32 // h))
            dw, dh = w * scale, h * scale
            ix = cx + (cw - dw) // 2
            iy = cy + 14 + (32 - dh) // 2
            if iy + dh > 0 and iy < s.height:
                s.bitmap(w, h, raw, ix, iy, s.GREEN if sel else s.WHITE, scale)

            ly = cy + 62
            if -16 < ly < s.height:
                lw = s.text_width(label, 1)
                s.text(label, cx + (cw - lw) // 2, ly, s.GREEN if sel else s.WHITE, 1)

    hint = "上/B:ホーム  A:決定"
    hy = 212 + oy
    if -16 < hy < s.height:
        s.text(hint, (s.width - s.text_width(hint, 1)) // 2, hy, s.rgb(150, 150, 150), 1)


def _draw_dock(ctx, dock_items, dock_idx, bars, clock_str):
    s = ctx.screen
    s.clear()
    _draw_dock_content(s, dock_items, dock_idx, 0)
    _draw_status_bar(s, bars, clock_str, show_top_bar=False)
    s.show()


def _animate_to_dock(ctx, apps, index, bg_lines, dock_items, dock_idx, bars, clock_str):
    if not ctx.power.screen_on():
        return
    s = ctx.screen
    for d in DOCK_STEPS:
        s.clear()
        _draw_home_content(s, apps, index, bg_lines, oy=-d)
        _draw_dock_content(s, dock_items, dock_idx, oy=s.height - d)
        _draw_status_bar(s, bars, clock_str, show_top_bar=False, mask_bg=True)
        s.show()


def _animate_from_dock(ctx, apps, index, bg_lines, dock_items, dock_idx, bars, clock_str):
    if not ctx.power.screen_on():
        return
    s = ctx.screen
    for d in DOCK_STEPS:
        s.clear()
        _draw_home_content(s, apps, index, bg_lines, oy=-(s.height - d))
        _draw_dock_content(s, dock_items, dock_idx, oy=d)
        _draw_status_bar(s, bars, clock_str, show_top_bar=False, mask_bg=True)
        s.show()


def _open_album(ctx):
    try:
        from launcher import album
        album.run(ctx)
        return
    except ImportError:
        pass

    s = ctx.screen
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            s.bitmap(32, 32, unhexlify(ICON_ALBUM_HEX), (s.width - 64) // 2, 54, s.GREEN, 2)
            t1 = "アルバム"
            t2 = "準備中です"
            t3 = "ボタンを押して戻る"
            s.text(t1, (s.width - s.text_width(t1, 2)) // 2, 128, s.WHITE, 2)
            s.text(t2, (s.width - s.text_width(t2, 1)) // 2, 170, s.rgb(175, 175, 175), 1)
            s.text(t3, (s.width - s.text_width(t3, 1)) // 2, 212, s.rgb(140, 140, 140), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e is not None:
            return
        time.sleep_ms(20)


def _format_idle(sec):
    if sec <= 0:
        return "なし"
    if sec < 60:
        return "%d秒" % sec
    if sec % 60 == 0:
        return "%d分" % (sec // 60)
    return "%d秒" % sec


def _step_idle(cur, delta):
    if cur in IDLE_OPTIONS:
        idx = IDLE_OPTIONS.index(cur)
        idx = max(0, min(len(IDLE_OPTIONS) - 1, idx + delta))
        return IDLE_OPTIONS[idx]
    for v in IDLE_OPTIONS:
        if delta > 0 and v > cur:
            return v
    if delta < 0:
        for v in reversed(IDLE_OPTIONS):
            if v < cur:
                return v
    return IDLE_OPTIONS[0] if delta < 0 else IDLE_OPTIONS[-1]


def _draw_cc_panel(ctx, sel, ntp_msg, wifi_msg, oy=0):
    s = ctx.screen
    if oy < s.height:
        ph = s.height + oy if oy < 0 else s.height
        py = 0 if oy < 0 else oy
        if ph > 0:
            s.rect(0, py, s.width, ph, s.rgb(16, 20, 26), True)

    hm = _clock_text(ctx)
    dt = _date_text(ctx)
    ty1 = 10 + oy
    if -48 < ty1 < s.height:
        s.text(hm, (s.width - s.text_width(hm, 3)) // 2, ty1, s.WHITE, 3)
    ty2 = 60 + oy
    if -16 < ty2 < s.height:
        s.text(dt, (s.width - s.text_width(dt, 1)) // 2, ty2, s.rgb(180, 185, 195), 1)

    ly = 81 + oy
    if 0 <= ly < s.height:
        s.rect(10, ly, 220, 1, s.rgb(55, 62, 74), True)

    br = ctx.power.get_brightness()
    idle_s = ctx.power.get_idle_seconds()
    if wifi_msg:
        wifi_val = wifi_msg
    elif ctx.net.connected():
        ssid = ctx.net.current_ssid() or "接続中"
        wifi_val = ssid[:10]
    else:
        wifi_val = "未接続(A再接続)"

    ntp_val = ntp_msg if ntp_msg else "Aで同期"

    rows = (
        ("明るさ", "%d%%" % br),
        ("Wi-Fi", wifi_val),
        ("NTP", ntp_val),
        ("自動スリープ", _format_idle(idle_s)),
    )

    for i, (label, val) in enumerate(rows):
        ry = 88 + i * 33 + oy
        rh = 29
        if ry + rh <= 0 or ry >= s.height:
            continue
        is_sel = (i == sel)
        bg = s.GREEN if is_sel else s.rgb(28, 33, 42)
        fg = s.BLACK if is_sel else s.WHITE
        s.rect(8, ry, 224, rh, bg, True)
        if not is_sel:
            s.rect(8, ry, 224, rh, s.rgb(52, 58, 70), False)

        s.text(label, 14, ry + 6, fg, 1)

        if i == 0:
            bx, by, bw, bh = 88, ry + 9, 84, 10
            bar_bg = s.rgb(20, 50, 26) if is_sel else s.rgb(14, 16, 22)
            bar_fg = s.BLACK if is_sel else s.GREEN
            s.rect(bx, by, bw, bh, bar_bg, True)
            fw = max(2, (bw * br) // 100)
            s.rect(bx, by, fw, bh, bar_fg, True)
            s.text(val, 226 - s.text_width(val, 1), ry + 6, fg, 1)
        elif i == 3:
            disp = "< " + val + " >" if is_sel else val
            s.text(disp, 226 - s.text_width(disp, 1), ry + 6, fg, 1)
        else:
            s.text(val, 226 - s.text_width(val, 1), ry + 6, fg, 1)

    hy = 222 + oy
    if -16 < hy < s.height:
        hint = "左右:調整 A:実行 B/下:閉じる"
        s.text(hint, (s.width - s.text_width(hint, 1)) // 2, hy, s.rgb(150, 155, 165), 1)

    ey = s.height - 2 + oy
    if 0 <= ey < s.height:
        s.rect(0, ey, s.width, 2, s.GREEN, True)


def _animate_cc(ctx, apps, index, bars, clock_str, bg_lines, sel, ntp_msg, wifi_msg, opening):
    if not ctx.power.screen_on():
        return
    s = ctx.screen
    steps = CC_STEPS if opening else tuple(reversed(CC_STEPS))
    for oy in steps:
        s.clear()
        _draw_home_content(s, apps, index, bg_lines, 0)
        _draw_status_bar(s, bars, clock_str)
        _draw_cc_panel(ctx, sel, ntp_msg, wifi_msg, oy=oy)
        s.show()


def _run_control_center(ctx, apps, index, bars, clock_str, bg_lines, anim):
    sel = 0
    ntp_msg = ""
    wifi_msg = ""
    store = Storage("settings")

    if anim:
        _animate_cc(ctx, apps, index, bars, clock_str, bg_lines, sel, ntp_msg, wifi_msg, True)

    dirty = True
    last_clk = _clock_text(ctx)
    last_tick = time.ticks_ms()

    while True:
        if dirty and ctx.power.screen_on():
            _draw_cc_panel(ctx, sel, ntp_msg, wifi_msg, oy=0)
            ctx.screen.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            last_clk = _clock_text(ctx)
            dirty = True
            continue

        if e is not None and ctx.timer.alarm_at is not None:
            ctx.timer.reset()
            dirty = True

        if e in ("b", "back"):
            break
        elif e == "up":
            if sel > 0:
                sel -= 1
                dirty = True
        elif e == "down":
            if sel < 3:
                sel += 1
                dirty = True
            else:
                break
        elif e == "left":
            if sel == 0:
                br = max(10, ctx.power.get_brightness() - 10)
                ctx.power.set_brightness(br)
                store.save("brightness", br)
                dirty = True
            elif sel == 3:
                sec = _step_idle(ctx.power.get_idle_seconds(), -1)
                ctx.power.set_idle_seconds(sec)
                store.save("idle_seconds", sec)
                dirty = True
        elif e == "right":
            if sel == 0:
                br = min(100, ctx.power.get_brightness() + 10)
                ctx.power.set_brightness(br)
                store.save("brightness", br)
                dirty = True
            elif sel == 3:
                sec = _step_idle(ctx.power.get_idle_seconds(), 1)
                ctx.power.set_idle_seconds(sec)
                store.save("idle_seconds", sec)
                dirty = True
        elif e in ("a", "press"):
            if sel == 0:
                br = ctx.power.get_brightness() + 10
                if br > 100:
                    br = 10
                ctx.power.set_brightness(br)
                store.save("brightness", br)
                dirty = True
            elif sel == 1:
                ssid = store.load("wifi_ssid", None) or getattr(config, "WIFI_SSID", "")
                pw = store.load("wifi_password", None)
                if pw is None:
                    pw = getattr(config, "WIFI_PASSWORD", "")
                if not ssid:
                    wifi_msg = "SSID未設定"
                else:
                    ctx.loading("Wi-Fi接続中...", sync=True)
                    ok = ctx.net.connect_now(ssid, pw, timeout_ms=10000)
                    wifi_msg = "接続OK" if ok else "接続失敗"
                ctx.input.clear()
                dirty = True
            elif sel == 2:
                if not ctx.net.connected():
                    ntp_msg = "Wi-Fi未接続"
                else:
                    ctx.loading("時刻同期中...", sync=True)
                    ok = ctx.net.sync_time()
                    ntp_msg = "同期OK" if ok else "同期失敗"
                ctx.input.clear()
                dirty = True
            elif sel == 3:
                cur = ctx.power.get_idle_seconds()
                if cur == IDLE_OPTIONS[-1]:
                    sec = IDLE_OPTIONS[0]
                else:
                    sec = _step_idle(cur, 1)
                ctx.power.set_idle_seconds(sec)
                store.save("idle_seconds", sec)
                dirty = True

        now = time.ticks_ms()
        if time.ticks_diff(now, last_tick) >= 1000:
            last_tick = now
            cur_clk = _clock_text(ctx)
            if cur_clk != last_clk:
                last_clk = cur_clk
                dirty = True

        time.sleep_ms(20)

    if anim:
        _animate_cc(ctx, apps, index, ctx.net.wifi_bars(), _clock_text(ctx), _bg_lines(ctx), sel, ntp_msg, wifi_msg, False)
    ctx.input.clear()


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
    dock_items = _get_dock_items(apps)
    index = 0
    dock_idx = 0
    in_dock = False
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
                if not in_dock:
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

        if in_dock:
            if e in ("up", "b"):
                in_dock = False
                if anim and ctx.power.screen_on():
                    _animate_from_dock(ctx, apps, index, bg_lines, dock_items, dock_idx, bars, clock_str)
                ctx.input.clear()
                dirty = True
            elif e == "right":
                dock_idx = (dock_idx + 1) % len(dock_items)
                dirty = True
            elif e == "left":
                dock_idx = (dock_idx - 1) % len(dock_items)
                dirty = True
            elif e in ("press", "a"):
                act = dock_items[dock_idx][0]
                ctx.input.clear()
                if act == "album":
                    _open_album(ctx)
                    bars = ctx.net.wifi_bars()
                    clock_str = _clock_text(ctx)
                    bg_lines = _bg_lines(ctx)
                    dirty = True
                elif act == "settings":
                    launch("settings", ctx)
                    apps = scan()
                    dock_items = _get_dock_items(apps)
                    index = min(index, max(len(apps) - 1, 0))
                    anim = _anim_enabled()
                    bars = ctx.net.wifi_bars()
                    clock_str = _clock_text(ctx)
                    bg_lines = _bg_lines(ctx)
                    lock.consume_unlocked()
                    dirty = True
                elif act == "sleep":
                    lock.notify_manual_sleep()
                    ctx.power.backlight(False)
                    ctx.input.clear()
                    dirty = True
                    time.sleep_ms(120)
                    continue
        else:
            if e == "up":
                _run_control_center(ctx, apps, index, bars, clock_str, bg_lines, anim)
                bars = ctx.net.wifi_bars()
                clock_str = _clock_text(ctx)
                bg_lines = _bg_lines(ctx)
                dirty = True
            elif e == "down":
                in_dock = True
                if anim and ctx.power.screen_on():
                    _animate_to_dock(ctx, apps, index, bg_lines, dock_items, dock_idx, bars, clock_str)
                ctx.input.clear()
                dirty = True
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
                dock_items = _get_dock_items(apps)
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
            if in_dock:
                _draw_dock(ctx, dock_items, dock_idx, bars, clock_str)
            else:
                _draw(ctx, apps, index, bars, clock_str, bg_lines)
            dirty = False

        time.sleep_ms(20)