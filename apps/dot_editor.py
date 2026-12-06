import gc
import json
import os
import socket
import sys
import time

import network

from launcher.net import DEFAULT_DEVICE_NAME, is_ascii_name
from launcher.storage import Storage

NAME = "ドット絵"
ICON = "32x32:00000000000000000000000000000e0000001f0000003f8000007fc00000f3e00001e1e00003c3c000078780000f0f00001e1e00003c3c000078780000f0f00001e1e00003c3c000078780000fcf00000ffe00001e7c07701c380770387007703fe000007f8007707e0007707800077000000000000000000000000000000000"

SIZE = 32
PIXELS = 1024
CELL = 6
CANVAS_X = 4
CANVAS_Y = 24
PV_X = 203
PV_Y = 25

MAX_SLOTS = 16
MAX_UNDO = 15

HEX_DIGITS = "0123456789abcdef"

PALETTE_RGB = (
    (0, 0, 0),
    (255, 255, 255),
    (194, 195, 199),
    (95, 87, 79),
    (255, 0, 77),
    (255, 163, 0),
    (255, 236, 39),
    (0, 228, 54),
    (0, 135, 81),
    (41, 173, 255),
    (29, 43, 83),
    (131, 118, 156),
    (126, 37, 83),
    (255, 119, 168),
    (255, 204, 170),
    (171, 82, 54),
)

PALETTE_NAMES = (
    "黒(背景)", "白", "明灰", "暗灰",
    "赤", "橙", "黄", "緑",
    "深緑", "水色", "紺", "薄紫",
    "紫", "桃", "肌色", "茶",
)

TOOLS = (
    ("pen", "単発", "PEN"),
    ("drag", "連続", "DRW"),
    ("fill", "塗潰", "FIL"),
    ("pick", "吸取", "PIP"),
)


def _encode_pixels(buf):
    hd = HEX_DIGITS
    return "".join(hd[b & 15] for b in buf)


def _decode_pixels(text):
    buf = bytearray(PIXELS)
    if not isinstance(text, str):
        return buf
    n = min(len(text), PIXELS)
    for i in range(n):
        ch = text[i]
        o = ord(ch)
        if 48 <= o <= 57:
            buf[i] = o - 48
        elif 97 <= o <= 102:
            buf[i] = o - 87
        elif 65 <= o <= 70:
            buf[i] = o - 55
    return buf


def _pack_undo(buf):
    out = bytearray(512)
    for i in range(512):
        out[i] = ((buf[i * 2] & 15) << 4) | (buf[i * 2 + 1] & 15)
    return bytes(out)


def _unpack_undo(packed, dst):
    for i in range(512):
        b = packed[i]
        dst[i * 2] = (b >> 4) & 15
        dst[i * 2 + 1] = b & 15


def _canvas_to_icon_bytes(buf):
    raw = bytearray(128)
    for y in range(SIZE):
        row_off = y * SIZE
        byte_base = y * 4
        for xb in range(4):
            v = 0
            x0 = row_off + xb * 8
            for bit in range(8):
                if buf[x0 + bit] != 0:
                    v |= (0x80 >> bit)
            raw[byte_base + xb] = v
    return bytes(raw)


def _canvas_to_icon_str(buf):
    raw = _canvas_to_icon_bytes(buf)
    hd = HEX_DIGITS
    out = []
    for b in raw:
        out.append(hd[(b >> 4) & 15])
        out.append(hd[b & 15])
    return "32x32:" + "".join(out)


def _load_slots(ctx):
    raw = ctx.storage.load("slots", None)
    slots = []
    if isinstance(raw, list):
        for item in raw[:MAX_SLOTS]:
            if isinstance(item, str) and len(item) == PIXELS:
                slots.append(item)
    if not slots:
        slots.append("0" * PIXELS)
    idx = ctx.storage.load("last", 0)
    if not isinstance(idx, int) or idx < 0 or idx >= len(slots):
        idx = 0
    return slots, idx


def _save_slots(ctx, slots, idx):
    ctx.storage.save("slots", slots)
    ctx.storage.save("last", idx)


def _build_palette_colors(s):
    return tuple(s.rgb(r, g, b) for r, g, b in PALETTE_RGB)


def _draw_cell(s, buf, x, y, pal_col, grid_on, grid_col, is_cursor):
    px = CANVAS_X + x * CELL
    py = CANVAS_Y + y * CELL
    col = pal_col[buf[y * SIZE + x] & 15]
    if grid_on:
        s.rect(px, py, CELL - 1, CELL - 1, col, True)
        s.rect(px + CELL - 1, py, 1, CELL, grid_col, True)
        s.rect(px, py + CELL - 1, CELL, 1, grid_col, True)
    else:
        s.rect(px, py, CELL, CELL, col, True)
    if is_cursor:
        s.rect(px, py, CELL, CELL, s.GREEN, False)
        s.rect(px + 1, py + 1, CELL - 2, CELL - 2, s.BLACK, False)


def _draw_preview_pixel(s, buf, x, y, pal_col):
    s.rect(PV_X + x, PV_Y + y, 1, 1, pal_col[buf[y * SIZE + x] & 15], True)


def _draw_preview_full(s, buf, pal_col):
    s.rect(PV_X - 1, PV_Y - 1, SIZE + 2, SIZE + 2, s.rgb(75, 82, 96), False)
    for y in range(SIZE):
        row = y * SIZE
        py = PV_Y + y
        for x in range(SIZE):
            s.rect(PV_X + x, py, 1, 1, pal_col[buf[row + x] & 15], True)


def _draw_top_bar(s, slot_idx, cx, cy, tool_idx, mirror_on, dirty_save):
    s.rect(0, 0, s.width, 22, s.BLACK, True)
    mark = "*" if dirty_save else ""
    left = "#%02d%s (%02d,%02d)" % (slot_idx + 1, mark, cx, cy)
    s.text(left, 4, 3, s.WHITE, 1)
    t_name = TOOLS[tool_idx][1]
    right = (t_name + " M") if mirror_on else t_name
    s.text(right, s.width - s.text_width(right, 1) - 4, 3, s.GREEN, 1)
    s.rect(0, 21, s.width, 1, s.rgb(44, 50, 62), True)


