import time
from launcher.ctx import ICON_BACKSPACE_HEX

ICON_INFO_HEX = (
    "000000000000000000000000000ff000"
    "007ffe0000fc3f0001e0078003c003c0"
    "0703c0e00f07f0f00e0e70701c0c3838"
    "1c0038381c0030381c0070181800e018"
    "1801c018180180181c0180381c000038"
    "1c0000380e0180700f03c0f0070180e0"
    "03c003c001e0078000fe3f00007ffe00"
    "000ff000000000000000000000000000"
)

JP_PAGE1 = (
    ("あ", "か", "さ", "た", "な", "は", "ま", "や", "ら", "わ"),
    ("い", "き", "し", "ち", "に", "ひ", "み", "ゆ", "り", "を"),
    ("う", "く", "す", "つ", "ぬ", "ふ", "む", "よ", "る", "ん"),
    ("え", "け", "せ", "て", "ね", "へ", "め", "ー", "れ", "、"),
    ("お", "こ", "そ", "と", "の", "ほ", "も", "゛゜小", "ろ", "。"),
)

EN_LOWER = (
    ("1", "2", "3", "4", "5", "6", "7", "8", "9", "0"),
    ("q", "w", "e", "r", "t", "y", "u", "i", "o", "p"),
    ("a", "s", "d", "f", "g", "h", "j", "k", "l", "-"),
    ("z", "x", "c", "v", "b", "n", "m", "_", ".", "/"),
)

EN_UPPER = (
    ("!", "@", "#", "$", "%", "&", "*", "(", ")", "+"),
    ("Q", "W", "E", "R", "T", "Y", "U", "I", "O", "P"),
    ("A", "S", "D", "F", "G", "H", "J", "K", "L", ":"),
    ("Z", "X", "C", "V", "B", "N", "M", "?", "=", "~"),
)

_DAKUTEN_CYCLE = (
    ("か", "が"), ("き", "ぎ"), ("く", "ぐ"), ("け", "げ"), ("こ", "ご"),
    ("さ", "ざ"), ("し", "じ"), ("す", "ず"), ("せ", "ぜ"), ("そ", "ぞ"),
    ("た", "だ"), ("ち", "ぢ"), ("つ", "づ", "っ"), ("て", "で"), ("と", "ど"),
    ("は", "ば", "ぱ"), ("ひ", "び", "ぴ"), ("ふ", "ぶ", "ぷ"), ("へ", "べ", "ぺ"), ("ほ", "ぼ", "ぽ"),
    ("あ", "ぁ"), ("い", "ぃ"), ("う", "ぅ", "ゔ"), ("え", "ぇ"), ("お", "ぉ"),
    ("や", "ゃ"), ("ゆ", "ゅ"), ("よ", "ょ"), ("わ", "ゎ"),
)

_MOD_MAP = {}
for _grp in _DAKUTEN_CYCLE:
    for _i, _ch in enumerate(_grp):
        _MOD_MAP[_ch] = _grp[(_i + 1) % len(_grp)]


def _draw_input_bar(s, text, cur, bar_focus):
    bx, by, bw, bh = 6, 25, 228, 25
    bg = s.rgb(28, 42, 34) if bar_focus else s.rgb(24, 28, 34)
    bd = s.GREEN if bar_focus else s.rgb(75, 80, 90)
    s.rect(bx, by, bw, bh, bg, True)
    s.rect(bx, by, bw, bh, bd, False)

    max_w = 202 if bar_focus else 216
    start = 0
    while start < cur and s.text_width(text[start:cur], 1) > max_w - 16:
        start += 1

    vis = ""
    w = 0
    cur_px = 0
    for idx in range(start, len(text) + 1):
        if idx == cur:
            cur_px = w
        if idx == len(text):
            break
        ch = text[idx]
        cw = s.text_width(ch, 1)
        if w + cw > max_w:
            break
        vis += ch
        w += cw

    tx = bx + 6
    ty = by + 4
    if vis:
        s.text(vis, tx, ty, s.WHITE, 1)

    cx = tx + cur_px
    s.rect(cx, by + 4, 2, 17, s.GREEN, True)

    if bar_focus:
        s.text("<>", bx + bw - 20, ty, s.GREEN, 1)


