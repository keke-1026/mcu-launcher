import gc
import os
import time

NAME = "設定"
ICON = "32x32:000000000000000000000000000ff000000ff000000e7000020e704003dc3bc007fc3fe00ff81ff00e2004701c03c0381e07e0780f0ff0f0078ff1e0039ff9c0039ff9c0078ff1e00f0ff0f01e07e0781c0180380e2004700ff81ff007fc3fe003dc3bc0020e7040000e7000000ff000000ff000000000000000000000000000"

TABS = ("設定", "情報")
BRIGHTNESS_STEPS = (100, 75, 50, 25)
IDLE_STEPS = (60, 180, 0, 30)

KB_MODES = ("abc", "ABC", "!@#")
KB_ROWS = (
    ("1234567890", "qwertyuiop", "asdfghjkl-", "zxcvbnm_./"),
    ("1234567890", "QWERTYUIOP", "ASDFGHJKL-", "ZXCVBNM_./"),
    ("!@#$%^&*()", "-_=+[]{}\\", ";:'\",.<>/?", "~`|?+=-_ 0"),
)


def _draw_tabs(s, tab):
    dim = s.rgb(120, 120, 120)
    for i, label in enumerate(TABS):
        x0 = i * 120
        col = s.GREEN if i == tab else dim
        s.text(label, x0 + (120 - s.text_width(label, 1)) // 2, 8, col, 1)
        if i == tab:
            s.rect(x0 + 24, 26, 72, 2, s.GREEN, True)
    s.rect(0, 29, 240, 1, s.rgb(50, 50, 50), True)


def _fmt_idle(sec):
    if sec <= 0:
        return "なし"
    return "%d秒" % sec


def _draw_settings(ctx, cursor, msg):
    s = ctx.screen
    cur_ssid = ctx.net.current_ssid()
    wifi_val = cur_ssid[:8] if cur_ssid else "未設定"
    items = (
        ("WiFi設定", wifi_val),
        ("画面の明るさ", "%d%%" % ctx.power.get_brightness()),
        ("自動スリープ", _fmt_idle(ctx.power.get_idle_seconds())),
        ("時刻同期", "実行"),
        ("スリープ", "実行"),
    )
    for i, (label, val) in enumerate(items):
        y = 38 + i * 28
        selected = (i == cursor)
        if selected:
            s.rect(8, y - 3, 224, 22, s.rgb(35, 55, 40), True)
        col = s.GREEN if selected else s.WHITE
        s.text(label, 14, y, col, 1)
        if val:
            s.text(val, 226 - s.text_width(val, 1), y, col, 1)

    if msg:
        s.text(msg, (240 - s.text_width(msg, 1)) // 2, 182, s.GREEN, 1)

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
        ssid = ctx.net.current_ssid()[:10]
        wifi_str = "%s (%d)" % (ssid, rssi) if rssi is not None else ssid
    else:
        ip = "0.0.0.0"
        wifi_str = "未接続"

    up_s = time.ticks_diff(time.ticks_ms(), ctx.boot_ms) // 1000
    up_str = "%02d:%02d:%02d" % (up_s // 3600, (up_s % 3600) // 60, up_s % 60)

    fc = getattr(ctx.screen, "_font_count", 0)
    font_str = "%d字" % fc if fc > 0 else "未読込"

    return (
        ("RAM空き", "%.1f KB" % mem_kb),
        ("保存空き", disk_str),
        ("WiFi", wifi_str),
        ("IP", ip),
        ("Ver.", "1.1"),
        ("稼働時間", up_str),
    )


def _draw_info(s, rows):
    for i, (k, v) in enumerate(rows):
        y = 38 + i * 25
        s.text(k, 12, y, s.rgb(160, 160, 160), 1)
        s.text(v, 228 - s.text_width(v, 1), y, s.WHITE, 1)

    h1 = "A:再計測 左右:タブ切替"
    h2 = "B / Y長押:ホームへ戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 202, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 219, s.rgb(150, 150, 150), 1)


def _draw_wifi_list(s, aps, cursor):
    s.clear()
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
                s.rect(6, y - 3, 228, 24, s.rgb(35, 55, 40), True)
            col = s.GREEN if sel else s.WHITE
            prefix = "*" if auth != 0 else " "
            label = prefix + ssid[:16]
            s.text(label, 10, y, col, 1)
            r_str = "%ddB" % rssi
            s.text(r_str, 230 - s.text_width(r_str, 1), y, col, 1)

    h1 = "上下:選択 A:決定 X:再検索"
    h2 = "B / Y長押:戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)
    s.show()


def _input_password(ctx, ssid):
    s = ctx.screen
    pw = ""
    mode = 0
    kx = 0
    ky = 0
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            title = "SSID:" + ssid[:18]
            s.text(title, 8, 6, s.GREEN, 1)
            m_str = "[" + KB_MODES[mode] + "]"
            s.text(m_str, 232 - s.text_width(m_str, 1), 6, s.WHITE, 1)

            s.rect(8, 26, 224, 24, s.rgb(35, 35, 45), True)
            disp_pw = (pw + "_")[-26:]
            s.text(disp_pw, 12, 30, s.WHITE, 1)

            rows = KB_ROWS[mode]
            for r in range(4):
                row_str = rows[r]
                for c in range(10):
                    bx = 10 + c * 22
                    by = 58 + r * 32
                    sel = (c == kx and r == ky)
                    if sel:
                        s.rect(bx, by, 20, 28, s.GREEN, True)
                    ch = row_str[c]
                    col = s.BLACK if sel else s.WHITE
                    s.text(ch, bx + 6, by + 6, col, 1)

            h1 = "A:入力 B:削除 X:文字種"
            h2 = "Y:接続確定 Y長押:中止"
            s.text(h1, (240 - s.text_width(h1, 1)) // 2, 198, s.rgb(150, 150, 150), 1)
            s.text(h2, (240 - s.text_width(h2, 1)) // 2, 216, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "back":
            return None
        elif e == "right":
            kx = (kx + 1) % 10
            dirty = True
        elif e == "left":
            kx = (kx - 1) % 10
            dirty = True
        elif e == "down":
            ky = (ky + 1) % 4
            dirty = True
        elif e == "up":
            ky = (ky - 1) % 4
            dirty = True
        elif e == "x":
            mode = (mode + 1) % 3
            dirty = True
        elif e in ("a", "press"):
            if len(pw) < 63:
                pw += KB_ROWS[mode][ky][kx]
                dirty = True
        elif e == "b":
            if pw:
                pw = pw[:-1]
                dirty = True
        elif e == "y":
            return pw

        time.sleep_ms(15)


def _wifi_setup(ctx):
    ctx.loading("loading...", sync=False)
    aps = ctx.net.scan_wifi()
    ctx.input.clear()
    cursor = 0
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            _draw_wifi_list(ctx.screen, aps, cursor)
            dirty = False

        e = ctx.input.poll()
        if e in ("back", "b"):
            return ""
        elif e == "x":
            ctx.loading("loading...", sync=False)
            aps = ctx.net.scan_wifi()
            ctx.input.clear()
            cursor = 0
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
                pw = _input_password(ctx, ssid)
                ctx.input.clear()
                if pw is None:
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

        time.sleep_ms(15)


def run(ctx):
    s = ctx.screen
    tab = 0
    cursor = 0
    msg = ""
    info_rows = None
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            _draw_tabs(s, tab)
            if tab == 0:
                _draw_settings(ctx, cursor, msg)
            else:
                if info_rows is None:
                    info_rows = _gather_info(ctx)
                _draw_info(s, info_rows)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e in ("back", "b"):
            return
        elif e == "right":
            tab = (tab + 1) % 2
            if tab == 1:
                info_rows = _gather_info(ctx)
            dirty = True
        elif e == "left":
            tab = (tab - 1) % 2
            if tab == 1:
                info_rows = _gather_info(ctx)
            dirty = True
        elif tab == 0:
            if e == "up":
                cursor = (cursor - 1) % 5
                msg = ""
                dirty = True
            elif e == "down":
                cursor = (cursor + 1) % 5
                msg = ""
                dirty = True
            elif e in ("a", "press"):
                if cursor == 0:
                    ctx.input.clear()
                    msg = _wifi_setup(ctx)
                    ctx.input.clear()
                elif cursor == 1:
                    cur = ctx.power.get_brightness()
                    idx = BRIGHTNESS_STEPS.index(cur) if cur in BRIGHTNESS_STEPS else 0
                    nxt = BRIGHTNESS_STEPS[(idx + 1) % len(BRIGHTNESS_STEPS)]
                    ctx.power.set_brightness(nxt)
                    ctx.storage.save("brightness", nxt)
                    msg = "明るさを保存しました"
                elif cursor == 2:
                    cur = ctx.power.get_idle_seconds()
                    idx = IDLE_STEPS.index(cur) if cur in IDLE_STEPS else 0
                    nxt = IDLE_STEPS[(idx + 1) % len(IDLE_STEPS)]
                    ctx.power.set_idle_seconds(nxt)
                    ctx.storage.save("idle_seconds", nxt)
                    msg = "スリープ設定を保存しました"
                elif cursor == 3:
                    ctx.loading("loading...", sync=True)
                    ok = ctx.net.sync_time()
                    ctx.input.clear()
                    msg = "時刻を同期しました" if ok else "同期失敗(WiFi未接続)"
                elif cursor == 4:
                    ctx.power.backlight(False)
                    ctx.input.clear()
                    time.sleep_ms(120)
                dirty = True
        else:
            if e in ("a", "press"):
                info_rows = _gather_info(ctx)
                dirty = True

        time.sleep_ms(15)