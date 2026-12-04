import time

from launcher.keyboard import input_text
from launcher.marquee import Marquee, fit_text

NAME = "メトロノーム"
ICON = "32x32:0000000000000000000ff000001ff80000181860001818c000300cc000318d8000300f800060078000618f0000600e0000600e0000c19b0000c01b0000c033000181b18001806180018061800300c0c00300c0c0030180c003ffffc007ffffe0060000600603c0600c0000300ffffff00ffffff003c003c00000000000000000"

MIN_BPM = 30
MAX_BPM = 300
MAX_PRESETS = 12
MAX_TITLE_LEN = 14

SIGNATURES = (
    ("4/4", 4),
    ("3/4", 3),
    ("2/4", 2),
    ("6/8", 6),
    ("なし", 1),
)


def _fit_text(s, text, max_w):
    return fit_text(s, text, max_w)


def _draw_fitted_center(s, raw, x0, y, max_w, col, mq=None):
    if s.text_width(raw, 1) <= max_w:
        s.text(raw, x0 + (max_w - s.text_width(raw, 1)) // 2, y, col, 1)
    else:
        disp = mq.text(s, raw, max_w) if mq is not None else _fit_text(s, raw, max_w)
        s.text(disp, x0, y, col, 1)


def _clamp_bpm(val):
    try:
        v = int(val)
    except Exception:
        return 120
    if v < MIN_BPM:
        return MIN_BPM
    if v > MAX_BPM:
        return MAX_BPM
    return v


def _clamp_sig(val):
    try:
        v = int(val)
    except Exception:
        return 0
    if 0 <= v < len(SIGNATURES):
        return v
    return 0


def _load_presets(storage):
    raw = storage.load("presets", [])
    if not isinstance(raw, list):
        return []
    out = []
    for it in raw:
        if isinstance(it, dict):
            bpm = _clamp_bpm(it.get("bpm", 120))
            sig = _clamp_sig(it.get("sig", 0))
            title = it.get("title")
            if not isinstance(title, str) or not title.strip():
                title = "%d BPM" % bpm
            out.append({
                "title": title.strip()[:MAX_TITLE_LEN],
                "bpm": bpm,
                "sig": sig,
            })
        if len(out) >= MAX_PRESETS:
            break
    return out


def _save_presets(storage, presets):
    storage.save("presets", presets[:MAX_PRESETS])


def _draw_frame_flash(s, color, thick):
    s.rect(0, 0, 240, thick, color, True)
    s.rect(0, 240 - thick, 240, thick, color, True)
    s.rect(0, 0, thick, 240, color, True)
    s.rect(240 - thick, 0, thick, 240, color, True)


def _draw_main(ctx, bpm, sig_idx, playing, beat_idx, beat_count, progress, flash_on, tap_flash, active_preset, msg, mq=None):
    s = ctx.screen
    s.clear()

    sig_label, beats = SIGNATURES[sig_idx]
    is_strong = (beat_idx == 0 and beats > 1)

    if playing and flash_on:
        if is_strong:
            _draw_frame_flash(s, s.GREEN, 6)
        else:
            _draw_frame_flash(s, s.WHITE, 4)
    elif tap_flash:
        _draw_frame_flash(s, s.rgb(90, 200, 255), 4)
    else:
        s.rect(0, 0, 240, 240, s.rgb(34, 38, 46), False)

    head_title = active_preset if active_preset else "メトロノーム"
    if mq is not None:
        mq.begin(("metro_main", head_title))
    head_disp = mq.text(s, head_title, 126) if mq is not None else _fit_text(s, head_title, 126)
    s.text(head_disp, 10, 8, s.GREEN if playing else s.WHITE, 1)

    st_txt = "PLAY" if playing else "STOP"
    st_w = s.text_width(st_txt, 1)
    sig_w = s.text_width(sig_label, 1)
    sig_x = 228 - sig_w
    st_x = sig_x - st_w - 12
    s.text(st_txt, st_x, 8, s.GREEN if playing else s.rgb(120, 126, 138), 1)
    s.text(sig_label, sig_x, 8, s.WHITE, 1)
    s.rect(8, 28, 224, 1, s.rgb(48, 54, 64), True)

    bpm_str = str(bpm)
    num_w = s.text_width(bpm_str, 3)
    unit_w = s.text_width("BPM", 1)
    total_w = num_w + 6 + unit_w
    nx = (240 - total_w) // 2
    if playing and flash_on:
        num_col = s.GREEN if is_strong else s.WHITE
    elif tap_flash:
        num_col = s.rgb(120, 220, 255)
    else:
        num_col = s.WHITE
    s.text(bpm_str, nx, 34, num_col, 3)
    s.text("BPM", nx + num_w + 6, 62, s.rgb(165, 172, 184), 1)

    lamp_y = 92
    lamp_h = 30
    if beats == 1:
        lw = 128
        lx = (240 - lw) // 2
        if playing and flash_on:
            bg = s.GREEN
            bd = s.WHITE
            fg = s.BLACK
        elif playing:
            bg = s.rgb(26, 56, 36)
            bd = s.GREEN
            fg = s.GREEN
        else:
            bg = s.rgb(22, 26, 34)
            bd = s.rgb(55, 62, 74)
            fg = s.rgb(130, 136, 148)
        s.rect(lx, lamp_y, lw, lamp_h, bg, True)
        s.rect(lx, lamp_y, lw, lamp_h, bd, False)
        lbl = "BEAT"
        s.text(lbl, lx + (lw - s.text_width(lbl, 1)) // 2, lamp_y + 7, fg, 1)
    else:
        gap = 6
        bw = (212 - gap * (beats - 1)) // beats
        row_w = bw * beats + gap * (beats - 1)
        x0 = (240 - row_w) // 2
        for i in range(beats):
            bx = x0 + i * (bw + gap)
            is_cur = playing and (i == beat_idx)
            if is_cur and flash_on:
                if i == 0:
                    bg = s.GREEN
                    bd = s.WHITE
                    fg = s.BLACK
                else:
                    bg = s.WHITE
                    bd = s.WHITE
                    fg = s.BLACK
            elif is_cur:
                if i == 0:
                    bg = s.rgb(26, 78, 42)
                    bd = s.GREEN
                    fg = s.GREEN
                else:
                    bg = s.rgb(66, 74, 88)
                    bd = s.WHITE
                    fg = s.WHITE
            else:
                bg = s.rgb(22, 26, 34)
                bd = s.rgb(75, 115, 85) if i == 0 else s.rgb(52, 58, 70)
                fg = s.rgb(155, 162, 174)
            s.rect(bx, lamp_y, bw, lamp_h, bg, True)
            s.rect(bx, lamp_y, bw, lamp_h, bd, False)
            if is_cur:
                s.rect(bx + 1, lamp_y + 1, bw - 2, lamp_h - 2, bd, False)
            num_t = str(i + 1)
            s.text(num_t, bx + (bw - s.text_width(num_t, 1)) // 2, lamp_y + 7, fg, 1)

    tx, ty, tw, th = 14, 134, 212, 32
    s.rect(tx, ty, tw, th, s.rgb(18, 22, 28), True)
    s.rect(tx, ty, tw, th, s.rgb(55, 62, 74), False)
    s.rect(tx + tw // 2 - 1, ty + 2, 2, th - 4, s.rgb(42, 48, 58), True)
    s.rect(tx + tw // 4, ty + 8, 1, th - 16, s.rgb(36, 40, 50), True)
    s.rect(tx + (tw * 3) // 4, ty + 8, 1, th - 16, s.rgb(36, 40, 50), True)

    going_right = (beat_count % 2 == 0)
    bump_col = s.GREEN if is_strong else s.WHITE
    idle_bump = s.rgb(48, 54, 66)
    left_bump = bump_col if (playing and flash_on and going_right) else idle_bump
    right_bump = bump_col if (playing and flash_on and not going_right) else idle_bump
    s.rect(tx, ty, 6, th, left_bump, True)
    s.rect(tx + tw - 6, ty, 6, th, right_bump, True)

    mw = 18
    x_min = tx + 7
    x_max = tx + tw - 7 - mw
    span = x_max - x_min

    if playing:
        if going_right:
            mx = x_min + int(span * progress)
            trail_x = max(x_min, mx - 26)
            trail_w = mx - trail_x
        else:
            mx = x_max - int(span * progress)
            trail_x = mx + mw
            trail_w = min(x_max + mw, trail_x + 26) - trail_x

        if trail_w > 0:
            t_col = s.rgb(24, 72, 38) if is_strong else s.rgb(56, 62, 74)
            s.rect(trail_x, ty + 8, trail_w, th - 16, t_col, True)

        if flash_on:
            m_col = s.GREEN if is_strong else s.WHITE
        else:
            m_col = s.GREEN if is_strong else s.rgb(210, 216, 226)
        s.rect(mx, ty + 4, mw, th - 8, m_col, True)
    else:
        mx = (x_min + x_max) // 2
        s.rect(mx, ty + 4, mw, th - 8, s.rgb(90, 96, 110), True)

    if msg:
        m_disp = _fit_text(s, msg, 220)
        s.text(m_disp, (240 - s.text_width(m_disp, 1)) // 2, 174, s.GREEN, 1)
    else:
        sub = "X連打でBPM計測"
        s.text(sub, (240 - s.text_width(sub, 1)) // 2, 174, s.rgb(120, 126, 138), 1)

    h1 = "A:再生/停止 X:TAP Y:拍子"
    h2 = "十字:BPM 押込:保存 B:戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 198, s.rgb(150, 154, 164), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 215, s.rgb(150, 154, 164), 1)
    s.show()


def _confirm_delete(ctx, title):
    s = ctx.screen
    sel = 1
    mq = Marquee()
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            mq.begin(("metro_del", sel))
            bx, by, bw, bh = 18, 66, 204, 108
            s.rect(bx, by, bw, bh, s.rgb(20, 24, 30), True)
            s.rect(bx, by, bw, bh, s.RED, False)
            m1 = "プリセットを削除しますか?"
            s.text(m1, (240 - s.text_width(m1, 1)) // 2, by + 12, s.WHITE, 1)
            _draw_fitted_center(s, title, bx + 10, by + 34, bw - 20, s.rgb(180, 185, 195), mq=mq)
            for i, label in enumerate(("削除", "キャンセル")):
                rx = bx + 14 + i * 92
                ry = by + 64
                is_s = (i == sel)
                bg = (s.RED if i == 0 else s.GREEN) if is_s else s.rgb(36, 40, 50)
                fg = s.BLACK if is_s else s.WHITE
                s.rect(rx, ry, 84, 28, bg, True)
                s.text(label, rx + (84 - s.text_width(label, 1)) // 2, ry + 6, fg, 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e in ("left", "right"):
            sel ^= 1
            dirty = True
        elif e in ("b", "back"):
            return False
        elif e in ("a", "press"):
            return sel == 0

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)


def _draw_presets(ctx, presets, cursor, top, bpm, sig_idx, msg, mq=None):
    s = ctx.screen
    s.clear()
    if mq is not None:
        mq.begin(("metro_pre", cursor, len(presets)))
    s.text("プリセット", 10, 6, s.GREEN, 1)
    cnt = "%d/%d" % (len(presets), MAX_PRESETS)
    s.text(cnt, 230 - s.text_width(cnt, 1), 6, s.rgb(160, 165, 175), 1)
    s.rect(0, 26, 240, 1, s.rgb(50, 55, 65), True)

    total = len(presets) + 1
    visible = 5
    for idx in range(top, min(top + visible, total)):
        y = 34 + (idx - top) * 29
        sel = (idx == cursor)
        if sel:
            s.rect(8, y - 3, 224, 24, s.rgb(26, 42, 34), True)
            s.rect(8, y - 3, 224, 24, s.GREEN, False)
        if idx == 0:
            label = "+ 現在を保存 (%d)" % bpm
            col = s.GREEN if sel else s.WHITE
            s.text(label, 14, y + 1, col, 1)
        else:
            p = presets[idx - 1]
            col = s.GREEN if sel else s.WHITE
            meta = "%d %s" % (p["bpm"], SIGNATURES[p["sig"]][0])
            mw = s.text_width(meta, 1)
            max_w = 204 - mw
            title = mq.text(s, p["title"], max_w) if (sel and mq is not None) else _fit_text(s, p["title"], max_w)
            s.text(title, 14, y + 1, col, 1)
            m_col = s.GREEN if sel else s.rgb(135, 145, 160)
            s.text(meta, 226 - mw, y + 1, m_col, 1)

    if msg:
        m_disp = _fit_text(s, msg, 224)
        s.text(m_disp, (240 - s.text_width(m_disp, 1)) // 2, 182, s.GREEN, 1)

    h1 = "上下:選択 A:読込/保存 X:削除"
    h2 = "B:戻る / Y長押:ホーム"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 202, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 219, s.rgb(150, 150, 150), 1)
    s.show()


def _presets_screen(ctx, presets, bpm, sig_idx):
    cursor = 0
    top = 0
    msg = ""
    mq = Marquee()
    dirty = True

    while True:
        total = len(presets) + 1
        if cursor >= total:
            cursor = total - 1
        if cursor < top:
            top = cursor
        elif cursor >= top + 5:
            top = cursor - 4

        if dirty and ctx.power.screen_on():
            _draw_presets(ctx, presets, cursor, top, bpm, sig_idx, msg, mq=mq)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e == "back":
            return ("exit",)
        elif e == "b":
            return ("close",)
        elif e == "up":
            cursor = (cursor - 1) % total
            msg = ""
            dirty = True
        elif e == "down":
            cursor = (cursor + 1) % total
            msg = ""
            dirty = True
        elif e == "x" and cursor > 0:
            idx = cursor - 1
            ctx.input.clear()
            if _confirm_delete(ctx, presets[idx]["title"]):
                presets.pop(idx)
                _save_presets(ctx.storage, presets)
                msg = "削除しました"
            ctx.input.clear()
            mq.reset()
            dirty = True
        elif e in ("a", "press"):
            if cursor == 0:
                if len(presets) >= MAX_PRESETS:
                    msg = "保存上限(%d件)です" % MAX_PRESETS
                    dirty = True
                else:
                    ctx.input.clear()
                    name = input_text(ctx, title="プリセット名(空で自動)", initial="", max_len=MAX_TITLE_LEN, allow_jp=True)
                    ctx.input.clear()
                    if name is not None:
                        title = name.strip()
                        if not title:
                            title = "%d BPM" % bpm
                        presets.insert(0, {
                            "title": title[:MAX_TITLE_LEN],
                            "bpm": bpm,
                            "sig": sig_idx,
                        })
                        _save_presets(ctx.storage, presets)
                        msg = "保存しました"
                        cursor = 1
                    mq.reset()
                    dirty = True
            else:
                p = presets[cursor - 1]
                return ("load", p["bpm"], p["sig"], p["title"])

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)


def run(ctx):
    bpm = _clamp_bpm(ctx.storage.load("bpm", 120))
    sig_idx = _clamp_sig(ctx.storage.load("sig", 0))
    presets = _load_presets(ctx.storage)

    playing = False
    beat_idx = 0
    beat_count = 0
    period_us = 60000000 // bpm
    beat_start_us = time.ticks_us()
    next_beat_us = time.ticks_add(beat_start_us, period_us)
    prev_flash = False

    tap_times = []
    tap_flash_until = 0
    prev_tap_flash = False

    active_preset = ""
    msg = ""
    mq = Marquee()
    dirty = True
    last_draw_us = 0

    try:
        while True:
            now_us = time.ticks_us()
            now_ms = time.ticks_ms()
            beats = SIGNATURES[sig_idx][1]

            if playing:
                if time.ticks_diff(now_us, next_beat_us) >= 0:
                    beat_count += 1
                    beat_idx = (beat_idx + 1) % beats
                    beat_start_us = next_beat_us
                    next_beat_us = time.ticks_add(beat_start_us, period_us)
                    if time.ticks_diff(now_us, next_beat_us) >= 0:
                        beat_start_us = now_us
                        next_beat_us = time.ticks_add(beat_start_us, period_us)
                    dirty = True

                elapsed_us = time.ticks_diff(now_us, beat_start_us)
                if elapsed_us < 0:
                    elapsed_us = 0
                progress = elapsed_us / period_us
                if progress > 1.0:
                    progress = 1.0
                flash_dur = 100000 if period_us > 200000 else (period_us // 2)
                flash_on = elapsed_us < flash_dur
                if flash_on != prev_flash:
                    prev_flash = flash_on
                    dirty = True
            else:
                progress = 0.5
                flash_on = False
                prev_flash = False

            tap_flash = tap_flash_until != 0 and time.ticks_diff(tap_flash_until, now_ms) > 0
            if not tap_flash and tap_flash_until != 0:
                tap_flash_until = 0
            if tap_flash != prev_tap_flash:
                prev_tap_flash = tap_flash
                dirty = True

            if ctx.power.screen_on() and mq.tick():
                dirty = True

            if ctx.power.screen_on():
                if dirty or (playing and time.ticks_diff(now_us, last_draw_us) >= 33000):
                    _draw_main(
                        ctx, bpm, sig_idx, playing, beat_idx, beat_count,
                        progress, flash_on, tap_flash, active_preset, msg, mq=mq,
                    )
                    last_draw_us = now_us
                    dirty = False

            e = ctx.input.poll()
            if e == "wake":
                if playing:
                    beat_start_us = time.ticks_us()
                    next_beat_us = time.ticks_add(beat_start_us, period_us)
                mq.reset()
                dirty = True
            elif e in ("b", "back"):
                return
            elif e == "a":
                playing = not playing
                ctx.power.keep_awake(playing)
                if playing:
                    beat_idx = 0
                    beat_count = 0
                    period_us = 60000000 // bpm
                    beat_start_us = time.ticks_us()
                    next_beat_us = time.ticks_add(beat_start_us, period_us)
                    msg = ""
                dirty = True
            elif e == "press":
                was_playing = playing
                if playing:
                    playing = False
                    ctx.power.keep_awake(False)
                ctx.input.clear()
                res = _presets_screen(ctx, presets, bpm, sig_idx)
                ctx.input.clear()
                if res[0] == "exit":
                    return
                if res[0] == "load":
                    bpm = res[1]
                    sig_idx = res[2]
                    active_preset = res[3]
                    ctx.storage.save("bpm", bpm)
                    ctx.storage.save("sig", sig_idx)
                    period_us = 60000000 // bpm
                    beat_idx = 0
                    beat_count = 0
                    msg = "読込: " + active_preset
                if was_playing:
                    playing = True
                    ctx.power.keep_awake(True)
                    beat_start_us = time.ticks_us()
                    next_beat_us = time.ticks_add(beat_start_us, period_us)
                mq.reset()
                dirty = True
            elif e == "x":
                t_now = time.ticks_ms()
                if tap_times and time.ticks_diff(t_now, tap_times[-1]) > 2000:
                    tap_times = []
                tap_times.append(t_now)
                if len(tap_times) > 8:
                    tap_times = tap_times[-8:]
                tap_flash_until = time.ticks_add(t_now, 110)
                if len(tap_times) >= 2:
                    total_ms = time.ticks_diff(tap_times[-1], tap_times[0])
                    if total_ms > 0:
                        avg_ms = total_ms / (len(tap_times) - 1)
                        bpm = _clamp_bpm(int(round(60000.0 / avg_ms)))
                        active_preset = ""
                        ctx.storage.save("bpm", bpm)
                        period_us = 60000000 // bpm
                        if playing:
                            beat_start_us = time.ticks_us()
                            next_beat_us = time.ticks_add(beat_start_us, period_us)
                        msg = "TAP: %d BPM (%d回)" % (bpm, len(tap_times))
                else:
                    msg = "TAP計測中... 続けて押す"
                dirty = True
            elif e == "y":
                sig_idx = (sig_idx + 1) % len(SIGNATURES)
                beat_idx = 0
                active_preset = ""
                ctx.storage.save("sig", sig_idx)
                msg = "拍子: " + SIGNATURES[sig_idx][0]
                dirty = True
            elif e in ("left", "right", "up", "down"):
                delta = 0
                if e == "right":
                    delta = 1
                elif e == "left":
                    delta = -1
                elif e == "up":
                    delta = 10
                elif e == "down":
                    delta = -10
                new_bpm = _clamp_bpm(bpm + delta)
                if new_bpm != bpm:
                    bpm = new_bpm
                    active_preset = ""
                    ctx.storage.save("bpm", bpm)
                    period_us = 60000000 // bpm
                    if playing:
                        next_beat_us = time.ticks_add(beat_start_us, period_us)
                        if time.ticks_diff(time.ticks_us(), next_beat_us) >= 0:
                            beat_start_us = time.ticks_us()
                            next_beat_us = time.ticks_add(beat_start_us, period_us)
                    msg = ""
                    dirty = True

            time.sleep_ms(4 if playing else 15)
    finally:
        ctx.power.keep_awake(False)