def _draw_side_panel(s, color_idx, pal_col, tool_idx, drawing, mirror_on, grid_on, undo_len):
    s.rect(199, 62, 41, 156, s.BLACK, True)

    # Current color swatch
    s.rect(202, 64, 34, 22, pal_col[color_idx], True)
    s.rect(202, 64, 34, 22, s.WHITE, False)
    c_lbl = "C%02d" % color_idx
    s.text(c_lbl, 202 + (34 - s.text_width(c_lbl, 1)) // 2, 88, s.WHITE, 1)

    # Tool badge
    t_short = TOOLS[tool_idx][2]
    t_bg = s.GREEN if (tool_idx == 1 and drawing) else s.rgb(28, 34, 44)
    t_fg = s.BLACK if (tool_idx == 1 and drawing) else s.WHITE
    s.rect(202, 110, 34, 20, t_bg, True)
    s.rect(202, 110, 34, 20, s.GREEN if tool_idx == 1 else s.rgb(58, 66, 78), False)
    s.text(t_short, 202 + (34 - s.text_width(t_short, 1)) // 2, 112, t_fg, 1)

    # Flags and undo count
    m_txt = "M:ON" if mirror_on else "M:--"
    g_txt = "G:ON" if grid_on else "G:--"
    u_txt = "U:%02d" % undo_len
    s.text(m_txt, 203, 136, s.GREEN if mirror_on else s.rgb(125, 132, 145), 1)
    s.text(g_txt, 203, 156, s.WHITE if grid_on else s.rgb(125, 132, 145), 1)
    s.text(u_txt, 203, 176, s.rgb(175, 182, 195), 1)
    if tool_idx == 1:
        st = "描画" if drawing else "待機"
        s.text(st, 203, 196, s.GREEN if drawing else s.rgb(135, 142, 155), 1)


def _draw_footer(s, tool_idx, drawing, msg=""):
    s.rect(0, 218, s.width, 22, s.BLACK, True)
    if msg:
        s.text(msg, (s.width - s.text_width(msg, 1)) // 2, 221, s.GREEN, 1)
        return
    if tool_idx == 1 and drawing:
        hint = "移動で線 A:停止 X:色 B:戻"
    else:
        hint = "A:塗 X:色 B:戻 Y:切 押:他"
    s.text(hint, (s.width - s.text_width(hint, 1)) // 2, 221, s.rgb(150, 156, 168), 1)


def _draw_editor_full(s, buf, pal_col, slot_idx, cx, cy, color_idx, tool_idx, drawing, mirror_on, grid_on, undo_len, dirty_save, msg=""):
    s.clear()
    grid_col = s.rgb(34, 38, 48)
    _draw_top_bar(s, slot_idx, cx, cy, tool_idx, mirror_on, dirty_save)
    s.rect(CANVAS_X - 1, CANVAS_Y - 1, SIZE * CELL + 2, SIZE * CELL + 2, s.rgb(75, 82, 96), False)
    for y in range(SIZE):
        for x in range(SIZE):
            _draw_cell(s, buf, x, y, pal_col, grid_on, grid_col, (x == cx and y == cy))
    _draw_preview_full(s, buf, pal_col)
    _draw_side_panel(s, color_idx, pal_col, tool_idx, drawing, mirror_on, grid_on, undo_len)
    _draw_footer(s, tool_idx, drawing, msg)
    s.show()


def _push_undo(undo_stack, buf):
    undo_stack.append(_pack_undo(buf))
    if len(undo_stack) > MAX_UNDO:
        undo_stack.pop(0)


def _flood_fill(buf, sx, sy, new_col):
    target = buf[sy * SIZE + sx]
    if target == new_col:
        return False
    q = [(sx, sy)]
    buf[sy * SIZE + sx] = new_col
    head = 0
    while head < len(q):
        x, y = q[head]
        head += 1
        if x > 0 and buf[y * SIZE + x - 1] == target:
            buf[y * SIZE + x - 1] = new_col
            q.append((x - 1, y))
        if x + 1 < SIZE and buf[y * SIZE + x + 1] == target:
            buf[y * SIZE + x + 1] = new_col
            q.append((x + 1, y))
        if y > 0 and buf[(y - 1) * SIZE + x] == target:
            buf[(y - 1) * SIZE + x] = new_col
            q.append((x, y - 1))
        if y + 1 < SIZE and buf[(y + 1) * SIZE + x] == target:
            buf[(y + 1) * SIZE + x] = new_col
            q.append((x, y + 1))
    return True


def _shift_canvas(buf, dx, dy):
    tmp = bytearray(PIXELS)
    for y in range(SIZE):
        ny = (y + dy) % SIZE
        for x in range(SIZE):
            nx = (x + dx) % SIZE
            tmp[ny * SIZE + nx] = buf[y * SIZE + x]
    buf[:] = tmp


def _flip_h(buf):
    for y in range(SIZE):
        row = y * SIZE
        for x in range(SIZE // 2):
            a = row + x
            b = row + (SIZE - 1 - x)
            buf[a], buf[b] = buf[b], buf[a]


def _flip_v(buf):
    for y in range(SIZE // 2):
        r1 = y * SIZE
        r2 = (SIZE - 1 - y) * SIZE
        for x in range(SIZE):
            buf[r1 + x], buf[r2 + x] = buf[r2 + x], buf[r1 + x]


def _palette_picker(ctx, current, pal_col):
    s = ctx.screen
    sel = current
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            bx, by, bw, bh = 22, 20, 196, 200
            s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
            s.rect(bx, by, bw, bh, s.GREEN, False)
            hdr = "色を選択 (%02d:%s)" % (sel, PALETTE_NAMES[sel])
            s.text(hdr, (s.width - s.text_width(hdr, 1)) // 2, by + 6, s.WHITE, 1)

            gx0, gy0, sw, sh, gap = bx + 14, by + 28, 38, 32, 5
            for i in range(16):
                col = i % 4
                row = i // 4
                rx = gx0 + col * (sw + gap)
                ry = gy0 + row * (sh + gap)
                s.rect(rx, ry, sw, sh, pal_col[i], True)
                if i == sel:
                    s.rect(rx - 2, ry - 2, sw + 4, sh + 4, s.GREEN, False)
                    s.rect(rx - 1, ry - 1, sw + 2, sh + 2, s.BLACK, False)
                else:
                    s.rect(rx, ry, sw, sh, s.rgb(70, 76, 88), False)

            hint = "A:決定 B:キャンセル"
            s.text(hint, (s.width - s.text_width(hint, 1)) // 2, by + bh - 20, s.rgb(155, 162, 174), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            return None, True
        elif e == "b":
            return None, False
        elif e == "left":
            sel = (sel - 1) % 16
            dirty = True
        elif e == "right":
            sel = (sel + 1) % 16
            dirty = True
        elif e == "up":
            sel = (sel - 4) % 16
            dirty = True
        elif e == "down":
            sel = (sel + 4) % 16
            dirty = True
        elif e in ("a", "press"):
            return sel, False
        time.sleep_ms(15)


def _preview_screen(ctx, buf, pal_col):
    s = ctx.screen
    icon_raw = _canvas_to_icon_bytes(buf)
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            hdr = "プレビュー (カラー / ICON)"
            s.text(hdr, (s.width - s.text_width(hdr, 1)) // 2, 6, s.GREEN, 1)
            s.rect(0, 26, s.width, 1, s.rgb(44, 50, 62), True)

            # Left: 64x64 color preview (2x)
            s.text("カラー 2x", 22, 34, s.WHITE, 1)
            cx0, cy0 = 22, 56
            s.rect(cx0 - 1, cy0 - 1, 66, 66, s.rgb(75, 82, 96), False)
            for y in range(SIZE):
                row = y * SIZE
                py = cy0 + y * 2
                for x in range(SIZE):
                    s.rect(cx0 + x * 2, py, 2, 2, pal_col[buf[row + x] & 15], True)

            # Right: 1bit ICON 64x64 (home 1x1) & 32x32 (grid/dock)
            s.text("1bit ICON", 136, 34, s.WHITE, 1)
            s.rect(139, 55, 66, 66, s.rgb(75, 82, 96), False)
            s.bitmap(SIZE, SIZE, icon_raw, 140, 56, s.GREEN, 2)

            s.text("等倍 32x32", 22, 134, s.rgb(165, 172, 184), 1)
            s.rect(39, 155, 34, 34, s.rgb(75, 82, 96), False)
            for y in range(SIZE):
                row = y * SIZE
                for x in range(SIZE):
                    s.rect(40 + x, 156 + y, 1, 1, pal_col[buf[row + x] & 15], True)

            s.text("グリッド用", 136, 134, s.rgb(165, 172, 184), 1)
            s.rect(155, 155, 34, 34, s.rgb(75, 82, 96), False)
            s.bitmap(SIZE, SIZE, icon_raw, 156, 156, s.WHITE, 1)

            hint = "A / B:戻る"
            s.text(hint, (s.width - s.text_width(hint, 1)) // 2, 218, s.rgb(150, 156, 168), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            return True
        elif e in ("a", "b", "press"):
            return False
        time.sleep_ms(15)


def _transform_menu(ctx, buf, undo_stack):
    s = ctx.screen
    opts = (
        ("上に1pxシフト", "up"),
        ("下に1pxシフト", "down"),
        ("左に1pxシフト", "left"),
        ("右に1pxシフト", "right"),
        ("左右反転", "fliph"),
        ("上下反転", "flipv"),
        ("全消去 (背景色)", "clear"),
        ("戻る", "close"),
    )
    sel = 0
    top = 0
    vis = 6
    changed = False
    dirty = True

    while True:
        if sel < top:
            top = sel
        elif sel >= top + vis:
            top = sel - vis + 1

        if dirty and ctx.power.screen_on():
            bx, by, bw, bh = 24, 24, 192, 192
            s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
            s.rect(bx, by, bw, bh, s.GREEN, False)
            hdr = "変形・消去"
            s.text(hdr, (s.width - s.text_width(hdr, 1)) // 2, by + 6, s.GREEN, 1)

            for i in range(top, min(top + vis, len(opts))):
                lbl, act = opts[i]
                ry = by + 28 + (i - top) * 26
                is_s = (i == sel)
                if is_s:
                    bg = s.RED if act == "clear" else s.GREEN
                    fg = s.BLACK
                else:
                    bg = s.rgb(32, 37, 46)
                    fg = s.RED if act == "clear" else s.WHITE
                s.rect(bx + 10, ry, bw - 20, 22, bg, True)
                s.text(lbl, bx + (bw - s.text_width(lbl, 1)) // 2, ry + 3, fg, 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            return changed, True
        elif e == "b":
            return changed, False
        elif e == "up":
            sel = (sel - 1) % len(opts)
            dirty = True
        elif e == "down":
            sel = (sel + 1) % len(opts)
            dirty = True
        elif e in ("a", "press"):
            act = opts[sel][1]
            if act == "close":
                return changed, False
            _push_undo(undo_stack, buf)
            if act == "up":
                _shift_canvas(buf, 0, -1)
            elif act == "down":
                _shift_canvas(buf, 0, 1)
            elif act == "left":
                _shift_canvas(buf, -1, 0)
            elif act == "right":
                _shift_canvas(buf, 1, 0)
            elif act == "fliph":
                _flip_h(buf)
            elif act == "flipv":
                _flip_v(buf)
            elif act == "clear":
                for i in range(PIXELS):
                    buf[i] = 0
            changed = True
            return changed, False
        time.sleep_ms(15)


def _slot_action_menu(ctx, can_add, can_del):
    s = ctx.screen
    opts = [("開く", "open")]
    if can_add:
        opts.append(("新規作成", "new"))
        opts.append(("この作品を複製", "dup"))
    if can_del:
        opts.append(("この作品を削除", "del"))
    opts.append(("キャンセル", "cancel"))

    sel = 0
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            bh = 36 + len(opts) * 26
            by = (240 - bh) // 2
            bx, bw = 32, 176
            s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
            s.rect(bx, by, bw, bh, s.GREEN, False)
            hdr = "スロット操作"
            s.text(hdr, (s.width - s.text_width(hdr, 1)) // 2, by + 8, s.GREEN, 1)
            for i, (lbl, act) in enumerate(opts):
                ry = by + 30 + i * 26
                is_s = (i == sel)
                if is_s:
                    bg = s.RED if act == "del" else s.GREEN
                    fg = s.BLACK
                else:
                    bg = s.rgb(32, 37, 46)
                    fg = s.RED if act == "del" else s.WHITE
                s.rect(bx + 10, ry, bw - 20, 22, bg, True)
                s.text(lbl, bx + (bw - s.text_width(lbl, 1)) // 2, ry + 3, fg, 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            return "exit"
        elif e == "b":
            return "cancel"
        elif e == "up":
            sel = (sel - 1) % len(opts)
            dirty = True
        elif e == "down":
            sel = (sel + 1) % len(opts)
            dirty = True
        elif e in ("a", "press"):
            return opts[sel][1]
        time.sleep_ms(15)


def _slot_manager(ctx, slots, cur_idx, pal_col):
    s = ctx.screen
    sel = cur_idx
    dirty = True

    while True:
        if sel >= len(slots):
            sel = len(slots) - 1

        if dirty and ctx.power.screen_on():
            s.clear()
            hdr = "作品一覧 (%d/%d)" % (len(slots), MAX_SLOTS)
            s.text(hdr, 8, 4, s.WHITE, 1)
            cur_t = "#%02d" % (sel + 1)
            s.text(cur_t, s.width - s.text_width(cur_t, 1) - 8, 4, s.GREEN, 1)
            s.rect(0, 22, s.width, 1, s.rgb(44, 50, 62), True)

            gx0, gy0, cell_w, gap = 24, 28, 38, 12
            for i in range(len(slots)):
                col = i % 4
                row = i // 4
                rx = gx0 + col * (cell_w + gap)
                ry = gy0 + row * (cell_w + gap)
                is_s = (i == sel)
                bd = s.GREEN if is_s else (s.WHITE if i == cur_idx else s.rgb(65, 72, 84))
                s.rect(rx, ry, cell_w, cell_w, s.BLACK, True)
                s.rect(rx, ry, cell_w, cell_w, bd, False)
                if is_s:
                    s.rect(rx + 1, ry + 1, cell_w - 2, cell_w - 2, bd, False)
                tmp = _decode_pixels(slots[i])
                for py in range(SIZE):
                    r_off = py * SIZE
                    dy = ry + 3 + py
                    for px in range(SIZE):
                        v = tmp[r_off + px]
                        if v:
                            s.rect(rx + 3 + px, dy, 1, 1, pal_col[v], True)

            hint = "A:開く X:管理 B:戻る"
            s.text(hint, (s.width - s.text_width(hint, 1)) // 2, 220, s.rgb(150, 156, 168), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            return cur_idx, False, True
        elif e == "b":
            return cur_idx, False, False
        elif e == "left":
            sel = (sel - 1) % len(slots)
            dirty = True
        elif e == "right":
            sel = (sel + 1) % len(slots)
            dirty = True
        elif e == "up":
            if sel - 4 >= 0:
                sel -= 4
                dirty = True
        elif e == "down":
            if sel + 4 < len(slots):
                sel += 4
                dirty = True
        elif e == "a":
            return sel, True, False
        elif e in ("x", "press"):
            ctx.input.clear()
            act = _slot_action_menu(ctx, len(slots) < MAX_SLOTS, len(slots) > 1)
            ctx.input.clear()
            if act == "exit":
                return cur_idx, False, True
            elif act == "open":
                return sel, True, False
            elif act == "new" and len(slots) < MAX_SLOTS:
                slots.append("0" * PIXELS)
                sel = len(slots) - 1
                _save_slots(ctx, slots, sel)
                return sel, True, False
            elif act == "dup" and len(slots) < MAX_SLOTS:
                slots.append(slots[sel])
                sel = len(slots) - 1
                _save_slots(ctx, slots, sel)
                return sel, True, False
            elif act == "del" and len(slots) > 1:
                slots.pop(sel)
                if cur_idx == sel:
                    cur_idx = max(0, sel - 1)
                    _save_slots(ctx, slots, cur_idx)
                    return cur_idx, True, False
                elif cur_idx > sel:
                    cur_idx -= 1
                if sel >= len(slots):
                    sel = len(slots) - 1
                _save_slots(ctx, slots, cur_idx)
            dirty = True
        time.sleep_ms(15)


# ---- Wi-Fi Transfer (LAN / AP Dual Mode) ----

def _get_device_name():
    name = Storage("settings").load("device_name", DEFAULT_DEVICE_NAME)
    if isinstance(name, str) and name.strip():
        return name.strip()
    return DEFAULT_DEVICE_NAME


def _html_escape(text):
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def _qr_escape(text):
    out = []
    for ch in text:
        if ch in "\\;,:\"":
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def _get_sta_ip():
    try:
        wlan = network.WLAN(network.STA_IF)
        if wlan.isconnected():
            ip = wlan.ifconfig()[0]
            if ip and ip != "0.0.0.0":
                return ip
    except Exception:
        pass
    return None


def _rand_digits(n):
    try:
        raw = os.urandom(n)
        return "".join(str(b % 10) for b in raw)
    except Exception:
        v = time.ticks_us()
        out = []
        for _ in range(n):
            v = (v * 1103515245 + 12345) & 0x7FFFFFFF
            out.append(str((v >> 16) % 10))
        return "".join(out)


def _rand_code(n):
    chars = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    try:
        raw = os.urandom(n)
        return "".join(chars[b % len(chars)] for b in raw)
    except Exception:
        v = time.ticks_us()
        out = []
        for _ in range(n):
            v = (v * 1103515245 + 12345) & 0x7FFFFFFF
            out.append(chars[(v >> 16) % len(chars)])
        return "".join(out)


def _start_ap(ssid, password):
    ap = network.WLAN(network.AP_IF)
    try:
        ap.active(False)
        time.sleep_ms(100)
    except Exception:
        pass
    try:
        ap.config(ssid=ssid, key=password)
    except (TypeError, ValueError):
        try:
            ap.config(essid=ssid, password=password)
        except (TypeError, ValueError):
            ap.config(essid=ssid)
    ap.active(True)
    for _ in range(30):
        if ap.active():
            break
        time.sleep_ms(100)
    time.sleep_ms(300)
    try:
        ip = ap.ifconfig()[0]
    except Exception:
        ip = "192.168.4.1"
    if not ip or ip == "0.0.0.0":
        ip = "192.168.4.1"
    return ap, ip


def _has_station(ap):
    try:
        return bool(ap.status("stations"))
    except Exception:
        return False


def _send_all(conn, data):
    mv = memoryview(data)
    total = len(data)
    sent = 0
    while sent < total:
        n = conn.send(mv[sent:])
        if not n:
            raise OSError("socket closed")
        sent += n


def _build_export_html(title, slot_num, pixels_hex, icon_str):
    pal_json = json.dumps([[r, g, b] for r, g, b in PALETTE_RGB])
    html = """<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__TITLE__</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#ffffff;color:#111827;font-family:"Noto Sans JP",-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
main{max-width:560px;margin:0 auto;padding:20px 16px}
h1{margin:0 0 16px;font-size:18px;font-weight:700}
h2{margin:20px 0 10px;font-size:14px;font-weight:700;color:#374151}
.card{border:1px solid #e5e7eb;border-radius:12px;padding:16px;background:#ffffff}
.preview-box{display:flex;justify-content:center;align-items:center;padding:16px;border-radius:10px;background-image:linear-gradient(45deg,#f3f4f6 25%,transparent 25%),linear-gradient(-45deg,#f3f4f6 25%,transparent 25%),linear-gradient(45deg,transparent 75%,#f3f4f6 75%),linear-gradient(-45deg,transparent 75%,#f3f4f6 75%);background-size:16px 16px;background-position:0 0,0 8px,8px -8px,-8px 0}
.preview-box img{width:224px;height:224px;image-rendering:pixelated;display:block}
.row{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;align-items:center}
.chip{padding:7px 12px;border-radius:8px;border:1px solid #d1d5db;background:#ffffff;color:#111827;font-size:13px;font-weight:600;cursor:pointer}
.chip.active{background:#111827;color:#ffffff;border-color:#111827}
.toggle{display:inline-flex;align-items:center;gap:6px;font-size:13px;color:#374151;cursor:pointer;margin-top:12px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;width:100%;margin-top:12px;padding:10px 14px;border-radius:8px;border:1px solid #111827;background:#111827;color:#ffffff;font-size:14px;font-weight:600;text-decoration:none;cursor:pointer}
.code{width:100%;height:96px;padding:10px;border:1px solid #d1d5db;border-radius:8px;font-family:monospace;font-size:12px;color:#111827;background:#f9fafb;resize:none}
.toast{position:fixed;left:50%;bottom:20px;transform:translateX(-50%);background:#111827;color:#ffffff;padding:8px 16px;border-radius:8px;font-size:13px;opacity:0;pointer-events:none;transition:opacity .2s}
.toast.show{opacity:1}
</style>
</head>
<body>
<main>
  <h1>__TITLE__</h1>
  <div class="card">
    <div class="preview-box"><img id="pv" alt="dot art"></div>
    <label class="toggle"><input id="tr" type="checkbox" checked><span>黒(色0)を透過背景にする</span></label>
    <div class="row" id="scales">
      <button class="chip" data-s="1">32x32</button>
      <button class="chip active" data-s="8">256x256</button>
      <button class="chip" data-s="16">512x512</button>
    </div>
    <a id="dl" class="btn" download="dot___SLOT__.png">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
      <span>PNGを保存</span>
    </a>
  </div>
  <h2>MCULauncher ICON (1bit)</h2>
  <div class="card">
    <textarea id="ic" class="code" readonly>ICON = "__ICON__"</textarea>
    <button id="cp" class="btn">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>
      <span>ICON文字列をコピー</span>
    </button>
  </div>
</main>
<div id="toast" class="toast">コピーしました</div>
<script>
const PAL=__PAL__;
const PIX="__PIX__";
let scale=8;
const pv=document.getElementById("pv");
const dl=document.getElementById("dl");
const tr=document.getElementById("tr");
const ic=document.getElementById("ic");
const toast=document.getElementById("toast");

function render(sc,trans){
  const c=document.createElement("canvas");
  c.width=32*sc;c.height=32*sc;
  const ctx=c.getContext("2d");
  for(let y=0;y<32;y++){
    for(let x=0;x<32;x++){
      const v=parseInt(PIX[y*32+x],16)||0;
      if(trans&&v===0)continue;
      const rgb=PAL[v];
      ctx.fillStyle="rgb("+rgb[0]+","+rgb[1]+","+rgb[2]+")";
      ctx.fillRect(x*sc,y*sc,sc,sc);
    }
  }
  return c.toDataURL("image/png");
}
function update(){
  const trans=tr.checked;
  pv.src=render(7,trans);
  dl.href=render(scale,trans);
}
document.querySelectorAll("#scales .chip").forEach(b=>{
  b.onclick=()=>{
    document.querySelectorAll("#scales .chip").forEach(x=>x.classList.remove("active"));
    b.classList.add("active");
    scale=parseInt(b.dataset.s,10);
    update();
  };
});
tr.onchange=update;
document.getElementById("cp").onclick=async()=>{
  try{await navigator.clipboard.writeText(ic.value);}
  catch(e){ic.select();document.execCommand("copy");}
  toast.classList.add("show");
  setTimeout(()=>toast.classList.remove("show"),1600);
};
update();
</script>
</body>
</html>"""
    return (
        html.replace("__TITLE__", _html_escape(title))
        .replace("__SLOT__", "%02d" % slot_num)
        .replace("__PAL__", pal_json)
        .replace("__PIX__", pixels_hex)
        .replace("__ICON__", icon_str)
        .encode("utf-8")
    )


def _select_transfer_mode(ctx):
    s = ctx.screen
    lan_ip = _get_sta_ip() if ctx.net.connected() else None
    has_lan = lan_ip is not None
    sel = 0 if has_lan else 1
    msg = ""
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            bx, by, bw, bh = 16, 48, 208, 144
            s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
            s.rect(bx, by, bw, bh, s.GREEN, False)
            hdr = "転送方法を選択"
            s.text(hdr, (s.width - s.text_width(hdr, 1)) // 2, by + 8, s.GREEN, 1)

            lan_label = "同じWi-Fiで送る" if has_lan else "同じWi-Fi (未接続)"
            items = (
                (lan_label, has_lan),
                ("直接つなぐ (AP)", True),
                ("キャンセル", True),
            )
            for i, (label, enabled) in enumerate(items):
                ry = by + 32 + i * 28
                is_s = (i == sel)
                if not enabled:
                    bg = s.rgb(34, 38, 46) if is_s else s.rgb(24, 28, 34)
                    fg = s.rgb(110, 116, 128)
                elif is_s:
                    bg = s.GREEN
                    fg = s.BLACK
                else:
                    bg = s.rgb(32, 37, 46)
                    fg = s.WHITE
                s.rect(bx + 10, ry, bw - 20, 24, bg, True)
                s.text(label, bx + (bw - s.text_width(label, 1)) // 2, ry + 4, fg, 1)

            sub = msg if msg else (("IP: " + lan_ip) if has_lan else "Wi-Fi未接続のためAPを使用")
            if s.text_width(sub, 1) > bw - 12:
                sub = sub[:22]
            s.text(sub, (s.width - s.text_width(sub, 1)) // 2, by + 120, s.rgb(155, 160, 172), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            return "exit", None
        elif e == "b":
            return "cancel", None
        elif e == "up":
            sel = (sel - 1) % 3
            msg = ""
            dirty = True
        elif e == "down":
            sel = (sel + 1) % 3
            msg = ""
            dirty = True
        elif e in ("a", "press"):
            if sel == 0:
                if has_lan:
                    return "lan", lan_ip
                msg = "先にWi-Fiへ接続してください"
                dirty = True
            elif sel == 1:
                return "ap", None
            else:
                return "cancel", None
        time.sleep_ms(15)


def _handle_http_client(conn, html_bytes):
    try:
        conn.settimeout(3.0)
        req = conn.recv(512)
        if not req:
            return False
        first_line = req.split(b"\r\n", 1)[0]
        parts = first_line.split(b" ")
        if len(parts) < 2:
            return False
        path = parts[1].decode("utf-8", "ignore").split("?", 1)[0]
        if path == "/" or path == "/index.html":
            hdr = (
                "HTTP/1.1 200 OK\r\n"
                "Content-Type: text/html; charset=utf-8\r\n"
                "Content-Length: %d\r\n"
                "Cache-Control: no-store\r\n"
                "Connection: close\r\n\r\n"
            ) % len(html_bytes)
            _send_all(conn, hdr.encode("utf-8"))
            _send_all(conn, html_bytes)
            return True
        _send_all(conn, b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
        return False
    except Exception:
        return False
    finally:
        try:
            conn.close()
        except Exception:
            pass


def _serve_qr(ctx, qrcode_mod, html_bytes, url, title, hint, allow_ap_switch=False):
    s = ctx.screen
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        try:
            srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        except Exception:
            pass
        srv.bind(("0.0.0.0", 80))
        srv.listen(2)
        srv.settimeout(0.05)

        sent_count = 0
        dirty = True
        while True:
            if dirty and ctx.power.screen_on():
                s.clear()
                s.text(title, (s.width - s.text_width(title, 1)) // 2, 4, s.GREEN, 1)
                qrcode_mod.draw(s, url, 120, 108, max_box=165)
                if sent_count:
                    sub = "%s  送信:%d" % (url, sent_count)
                    if s.text_width(sub, 1) > 232:
                        sub = "%s (%d)" % (url, sent_count)
                    if s.text_width(sub, 1) > 232:
                        sub = url
                else:
                    sub = url
                s.text(sub, (s.width - s.text_width(sub, 1)) // 2, 198, s.WHITE, 1)
                s.text(hint, (s.width - s.text_width(hint, 1)) // 2, 218, s.rgb(150, 155, 165), 1)
                s.show()
                dirty = False

            e = ctx.input.poll()
            if e == "wake":
                dirty = True
            elif e == "back":
                return "exit"
            elif e == "b":
                return "done"
            elif allow_ap_switch and e == "x":
                return "switch_ap"

            try:
                conn, _ = srv.accept()
            except OSError:
                conn = None

            if conn is not None:
                if _handle_http_client(conn, html_bytes):
                    sent_count += 1
                    dirty = True
                gc.collect()
    finally:
        try:
            srv.close()
        except Exception:
            pass


def _transfer_art(ctx, slot_num, buf):
    mode, lan_ip = _select_transfer_mode(ctx)
    ctx.input.clear()
    if mode == "exit":
        return True
    if mode == "cancel":
        return False

    s = ctx.screen
    ctx.power.keep_awake(True)
    gc.collect()
    from launcher import qrcode as qrcode_mod

    dev_name = _get_device_name()
    page_title = "%s ドット絵 #%02d" % (dev_name, slot_num)
    html_bytes = _build_export_html(page_title, slot_num, _encode_pixels(buf), _canvas_to_icon_str(buf))
    exit_app = False

    try:
        if mode == "lan":
            url = "http://%s/" % lan_ip
            res = _serve_qr(ctx, qrcode_mod, html_bytes, url, "同じWi-Fiで開く", "X:APへ切替 B:終了", allow_ap_switch=True)
            if res == "exit":
                exit_app = True
                return True
            if res != "switch_ap":
                return False
            ctx.input.clear()
            mode = "ap"

        if mode == "ap":
            ctx.loading("AP起動中...", sync=True)
            ctx.net.pause_for_ap()
            gc.collect()
            ssid = dev_name[:32] if is_ascii_name(dev_name) else ("MCU-" + _rand_code(4))
            password = _rand_digits(8)
            ap = None
            try:
                ap, ip = _start_ap(ssid, password)
                wifi_qr = "WIFI:T:WPA;S:%s;P:%s;;" % (_qr_escape(ssid), password)
                url = "http://%s/" % ip

                dirty = True
                step = 1
                last_check = time.ticks_ms()
                while step == 1:
                    if dirty and ctx.power.screen_on():
                        s.clear()
                        t1 = "1/2 Wi-Fiに接続"
                        s.text(t1, (s.width - s.text_width(t1, 1)) // 2, 4, s.GREEN, 1)
                        qrcode_mod.draw(s, wifi_qr, 120, 106, max_box=158)
                        info = "%s / %s" % (ssid, password)
                        if s.text_width(info, 1) > 232:
                            info = "%s.. / %s" % (ssid[:14], password)
                        s.text(info, (s.width - s.text_width(info, 1)) // 2, 194, s.WHITE, 1)
                        hint = "接続で自動遷移 A:次へ B:中止"
                        s.text(hint, (s.width - s.text_width(hint, 1)) // 2, 218, s.rgb(150, 155, 165), 1)
                        s.show()
                        dirty = False

                    e = ctx.input.poll()
                    if e == "wake":
                        dirty = True
                    elif e == "back":
                        exit_app = True
                        return True
                    elif e == "b":
                        return False
                    elif e in ("a", "press", "right"):
                        step = 2
                        break

                    now = time.ticks_ms()
                    if time.ticks_diff(now, last_check) >= 400:
                        last_check = now
                        if _has_station(ap):
                            step = 2
                            break
                    time.sleep_ms(20)

                res = _serve_qr(ctx, qrcode_mod, html_bytes, url, "2/2 ブラウザで開く", "B / Y長押:終了", allow_ap_switch=False)
                if res == "exit":
                    exit_app = True
            finally:
                if ap is not None:
                    try:
                        ap.active(False)
                    except Exception:
                        pass
                ctx.net.resume_from_ap()
    finally:
        html_bytes = None
        qrcode_mod = None
        sys.modules.pop("launcher.qrcode", None)
        ctx.power.keep_awake(False)
        ctx.input.clear()
        gc.collect()

    return exit_app


def _edit_menu(ctx, slot_idx, total_slots, grid_on, mirror_on):
    s = ctx.screen
    opts = (
        ("Wi-Fi転送 (PNG/ICON)", "transfer"),
        ("ホーム表示プレビュー", "preview"),
        ("左右ミラー: " + ("ON" if mirror_on else "OFF"), "mirror"),
        ("グリッド: " + ("ON" if grid_on else "OFF"), "grid"),
        ("変形・反転・全消去", "transform"),
        ("作品一覧 (#%02d/%d)" % (slot_idx + 1, total_slots), "slots"),
        ("手動保存", "save"),
        ("閉じる", "close"),
    )
    sel = 0
    top = 0
    vis = 6
    dirty = True

    while True:
        if sel < top:
            top = sel
        elif sel >= top + vis:
            top = sel - vis + 1

        if dirty and ctx.power.screen_on():
            bx, by, bw, bh = 16, 22, 208, 196
            s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
            s.rect(bx, by, bw, bh, s.GREEN, False)
            hdr = "編集メニュー"
            s.text(hdr, (s.width - s.text_width(hdr, 1)) // 2, by + 6, s.GREEN, 1)

            for i in range(top, min(top + vis, len(opts))):
                lbl, _ = opts[i]
                ry = by + 28 + (i - top) * 26
                is_s = (i == sel)
                bg = s.GREEN if is_s else s.rgb(32, 37, 46)
                fg = s.BLACK if is_s else s.WHITE
                s.rect(bx + 8, ry, bw - 16, 22, bg, True)
                s.text(lbl, bx + (bw - s.text_width(lbl, 1)) // 2, ry + 3, fg, 1)

            if len(opts) > vis:
                bar_txt = "%d/%d" % (sel + 1, len(opts))
                s.text(bar_txt, bx + bw - s.text_width(bar_txt, 1) - 10, by + 6, s.rgb(145, 152, 166), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            return "exit"
        elif e == "b":
            return "close"
        elif e == "up":
            sel = (sel - 1) % len(opts)
            dirty = True
        elif e == "down":
            sel = (sel + 1) % len(opts)
            dirty = True
        elif e in ("a", "press"):
            return opts[sel][1]
        time.sleep_ms(15)


def run(ctx):
    s = ctx.screen
    pal_col = _build_palette_colors(s)
    grid_col = s.rgb(34, 38, 48)

    slots, slot_idx = _load_slots(ctx)
    buf = _decode_pixels(slots[slot_idx])
    undo_stack = []

    cx, cy = 16, 16
    color_idx = 1
    tool_idx = 0
    drawing = False
    mirror_on = False
    grid_on = True
    dirty_save = False
    msg = ""
    msg_until = 0
    full_dirty = True

    def commit_save():
        nonlocal dirty_save
        slots[slot_idx] = _encode_pixels(buf)
        _save_slots(ctx, slots, slot_idx)
        dirty_save = False

    def paint_point(x, y, col):
        nonlocal dirty_save
        changed_pts = []
        idx = y * SIZE + x
        if buf[idx] != col:
            buf[idx] = col
            changed_pts.append((x, y))
        if mirror_on:
            mx = SIZE - 1 - x
            midx = y * SIZE + mx
            if buf[midx] != col:
                buf[midx] = col
                if mx != x:
                    changed_pts.append((mx, y))
        if changed_pts:
            dirty_save = True
        return changed_pts

    while True:
        now = time.ticks_ms()
        if msg and time.ticks_diff(now, msg_until) >= 0:
            msg = ""
            if ctx.power.screen_on() and not full_dirty:
                _draw_footer(s, tool_idx, drawing, "")
                s.show()

        if full_dirty and ctx.power.screen_on():
            _draw_editor_full(
                s, buf, pal_col, slot_idx, cx, cy,
                color_idx, tool_idx, drawing, mirror_on, grid_on,
                len(undo_stack), dirty_save, msg
            )
            full_dirty = False

        e = ctx.input.poll()
        if e == "wake":
            full_dirty = True
            continue
        if e == "back":
            if dirty_save:
                commit_save()
            return

        if e in ("up", "down", "left", "right"):
            ox, oy = cx, cy
            if e == "up" and cy > 0:
                cy -= 1
            elif e == "down" and cy < SIZE - 1:
                cy += 1
            elif e == "left" and cx > 0:
                cx -= 1
            elif e == "right" and cx < SIZE - 1:
                cx += 1
            if cx != ox or cy != oy:
                changed_pts = []
                if tool_idx == 1 and drawing:
                    changed_pts = paint_point(cx, cy, color_idx)
                if ctx.power.screen_on():
                    _draw_cell(s, buf, ox, oy, pal_col, grid_on, grid_col, False)
                    for px, py in changed_pts:
                        _draw_cell(s, buf, px, py, pal_col, grid_on, grid_col, (px == cx and py == cy))
                        _draw_preview_pixel(s, buf, px, py, pal_col)
                    _draw_cell(s, buf, cx, cy, pal_col, grid_on, grid_col, True)
                    _draw_top_bar(s, slot_idx, cx, cy, tool_idx, mirror_on, dirty_save)
                    s.show()

        elif e == "a":
            mode = TOOLS[tool_idx][0]
            if mode == "pen":
                _push_undo(undo_stack, buf)
                new_c = 0 if buf[cy * SIZE + cx] == color_idx else color_idx
                pts = paint_point(cx, cy, new_c)
                if ctx.power.screen_on():
                    for px, py in pts:
                        _draw_cell(s, buf, px, py, pal_col, grid_on, grid_col, (px == cx and py == cy))
                        _draw_preview_pixel(s, buf, px, py, pal_col)
                    _draw_top_bar(s, slot_idx, cx, cy, tool_idx, mirror_on, dirty_save)
                    _draw_side_panel(s, color_idx, pal_col, tool_idx, drawing, mirror_on, grid_on, len(undo_stack))
                    s.show()
            elif mode == "drag":
                drawing = not drawing
                pts = []
                if drawing:
                    _push_undo(undo_stack, buf)
                    pts = paint_point(cx, cy, color_idx)
                if ctx.power.screen_on():
                    for px, py in pts:
                        _draw_cell(s, buf, px, py, pal_col, grid_on, grid_col, (px == cx and py == cy))
                        _draw_preview_pixel(s, buf, px, py, pal_col)
                    _draw_top_bar(s, slot_idx, cx, cy, tool_idx, mirror_on, dirty_save)
                    _draw_side_panel(s, color_idx, pal_col, tool_idx, drawing, mirror_on, grid_on, len(undo_stack))
                    _draw_footer(s, tool_idx, drawing, msg)
                    s.show()
            elif mode == "fill":
                _push_undo(undo_stack, buf)
                ok = _flood_fill(buf, cx, cy, color_idx)
                if mirror_on:
                    if _flood_fill(buf, SIZE - 1 - cx, cy, color_idx):
                        ok = True
                if ok:
                    dirty_save = True
                    full_dirty = True
                else:
                    undo_stack.pop()
            elif mode == "pick":
                color_idx = buf[cy * SIZE + cx] & 15
                tool_idx = 0
                drawing = False
                msg = "色:%02d %s" % (color_idx, PALETTE_NAMES[color_idx])
                msg_until = time.ticks_add(time.ticks_ms(), 1200)
                if ctx.power.screen_on():
                    _draw_top_bar(s, slot_idx, cx, cy, tool_idx, mirror_on, dirty_save)
                    _draw_side_panel(s, color_idx, pal_col, tool_idx, drawing, mirror_on, grid_on, len(undo_stack))
                    _draw_footer(s, tool_idx, drawing, msg)
                    s.show()

        elif e == "x":
            drawing = False
            ctx.input.clear()
            picked, should_exit = _palette_picker(ctx, color_idx, pal_col)
            ctx.input.clear()
            if should_exit:
                if dirty_save:
                    commit_save()
                return
            if picked is not None:
                color_idx = picked
            full_dirty = True

        elif e == "b":
            drawing = False
            if undo_stack:
                _unpack_undo(undo_stack.pop(), buf)
                dirty_save = True
                msg = "1手戻しました"
                msg_until = time.ticks_add(time.ticks_ms(), 900)
                full_dirty = True
            else:
                msg = "これ以上戻せません"
                msg_until = time.ticks_add(time.ticks_ms(), 900)
                if ctx.power.screen_on():
                    _draw_footer(s, tool_idx, drawing, msg)
                    s.show()

        elif e == "y":
            tool_idx = (tool_idx + 1) % len(TOOLS)
            drawing = False
            msg = "ツール: " + TOOLS[tool_idx][1]
            msg_until = time.ticks_add(time.ticks_ms(), 1000)
            if ctx.power.screen_on():
                _draw_top_bar(s, slot_idx, cx, cy, tool_idx, mirror_on, dirty_save)
                _draw_side_panel(s, color_idx, pal_col, tool_idx, drawing, mirror_on, grid_on, len(undo_stack))
                _draw_footer(s, tool_idx, drawing, msg)
                s.show()

        elif e == "press":
            drawing = False
            ctx.input.clear()
            act = _edit_menu(ctx, slot_idx, len(slots), grid_on, mirror_on)
            ctx.input.clear()
            if act == "exit":
                if dirty_save:
                    commit_save()
                return
            elif act == "mirror":
                mirror_on = not mirror_on
            elif act == "grid":
                grid_on = not grid_on
            elif act == "save":
                commit_save()
                msg = "保存しました"
                msg_until = time.ticks_add(time.ticks_ms(), 1200)
            elif act == "preview":
                if _preview_screen(ctx, buf, pal_col):
                    if dirty_save:
                        commit_save()
                    return
                ctx.input.clear()
            elif act == "transform":
                changed, should_exit = _transform_menu(ctx, buf, undo_stack)
                ctx.input.clear()
                if changed:
                    dirty_save = True
                if should_exit:
                    if dirty_save:
                        commit_save()
                    return
            elif act == "slots":
                if dirty_save:
                    commit_save()
                new_idx, reload_slot, should_exit = _slot_manager(ctx, slots, slot_idx, pal_col)
                ctx.input.clear()
                if should_exit:
                    return
                if reload_slot:
                    slot_idx = new_idx
                    buf = _decode_pixels(slots[slot_idx])
                    undo_stack = []
                    dirty_save = False
                    _save_slots(ctx, slots, slot_idx)
            elif act == "transfer":
                if dirty_save:
                    commit_save()
                if _transfer_art(ctx, slot_idx + 1, buf):
                    return
            full_dirty = True

        time.sleep_ms(15)
