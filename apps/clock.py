import time

NAME = "時計"
ICON = "32x32:000000000000000000000000000ff000007ffe0000fc3f0001e0078003c003c0078001e00f0180f00e0180701c0180381c0180381c01803818018018180180181801c0181800e0381c0070381c0038381c001c380e0008700f0000f0070001e003c003c001e0078000fc3f00007ffe00000ff000000000000000000000000000"

TABS = ("時計", "タイマー", "計測")
WEEKDAYS = ("月", "火", "水", "木", "金", "土", "日")


def _weekday(y, m, d):
    if m < 3:
        y -= 1
        m += 12
    w = (y + y // 4 - y // 100 + y // 400 + (13 * m + 8) // 5 + d) % 7
    return WEEKDAYS[(w + 6) % 7]


def _draw_tabs(s, tab):
    dim = s.rgb(120, 120, 120)
    for i, label in enumerate(TABS):
        x0 = i * 80
        col = s.GREEN if i == tab else dim
        s.text(label, x0 + (80 - s.text_width(label, 1)) // 2, 8, col, 1)
        if i == tab:
            s.rect(x0 + 12, 26, 56, 2, s.GREEN, True)
    s.rect(0, 29, 240, 1, s.rgb(50, 50, 50), True)


def _draw_clock(ctx, sync_msg):
    s = ctx.screen
    t = ctx.time.now()
    if t is None:
        msg = "--:--"
        s.text(msg, (240 - s.text_width(msg, 4)) // 2, 70, s.WHITE, 4)
        sub = sync_msg if sync_msg else "WiFi時刻同期待ち"
        s.text(sub, (240 - s.text_width(sub, 1)) // 2, 144, s.rgb(160, 160, 160), 1)
    else:
        hm = "%02d:%02d" % (t[3], t[4])
        sec = ":%02d" % t[5]
        s.text(hm, 14, 70, s.WHITE, 4)
        s.text(sec, 178, 102, s.GREEN, 2)
        wd = _weekday(t[0], t[1], t[2])
        dt = "%04d/%02d/%02d (%s)" % (t[0], t[1], t[2], wd)
        s.text(dt, (240 - s.text_width(dt, 1)) // 2, 148, s.WHITE, 1)

    bg = ctx.timer.status_text() or ctx.sw.status_text()
    if bg:
        col = s.RED if ctx.timer.alarm_at is not None else s.GREEN
        s.text(bg, (240 - s.text_width(bg, 1)) // 2, 174, col, 1)
    elif sync_msg and t is not None:
        s.text(sync_msg, (240 - s.text_width(sync_msg, 1)) // 2, 174, s.GREEN, 1)

    h1 = "左右:タブ切替 A:時刻同期"
    h2 = "B / Y長押:ホームへ戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)


def _draw_timer(ctx, edit_sec):
    s = ctx.screen
    tm = ctx.timer
    editing = (not tm.running) and (tm.remain_ms == tm.duration_ms) and (tm.alarm_at is None)

    if tm.alarm_at is not None:
        st = "時間です!"
        st_col = s.RED
    elif tm.running:
        st = "カウント中"
        st_col = s.GREEN
    elif editing:
        st = "時間設定"
        st_col = s.rgb(170, 170, 170)
    else:
        st = "一時停止中"
        st_col = s.WHITE
    s.text(st, (240 - s.text_width(st, 1)) // 2, 44, st_col, 1)

    sec = (tm.remaining_ms() + 999) // 1000
    disp = "%02d:%02d" % (sec // 60, sec % 60)
    x0 = (240 - s.text_width(disp, 4)) // 2
    s.text(disp, x0, 74, s.RED if tm.alarm_at is not None else s.WHITE, 4)

    if editing:
        ux = x0 + (96 if edit_sec else 0)
        s.rect(ux, 144, 64, 3, s.GREEN, True)
        h1 = "上下:増減 押込:分/秒 A:開始"
        h2 = "B / Y長押:ホームへ戻る"
    else:
        h1 = "A:一時停止/再開 B:リセット"
        h2 = "Y長押:ホーム(裏で継続)"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)


def _draw_sw(ctx):
    s = ctx.screen
    sw = ctx.sw
    st = "計測中" if sw.running else "停止中"
    s.text(st, (240 - s.text_width(st, 1)) // 2, 44, s.GREEN if sw.running else s.WHITE, 1)

    ms = sw.current_ms()
    total_s = ms // 1000
    hm = "%02d:%02d" % (total_s // 60, total_s % 60)
    sub = ".%d" % ((ms % 1000) // 100)
    s.text(hm, 22, 74, s.WHITE, 4)
    s.text(sub, 186, 106, s.GREEN, 2)

    if sw.running:
        h1 = "A:停止 Y長押:ホーム(裏で継続)"
        h2 = ""
    else:
        h1 = "A:開始 B:リセット"
        h2 = "Y長押:ホームへ戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
    if h2:
        s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)


def run(ctx):
    s = ctx.screen
    tab = 0
    if ctx.timer.running or ctx.timer.alarm_at is not None:
        tab = 1
    elif ctx.sw.running or ctx.sw.elapsed_ms > 0:
        tab = 2
    edit_sec = False
    sync_msg = ""
    dirty = True
    last_draw = time.ticks_ms()

    while True:
        e = ctx.input.poll()
        if e == "back":
            return
        elif e == "right":
            tab = (tab + 1) % 3
            sync_msg = ""
            dirty = True
        elif e == "left":
            tab = (tab - 1) % 3
            sync_msg = ""
            dirty = True
        elif tab == 0:
            if e == "b":
                return
            elif e in ("a", "press"):
                ctx.loading("loading...", sync=True)
                ok = ctx.net.sync_time()
                sync_msg = "同期完了" if ok else "同期失敗"
                ctx.input.clear()
                dirty = True
        elif tab == 1:
            tm = ctx.timer
            editing = (not tm.running) and (tm.remain_ms == tm.duration_ms) and (tm.alarm_at is None)
            if tm.alarm_at is not None and e is not None:
                tm.reset()
                dirty = True
            elif editing:
                cur_s = tm.duration_ms // 1000
                m, sc = cur_s // 60, cur_s % 60
                if e == "up":
                    if edit_sec:
                        sc = (sc + 1) % 60
                    else:
                        m = (m + 1) % 100
                    tm.set_duration((m * 60 + sc) * 1000)
                    dirty = True
                elif e == "down":
                    if edit_sec:
                        sc = (sc - 1) % 60
                    else:
                        m = (m - 1) % 100
                    tm.set_duration((m * 60 + sc) * 1000)
                    dirty = True
                elif e == "press":
                    edit_sec = not edit_sec
                    dirty = True
                elif e == "a":
                    tm.start()
                    dirty = True
                elif e == "b":
                    return
            else:
                if e in ("a", "press"):
                    tm.toggle()
                    dirty = True
                elif e == "b":
                    tm.reset()
                    dirty = True
        elif tab == 2:
            if e in ("a", "press"):
                ctx.sw.toggle()
                dirty = True
            elif e == "b" and not ctx.sw.running:
                if ctx.sw.elapsed_ms > 0:
                    ctx.sw.reset()
                    dirty = True
                else:
                    return

        now = time.ticks_ms()
        interval = 200 if (tab == 2 and ctx.sw.running) else 350
        if time.ticks_diff(now, last_draw) >= interval:
            last_draw = now
            dirty = True

        if dirty and ctx.power.screen_on():
            s.clear()
            _draw_tabs(s, tab)
            if tab == 0:
                _draw_clock(ctx, sync_msg)
            elif tab == 1:
                _draw_timer(ctx, edit_sec)
            else:
                _draw_sw(ctx)
            s.show()
            dirty = False

#         time.sleep_ms(15)