import gc
import os
import sys
import time

try:
    import ujson as json
except ImportError:
    import json

from launcher.keyboard import input_text
from launcher.lock import get_passcode, input_pin, notify_manual_sleep, set_auto_sleep_lock
from launcher.marquee import Marquee, fit_text
from launcher.net import DEFAULT_DEVICE_NAME, is_ascii_name
from launcher.version import BUILD, VERSION

NAME = "設定"
ICON = "32x32:000000000000000000000000000ff000000ff000000e7000020e704003dc3bc007fc3fe00ff81ff00e2004701c03c0381e07e0780f0ff0f0078ff1e0039ff9c0039ff9c0078ff1e00f0ff0f01e07e0781c0180380e2004700ff81ff007fc3fe003dc3bc0020e7040000e7000000ff000000ff000000000000000000000000000"

BRIGHTNESS_STEPS = (100, 75, 50, 25)
IDLE_STEPS = (60, 180, 0, 30)
GRID_STEPS = (1, 2, 3)

DEFAULT_STORE_URL = "https://raw.githubusercontent.com/keke-1026/mcu-launcher/main/apps/catalog.json"
STORE_DEFAULTS_PATH = "/data/store_defaults.json"
FALLBACK_DEFAULT_APPS = ("settings", "store", "clock", "memo", "weather", "calc")

CREDITS_PATH = "/assets/credits.txt"
DEFAULT_CREDITS = (
    "MCULauncher\n"
    "Author: keke\n"
    "\n"
    "[Firmware / Runtime]\n"
    "MicroPython (MIT License)\n"
    "\n"
    "[Hardware]\n"
    "Raspberry Pi Pico / Pico 2\n"
    "Waveshare Pico-LCD-1.3\n"
    "\n"
    "[Fonts & Icons]\n"
    "8x8 Japanese Bitmap Font\n"
    "Custom 32x32 1-bit Icons\n"
    "\n"
    "[Special Thanks]\n"
    "Open Source Community\n"
    "All Testers & Supporters\n"
)


def _parse_hex_color(raw):
    if not isinstance(raw, str):
        return None
    t = raw.strip()
    if t.startswith("#"):
        t = t[1:]
    if len(t) != 6:
        return None
    for ch in t:
        if ch not in "0123456789abcdefABCDEF":
            return None
    r = int(t[0:2], 16)
    g = int(t[2:4], 16)
    b = int(t[4:6], 16)
    return ("#" + t.upper(), r, g, b)