def _draw_help_popup(s):
    px, py, pw, ph = 14, 30, 212, 180
    s.rect(px, py, pw, ph, s.rgb(18, 22, 28), True)
    s.rect(px, py, pw, ph, s.GREEN, False)
    s.rect(px + 1, py + 1, pw - 2, ph - 2, s.GREEN, False)

    title = "入力の操作説明"
    s.text(title, (240 - s.text_width(title, 1)) // 2, py + 10, s.GREEN, 1)
    s.rect(px + 10, py + 30, pw - 20, 1, s.rgb(60, 68, 78), True)

    lines = (
        "上端で上 : カーソル移動",
        "B : 1文字削除",
        "X : 文字種切替",
        "Y : 入力確定",
        "Y長押 : キャンセル",
    )
    for i, line in enumerate(lines):
        s.text(line, px + 14, py + 40 + i * 22, s.WHITE, 1)

    close_msg = "何かボタンを押すと戻る"
    s.text(close_msg, (240 - s.text_width(close_msg, 1)) // 2, py + ph - 24, s.rgb(160, 160, 160), 1)


def input_text(ctx, title="", initial="", max_len=64, allow_jp=True):
    s = ctx.screen
    text = initial[:max_len] if initial else ""
    cur = len(text)
    mode = 0 if allow_jp else 1
    bar_focus = False
    help_open = False
    kx = 0
    ky = 0
    dirty = True

    while True:
        grid = JP_PAGE1 if mode == 0 else (EN_LOWER if mode == 1 else EN_UPPER)
        rows = len(grid)
        total_rows = rows + 1

        if ky >= total_rows:
            ky = total_rows - 1

        mode_label = "英数" if mode == 0 else ("大文字" if mode == 1 else ("かな" if allow_jp else "英小"))
        bottom_actions = (mode_label, "空白", "del", "決定", "help")

        if ky < rows:
            cols = len(grid[ky])
            if kx >= cols:
                kx = cols - 1
        else:
            if kx >= len(bottom_actions):
                kx = len(bottom_actions) - 1

        if dirty and ctx.power.screen_on():
            s.clear()
            if title:
                s.text(title[:18], 8, 5, s.GREEN, 1)
            cnt = "%d/%d" % (len(text), max_len)
            s.text(cnt, 232 - s.text_width(cnt, 1), 5, s.rgb(160, 160, 160), 1)

            _draw_input_bar(s, text, cur, bar_focus)

            y0 = 54
            kh = 27 if rows == 5 else 33
            gy = 2

            for r in range(rows):
                row_keys = grid[r]
                kw = 22
                gx = 1
                x0 = (240 - (kw * 10 + gx * 9)) // 2
                y = y0 + r * (kh + gy)
                for c, ch in enumerate(row_keys):
                    x = x0 + c * (kw + gx)
                    sel = (not bar_focus and ky == r and kx == c)
                    bg = s.GREEN if sel else s.rgb(32, 36, 44)
                    fg = s.BLACK if sel else s.WHITE
                    s.rect(x, y, kw, kh, bg, True)
                    if len(ch) == 1:
                        tw = s.text_width(ch, 1)
                        s.text(ch, x + (kw - tw) // 2, y + (kh - 16) // 2, fg, 1)
                    else:
                        s.text("濁", x + (kw - 16) // 2, y + (kh - 16) // 2, fg, 1)

            by = y0 + rows * (kh + gy) + 1
            bh = 28
            bw_list = (52, 44, 40, 50, 36)
            bx = 5
            for c, act in enumerate(bottom_actions):
                bw = bw_list[c]
                sel = (not bar_focus and ky == rows and kx == c)
                if sel:
                    bg = s.GREEN
                    fg = s.BLACK
                elif act == "決定":
                    bg = s.rgb(32, 68, 44)
                    fg = s.GREEN
                else:
                    bg = s.rgb(44, 48, 58)
                    fg = s.WHITE
                s.rect(bx, by, bw, bh, bg, True)
                if act == "del":
                    s.bitmap(32, 32, ICON_BACKSPACE_HEX, bx + (bw - 32) // 2, by - 2, fg, 1)
                elif act == "help":
                    s.bitmap(32, 32, ICON_INFO_HEX, bx + (bw - 32) // 2, by - 2, fg, 1)
                else:
                    tw = s.text_width(act, 1)
                    s.text(act, bx + (bw - tw) // 2, by + 6, fg, 1)
                bx += bw + 2

            if help_open:
                _draw_help_popup(s)

            s.show()
            dirty = False

        e = ctx.input.poll()
        if help_open:
            if e == "wake":
                dirty = True
            elif e is not None:
                help_open = False
                dirty = True
            time.sleep_ms(15)
            continue

        if e == "wake":
            dirty = True
        elif e == "back":
            return None
        elif e == "y":
            return text
        elif e == "x":
            if allow_jp:
                mode = (mode + 1) % 3
            else:
                mode = 2 if mode == 1 else 1
            dirty = True
        elif e == "b":
            if cur > 0:
                text = text[:cur - 1] + text[cur:]
                cur -= 1
                dirty = True
        elif bar_focus:
            if e == "left":
                if cur > 0:
                    cur -= 1
                    dirty = True
            elif e == "right":
                if cur < len(text):
                    cur += 1
                    dirty = True
            elif e in ("down", "a", "press"):
                bar_focus = False
                dirty = True
        else:
            if e == "up":
                if ky == 0:
                    bar_focus = True
                else:
                    ky -= 1
                dirty = True
            elif e == "down":
                if ky < total_rows - 1:
                    ky += 1
                    dirty = True
            elif e == "right":
                n_cols = len(bottom_actions) if ky == rows else len(grid[ky])
                kx = (kx + 1) % n_cols
                dirty = True
            elif e == "left":
                n_cols = len(bottom_actions) if ky == rows else len(grid[ky])
                kx = (kx - 1) % n_cols
                dirty = True
            elif e in ("a", "press"):
                if ky < rows:
                    ch = grid[ky][kx]
                    if ch == "゛゜小":
                        if cur > 0 and text[cur - 1] in _MOD_MAP:
                            text = text[:cur - 1] + _MOD_MAP[text[cur - 1]] + text[cur:]
                            dirty = True
                    else:
                        if len(text) < max_len:
                            text = text[:cur] + ch + text[cur:]
                            cur += 1
                            dirty = True
                else:
                    act = bottom_actions[kx]
                    if act == "決定":
                        return text
                    elif act == "help":
                        help_open = True
                        dirty = True
                    elif act == "del":
                        if cur > 0:
                            text = text[:cur - 1] + text[cur:]
                            cur -= 1
                            dirty = True
                    elif act == "空白":
                        if len(text) < max_len:
                            text = text[:cur] + " " + text[cur:]
                            cur += 1
                            dirty = True
                    else:
                        if allow_jp:
                            mode = (mode + 1) % 3
                        else:
                            mode = 2 if mode == 1 else 1
                        dirty = True

        time.sleep_ms(15)