def _sel_bg(s, rgb_tuple):
    r, g, b = rgb_tuple
    return s.rgb(max(18, r // 5), max(18, g // 5), max(18, b // 5))


def _fit_val(s, text, max_w):
    return fit_text(s, text, max_w, ell="...")


def _draw_right_val(s, val, right_x, y, max_w, col, mq=None):
    if s.text_width(val, 1) <= max_w:
        s.text(val, right_x - s.text_width(val, 1), y, col, 1)
    else:
        disp = mq.text(s, val, max_w, ell="...") if mq is not None else _fit_val(s, val, max_w)
        s.text(disp, right_x - max_w, y, col, 1)


def _load_device_name(storage):
    raw = storage.load("device_name", DEFAULT_DEVICE_NAME)
    if isinstance(raw, str) and raw.strip():
        return raw.strip()
    return DEFAULT_DEVICE_NAME


def _load_home_grid(storage):
    val = storage.load("home_grid", 1)
    return val if val in GRID_STEPS else 1


def _load_store_url(storage):
    raw = storage.load("store_url", DEFAULT_STORE_URL)
    if isinstance(raw, str):
        u = raw.strip()
        if u.startswith("http://") or u.startswith("https://"):
            return u
    return DEFAULT_STORE_URL


def _load_default_apps():
    try:
        with open(STORE_DEFAULTS_PATH, "r") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("defaults"), list):
            items = [x for x in data["defaults"] if isinstance(x, str) and x]
            if items:
                keep = set(items)
                for req in FALLBACK_DEFAULT_APPS:
                    keep.add(req)
                return keep
    except Exception:
        pass
    return None


def _cleanup_non_default_apps(default_apps):
    if default_apps is None:
        return
    try:
        files = os.listdir("/apps")
    except OSError:
        return
    for fn in files:
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        mod = fn[:-3]
        if mod not in default_apps:
            try:
                os.remove("/apps/" + fn)
            except OSError:
                pass


def _draw_tabs(s, tabs, tab):
    dim = s.rgb(120, 120, 120)
    n = len(tabs)
    w = 240 // n
    uw = w - 24
    for i, label in enumerate(tabs):
        x0 = i * w
        col = s.GREEN if i == tab else dim
        s.text(label, x0 + (w - s.text_width(label, 1)) // 2, 8, col, 1)
        if i == tab:
            s.rect(x0 + 12, 26, uw, 2, s.GREEN, True)
    s.rect(0, 29, 240, 1, s.rgb(50, 50, 50), True)


def _fmt_idle(sec):
    if sec <= 0:
        return "なし"
    return "%d秒" % sec


def _draw_settings(ctx, items, cursor, top, msg, hl_bg, mq=None):
    s = ctx.screen
    visible = 5
    for idx in range(top, min(top + visible, len(items))):
        label, val = items[idx]
        y = 38 + (idx - top) * 28
        selected = (idx == cursor)
        if selected:
            s.rect(8, y - 3, 224, 22, hl_bg, True)
        if label == "データ初期化":
            col = s.RED
        else:
            col = s.GREEN if selected else s.WHITE
        s.text(label, 14, y, col, 1)
        if val:
            max_w = max(48, 206 - s.text_width(label, 1))
            _draw_right_val(s, val, 226, y, max_w, col, mq=(mq if selected else None))

    if msg:
        m_disp = _fit_val(s, msg, 224)
        s.text(m_disp, (240 - s.text_width(m_disp, 1)) // 2, 182, s.GREEN, 1)

    h1 = "上下:選択 A:変更/実行"
    h2 = "左右:タブ切替 B/Y長押:戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 202, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 219, s.rgb(150, 150, 150), 1)


def _gather_info(ctx):
    gc.collect()
    mem_kb = gc.mem_free() / 1024.0
    try:
        st = os.statvfs("/")
        disk_kb = (st[0] * st[3]) // 1024
        disk_str = "%d KB" % disk_kb
    except Exception:
        disk_str = "--"

    wlan = ctx.net._wlan
    if wlan.isconnected():
        ip = wlan.ifconfig()[0]
        rssi = ctx.net.wifi_rssi()
        ssid = ctx.net.current_ssid()
        wifi_str = "%s (%d)" % (ssid, rssi) if rssi is not None else ssid
    else:
        ip = "0.0.0.0"
        wifi_str = "未接続"

    up_s = time.ticks_diff(time.ticks_ms(), ctx.boot_ms) // 1000
    up_str = "%02d:%02d:%02d" % (up_s // 3600, (up_s % 3600) // 60, up_s % 60)
    dev_name = _load_device_name(ctx.storage)

    return (
        ("端末名", dev_name),
        ("RAM空き", "%.1f KB" % mem_kb),
        ("保存空き", disk_str),
        ("WiFi", wifi_str),
        ("IP", ip),
        ("バージョン", VERSION),
        ("ビルド", BUILD),
        ("稼働時間", up_str),
        ("クレジットと謝辞", "表示"),
    )


def _draw_info(s, rows, cursor, top, msg, hl_bg, mq=None):
    visible = 6
    for idx in range(top, min(top + visible, len(rows))):
        k, v = rows[idx]
        y = 36 + (idx - top) * 24
        selected = (idx == cursor)
        if selected:
            s.rect(8, y - 3, 224, 21, hl_bg, True)
        k_col = s.GREEN if selected else s.rgb(160, 160, 160)
        v_col = s.GREEN if selected else s.WHITE
        s.text(k, 12, y, k_col, 1)
        max_w = max(48, 210 - s.text_width(k, 1))
        _draw_right_val(s, v, 228, y, max_w, v_col, mq=(mq if selected else None))

    if msg:
        m_disp = _fit_val(s, msg, 224)
        s.text(m_disp, (240 - s.text_width(m_disp, 1)) // 2, 182, s.GREEN, 1)

    h1 = "上下:選択 A:決定/再計測"
    h2 = "左右:タブ切替 B/Y長押:戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 202, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 219, s.rgb(150, 150, 150), 1)


def _draw_dev(s, cursor, msg, hl_bg, store_url, mq=None):
    url_disp = store_url
    if url_disp.startswith("https://"):
        url_disp = url_disp[8:]
    elif url_disp.startswith("http://"):
        url_disp = url_disp[7:]
    items = (
        ("RAM解放", "実行"),
        ("ファイル書き換え", "開く"),
        ("ストアURL", url_disp),
        ("ストアURL初期化", "実行"),
    )
    for idx, (label, val) in enumerate(items):
        y = 40 + idx * 30
        selected = (idx == cursor)
        if selected:
            s.rect(8, y - 4, 224, 24, hl_bg, True)
        col = s.GREEN if selected else s.WHITE
        s.text(label, 14, y, col, 1)
        max_w = max(48, 206 - s.text_width(label, 1))
        _draw_right_val(s, val, 226, y, max_w, col, mq=(mq if selected else None))

    if msg:
        m_disp = _fit_val(s, msg, 224)
        s.text(m_disp, (240 - s.text_width(m_disp, 1)) // 2, 174, s.GREEN, 1)

    h1 = "上下:選択 A:実行"
    h2 = "左右:タブ切替 B/Y長押:戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 202, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 219, s.rgb(150, 150, 150), 1)


def _rmtree(path):
    try:
        entries = os.listdir(path)
    except OSError:
        return
    for name in entries:
        full = path + "/" + name
        try:
            if (os.stat(full)[0] & 0x4000) != 0:
                _rmtree(full)
                os.rmdir(full)
            else:
                os.remove(full)
        except OSError:
            pass


def _confirm_reset_data(ctx):
    s = ctx.screen
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            s.text("警告: データ初期化", 10, 10, s.RED, 1)
            s.rect(0, 30, 240, 1, s.rgb(80, 40, 40), True)

            lines = (
                "/data/とスクショ・追加アプリを",
                "削除し初期状態に戻します。",
                "デフォルトアプリは残ります。",
                "",
                "設定・WiFi・PIN等が消去され",
                "自動で再起動します。",
            )
            for i, line in enumerate(lines):
                if line:
                    s.text(line, 12, 42 + i * 22, s.WHITE, 1)

            h1 = "A:初期化して再起動"
            h2 = "B / Y長押:中止して戻る"
            s.text(h1, (240 - s.text_width(h1, 1)) // 2, 198, s.RED, 1)
            s.text(h2, (240 - s.text_width(h2, 1)) // 2, 216, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e in ("back", "b"):
            return False
        elif e in ("a", "press"):
            return True
        time.sleep_ms(15)


def _load_credits(s):
    raw = None
    try:
        with open(CREDITS_PATH, "r") as f:
            raw = f.read()
    except OSError:
        try:
            os.mkdir("/assets")
        except OSError:
            pass
        try:
            with open(CREDITS_PATH, "w") as f:
                f.write(DEFAULT_CREDITS)
        except OSError:
            pass
        raw = DEFAULT_CREDITS

    out = []
    for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not line:
            out.append("")
            continue
        cur = ""
        w = 0
        for ch in line:
            cw = s.text_width(ch, 1)
            if w + cw > 216 and cur:
                out.append(cur)
                cur = ch
                w = cw
            else:
                cur += ch
                w += cw
        if cur:
            out.append(cur)
    while out and out[-1] == "":
        out.pop()
    return out


def _show_credits(ctx):
    s = ctx.screen
    lines = _load_credits(s)
    top = 0
    visible = 7
    max_top = max(0, len(lines) - visible)
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            s.text("クレジットと謝辞", 10, 8, s.GREEN, 1)
            s.rect(0, 28, 240, 1, s.rgb(50, 50, 50), True)

            for i in range(visible):
                idx = top + i
                if idx >= len(lines):
                    break
                line = lines[idx]
                if line:
                    col = s.GREEN if line.startswith("[") else s.WHITE
                    s.text(line, 12, 36 + i * 22, col, 1)

            h1 = "上下:スクロール"
            h2 = "B / Y長押:戻る"
            s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
            s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e in ("back", "b"):
            return
        elif e == "up" and top > 0:
            top -= 1
            dirty = True
        elif e == "down" and top < max_top:
            top += 1
            dirty = True

        time.sleep_ms(15)


def _draw_wifi_list(s, aps, cursor, hl_bg, mq=None):
    s.clear()
    if mq is not None:
        mq.begin(("wifi", cursor))
    s.text("WiFi選択", 10, 8, s.GREEN, 1)
    cnt = "%d件" % len(aps)
    s.text(cnt, 230 - s.text_width(cnt, 1), 8, s.rgb(160, 160, 160), 1)
    s.rect(0, 28, 240, 1, s.rgb(50, 50, 50), True)

    if not aps:
        msg = "WiFiが見つかりません"
        s.text(msg, (240 - s.text_width(msg, 1)) // 2, 100, s.WHITE, 1)
    else:
        per_page = 5
        top = (cursor // per_page) * per_page
        for idx in range(top, min(top + per_page, len(aps))):
            ssid, rssi, auth = aps[idx]
            y = 36 + (idx - top) * 30
            sel = (idx == cursor)
            if sel:
                s.rect(6, y - 3, 228, 24, hl_bg, True)
            col = s.GREEN if sel else s.WHITE
            prefix = "*" if auth != 0 else " "
            r_str = "%ddB" % rssi
            rw = s.text_width(r_str, 1)
            max_w = max(48, 214 - rw)
            raw_lbl = prefix + ssid
            label = mq.text(s, raw_lbl, max_w, ell="...") if (sel and mq is not None) else _fit_val(s, raw_lbl, max_w)
            s.text(label, 10, y, col, 1)
            s.text(r_str, 230 - rw, y, col, 1)

    h1 = "上下:選択 A:決定 X:再検索"
    h2 = "B / Y長押:戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)
    s.show()


def _wifi_setup(ctx, hl_bg):
    ctx.loading("loading...", sync=False)
    aps = ctx.net.scan_wifi()
    ctx.input.clear()
    cursor = 0
    mq = Marquee()
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            _draw_wifi_list(ctx.screen, aps, cursor, hl_bg, mq=mq)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e in ("back", "b"):
            return ""
        elif e == "x":
            ctx.loading("loading...", sync=False)
            aps = ctx.net.scan_wifi()
            ctx.input.clear()
            cursor = 0
            mq.reset()
            dirty = True
        elif e == "up" and aps:
            cursor = (cursor - 1) % len(aps)
            dirty = True
        elif e == "down" and aps:
            cursor = (cursor + 1) % len(aps)
            dirty = True
        elif e in ("a", "press") and aps:
            ssid, _, auth = aps[cursor]
            if auth == 0:
                pw = ""
            else:
                ctx.input.clear()
                pw = input_text(ctx, title="SSID:" + ssid[:16], initial="", max_len=63, allow_jp=False)
                ctx.input.clear()
                if pw is None:
                    mq.reset()
                    dirty = True
                    continue
            ctx.loading("loading...", sync=False)
            ok = ctx.net.connect_now(ssid, pw)
            ctx.input.clear()
            if ok:
                ctx.storage.save("wifi_ssid", ssid)
                ctx.storage.save("wifi_password", pw)
                return "WiFi接続・保存完了"
            return "WiFi接続失敗"

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)


def _passcode_setup(ctx, hl_bg):
    cur = get_passcode()
    if cur:
        ctx.input.clear()
        chk = input_pin(ctx, len(cur), title="現在のパスコード", allow_cancel=True)
        ctx.input.clear()
        if chk is None:
            return ""
        if chk != cur:
            return "パスコードが違います"

    opts = (("4桁PINを設定", 4), ("6桁PINを設定", 6), ("OFFにする", 0))
    sel = 0
    s = ctx.screen
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            s.text("パスコード設定", 10, 8, s.GREEN, 1)
            s.rect(0, 28, 240, 1, s.rgb(50, 50, 50), True)
            for i, (label, _) in enumerate(opts):
                y = 48 + i * 36
                active = (i == sel)
                if active:
                    s.rect(12, y - 4, 216, 26, hl_bg, True)
                s.text(label, 20, y, s.GREEN if active else s.WHITE, 1)
            h1 = "上下:選択 A:決定"
            h2 = "B / Y長押:戻る"
            s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
            s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e in ("back", "b"):
            return ""
        elif e == "up":
            sel = (sel - 1) % len(opts)
            dirty = True
        elif e == "down":
            sel = (sel + 1) % len(opts)
            dirty = True
        elif e in ("a", "press"):
            length = opts[sel][1]
            if length == 0:
                ctx.storage.save("passcode", None)
                return "パスコードをOFFにしました"
            ctx.input.clear()
            p1 = input_pin(ctx, length, title="新しいPIN(%d桁)" % length, allow_cancel=True)
            ctx.input.clear()
            if p1 is None:
                dirty = True
                continue
            p2 = input_pin(ctx, length, title="確認のため再入力", allow_cancel=True)
            ctx.input.clear()
            if p2 is None:
                dirty = True
                continue
            if p1 != p2:
                return "PINが一致しません"
            ctx.storage.save("passcode", p1)
            return "%d桁PINを保存しました" % length

        time.sleep_ms(15)


def run(ctx):
    s = ctx.screen
    tab = 0
    cursor = 0
    top = 0
    msg = ""
    info_rows = None
    info_cursor = 0
    info_top = 0
    info_msg = ""
    build_taps = 0
    dev_cursor = 0
    dev_msg = ""
    mq = Marquee()
    dirty = True

    device_name = _load_device_name(ctx.storage)
    home_grid = _load_home_grid(ctx.storage)
    store_url = _load_store_url(ctx.storage)
    cur_pin = get_passcode()
    pin_val = ("%d桁" % len(cur_pin)) if cur_pin else "OFF"
    auto_lock = bool(ctx.storage.load("auto_sleep_lock", True))
    anim_on = bool(ctx.storage.load("animation", True))
    dev_mode = bool(ctx.storage.load("dev_mode", False))

    parsed_theme = _parse_hex_color(ctx.storage.load("theme_color", "#00FF00"))
    if parsed_theme is None:
        theme_hex = "#00FF00"
        theme_rgb = (0, 255, 0)
    else:
        theme_hex, r, g, b = parsed_theme
        theme_rgb = (r, g, b)

    while True:
        tabs = ("設定", "情報", "開発") if dev_mode else ("設定", "情報")
        if tab >= len(tabs):
            tab = len(tabs) - 1

        cur_ssid = ctx.net.current_ssid()
        wifi_val = cur_ssid if cur_ssid else "未設定"
        items = (
            ("端末名", device_name),
            ("WiFi設定", wifi_val),
            ("パスコード", pin_val),
            ("テーマカラー", theme_hex),
            ("ホーム表示", "%dx%d" % (home_grid, home_grid)),
            ("画面の明るさ", "%d%%" % ctx.power.get_brightness()),
            ("自動スリープ", _fmt_idle(ctx.power.get_idle_seconds())),
            ("自動スリープ時ロック", "ON" if auto_lock else "OFF"),
            ("アニメーション", "ON" if anim_on else "OFF"),
            ("時刻同期", "実行"),
            ("スリープ", "実行"),
            ("データ初期化", "実行"),
        )
        if cursor >= len(items):
            cursor = len(items) - 1
        if cursor < top:
            top = cursor
        elif cursor >= top + 5:
            top = cursor - 4

        if info_rows is not None:
            if info_cursor < info_top:
                info_top = info_cursor
            elif info_cursor >= info_top + 6:
                info_top = info_cursor - 5

        hl_bg = _sel_bg(s, theme_rgb)

        if dirty and ctx.power.screen_on():
            s.clear()
            _draw_tabs(s, tabs, tab)
            if tab == 0:
                mq.begin(("set", cursor, device_name, wifi_val))
                _draw_settings(ctx, items, cursor, top, msg, hl_bg, mq=mq)
            elif tab == 1:
                if info_rows is None:
                    info_rows = _gather_info(ctx)
                mq.begin(("info", info_cursor))
                _draw_info(s, info_rows, info_cursor, info_top, info_msg, hl_bg, mq=mq)
            else:
                mq.begin(("dev", dev_cursor, store_url))
                _draw_dev(s, dev_cursor, dev_msg, hl_bg, store_url, mq=mq)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e in ("back", "b"):
            return
        elif e == "right":
            tab = (tab + 1) % len(tabs)
            build_taps = 0
            info_msg = ""
            dev_msg = ""
            if tab == 1:
                info_rows = _gather_info(ctx)
            dirty = True
        elif e == "left":
            tab = (tab - 1) % len(tabs)
            build_taps = 0
            info_msg = ""
            dev_msg = ""
            if tab == 1:
                info_rows = _gather_info(ctx)
            dirty = True
        elif tab == 0:
            if e == "up":
                cursor = (cursor - 1) % len(items)
                msg = ""
                dirty = True
            elif e == "down":
                cursor = (cursor + 1) % len(items)
                msg = ""
                dirty = True
            elif e in ("a", "press"):
                if cursor == 0:
                    ctx.input.clear()
                    raw_name = input_text(ctx, title="端末名", initial=device_name, max_len=16, allow_jp=True)
                    ctx.input.clear()
                    if raw_name is not None:
                        new_name = raw_name.strip()
                        if not new_name:
                            new_name = DEFAULT_DEVICE_NAME
                        device_name = new_name
                        ctx.storage.save("device_name", device_name)
                        ctx.net.set_hostname(device_name)
                        if is_ascii_name(device_name):
                            msg = "端末名を保存しました"
                        else:
                            msg = "端末名を保存(表示用)"
                elif cursor == 1:
                    ctx.input.clear()
                    msg = _wifi_setup(ctx, hl_bg)
                    ctx.input.clear()
                elif cursor == 2:
                    ctx.input.clear()
                    msg = _passcode_setup(ctx, hl_bg)
                    cur_pin = get_passcode()
                    pin_val = ("%d桁" % len(cur_pin)) if cur_pin else "OFF"
                    ctx.input.clear()
                elif cursor == 3:
                    ctx.input.clear()
                    raw_col = input_text(ctx, title="カラーコード(#RRGGBB)", initial=theme_hex, max_len=7, allow_jp=False)
                    ctx.input.clear()
                    if raw_col is not None:
                        parsed = _parse_hex_color(raw_col)
                        if parsed is None:
                            msg = "無効なカラーコードです"
                        elif parsed[1] + parsed[2] + parsed[3] < 60:
                            msg = "暗すぎる色は指定不可"
                        else:
                            theme_hex, r, g, b = parsed
                            theme_rgb = (r, g, b)
                            s.GREEN = s.rgb(r, g, b)
                            ctx.storage.save("theme_color", theme_hex)
                            msg = "テーマカラーを変更しました"
                elif cursor == 4:
                    idx = GRID_STEPS.index(home_grid) if home_grid in GRID_STEPS else 0
                    home_grid = GRID_STEPS[(idx + 1) % len(GRID_STEPS)]
                    ctx.storage.save("home_grid", home_grid)
                    msg = "ホーム表示: %dx%d" % (home_grid, home_grid)
                elif cursor == 5:
                    cur = ctx.power.get_brightness()
                    idx = BRIGHTNESS_STEPS.index(cur) if cur in BRIGHTNESS_STEPS else 0
                    nxt = BRIGHTNESS_STEPS[(idx + 1) % len(BRIGHTNESS_STEPS)]
                    ctx.power.set_brightness(nxt)
                    ctx.storage.save("brightness", nxt)
                    msg = "明るさを保存しました"
                elif cursor == 6:
                    cur = ctx.power.get_idle_seconds()
                    idx = IDLE_STEPS.index(cur) if cur in IDLE_STEPS else 0
                    nxt = IDLE_STEPS[(idx + 1) % len(IDLE_STEPS)]
                    ctx.power.set_idle_seconds(nxt)
                    ctx.storage.save("idle_seconds", nxt)
                    msg = "スリープ設定を保存しました"
                elif cursor == 7:
                    auto_lock = not auto_lock
                    set_auto_sleep_lock(auto_lock)
                    ctx.storage.save("auto_sleep_lock", auto_lock)
                    msg = "自動スリープ時ロック: " + ("ON" if auto_lock else "OFF")
                elif cursor == 8:
                    anim_on = not anim_on
                    ctx.storage.save("animation", anim_on)
                    msg = "アニメーション: " + ("ON" if anim_on else "OFF")
                elif cursor == 9:
                    ctx.loading("loading...", sync=True)
                    ok = ctx.net.sync_time()
                    ctx.input.clear()
                    msg = "時刻を同期しました" if ok else "同期失敗(WiFi未接続)"
                elif cursor == 10:
                    notify_manual_sleep()
                    ctx.power.backlight(False)
                    ctx.input.clear()
                    time.sleep_ms(120)
                    return
                elif cursor == 11:
                    ctx.input.clear()
                    if _confirm_reset_data(ctx):
                        s.clear()
                        t1 = "初期化中..."
                        t2 = "自動で再起動します"
                        s.text(t1, (240 - s.text_width(t1, 1)) // 2, 92, s.WHITE, 1)
                        s.text(t2, (240 - s.text_width(t2, 1)) // 2, 118, s.GREEN, 1)
                        s.show()
                        default_apps = _load_default_apps()
                        _rmtree("/data")
                        try:
                            os.mkdir("/data")
                        except OSError:
                            pass
                        _rmtree("/shots")
                        try:
                            os.mkdir("/shots")
                        except OSError:
                            pass
                        _cleanup_non_default_apps(default_apps)
                        time.sleep_ms(600)
                        import machine
                        machine.reset()
                    ctx.input.clear()
                mq.reset()
                dirty = True
        elif tab == 1:
            if info_rows is None:
                info_rows = _gather_info(ctx)
            if e == "up":
                info_cursor = (info_cursor - 1) % len(info_rows)
                build_taps = 0
                info_msg = ""
                dirty = True
            elif e == "down":
                info_cursor = (info_cursor + 1) % len(info_rows)
                build_taps = 0
                info_msg = ""
                dirty = True
            elif e in ("a", "press"):
                key = info_rows[info_cursor][0]
                if key == "ビルド":
                    if dev_mode:
                        info_msg = "すでに開発者モードです"
                    else:
                        build_taps += 1
                        rem = 7 - build_taps
                        if rem <= 0:
                            dev_mode = True
                            ctx.storage.save("dev_mode", True)
                            build_taps = 0
                            info_msg = "開発者メニューを有効化"
                        elif rem <= 3:
                            info_msg = "あと%d回で開発者になります" % rem
                elif key == "クレジットと謝辞":
                    build_taps = 0
                    info_msg = ""
                    ctx.input.clear()
                    _show_credits(ctx)
                    ctx.input.clear()
                else:
                    build_taps = 0
                    info_rows = _gather_info(ctx)
                    info_msg = "情報を更新しました"
                mq.reset()
                dirty = True
        else:
            if e == "up":
                dev_cursor = (dev_cursor - 1) % 4
                dev_msg = ""
                dirty = True
            elif e == "down":
                dev_cursor = (dev_cursor + 1) % 4
                dev_msg = ""
                dirty = True
            elif e in ("a", "press"):
                if dev_cursor == 0:
                    gc.collect()
                    dev_msg = "RAM解放: %.1f KB" % (gc.mem_free() / 1024.0)
                elif dev_cursor == 1:
                    ctx.input.clear()
                    try:
                        from launcher import dev_editor
                        dev_msg = dev_editor.run(ctx)
                    except Exception as ex:
                        dev_msg = "エラー: " + str(ex)[:18]
                    finally:
                        sys.modules.pop("launcher.dev_editor", None)
                        gc.collect()
                    ctx.input.clear()
                elif dev_cursor == 2:
                    ctx.input.clear()
                    raw_url = input_text(ctx, title="ストアURL(空で初期値)", initial=store_url, max_len=128, allow_jp=False)
                    ctx.input.clear()
                    if raw_url is not None:
                        u = raw_url.strip()
                        if not u:
                            store_url = DEFAULT_STORE_URL
                            ctx.storage.save("store_url", store_url)
                            dev_msg = "初期URLに戻しました"
                        elif u.startswith("http://") or u.startswith("https://"):
                            store_url = u
                            ctx.storage.save("store_url", store_url)
                            dev_msg = "ストアURLを保存しました"
                        else:
                            dev_msg = "http(s)://から入力"
                elif dev_cursor == 3:
                    store_url = DEFAULT_STORE_URL
                    ctx.storage.save("store_url", store_url)
                    dev_msg = "初期URLに戻しました"
                mq.reset()
                dirty = True

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)