import math
import os
import time

NAME = "サイコロ"
ICON = "32x32:00000000000000000003c000000ff000003ffc00007ffe0001ffff8003fc3fc00ff81ff00ff81ff00ffc3ff00dffffb00c7ffe300c1ff8300c07e0300c03c0300cc183300cc183300c0180300c018c300c018c300c1980300c19b0300c01b030060180600181818000618600001998000007e0000003c0000000000000000000"

DICE_TYPES = (6, 4, 8, 10, 12, 20, 100)
DICE_3D = (4, 6, 8)
CLIP_TOP = 26
CLIP_BOT = 185

PI = 3.14159265
TWO_PI = 6.28318530

D6_VERTS = (
    (-1.0, -1.0, -1.0),
    (1.0, -1.0, -1.0),
    (1.0, 1.0, -1.0),
    (-1.0, 1.0, -1.0),
    (-1.0, -1.0, 1.0),
    (1.0, -1.0, 1.0),
    (1.0, 1.0, 1.0),
    (-1.0, 1.0, 1.0),
)

D6_FACES = (
    ((0, 1, 2, 3), 1),
    ((4, 5, 1, 0), 2),
    ((1, 5, 6, 2), 3),
    ((4, 0, 3, 7), 4),
    ((3, 2, 6, 7), 5),
    ((5, 4, 7, 6), 6),
)

D6_PIPS = (
    (),
    ((0.5, 0.5),),
    ((0.28, 0.28), (0.72, 0.72)),
    ((0.25, 0.25), (0.5, 0.5), (0.75, 0.75)),
    ((0.28, 0.28), (0.72, 0.28), (0.28, 0.72), (0.72, 0.72)),
    ((0.26, 0.26), (0.74, 0.26), (0.5, 0.5), (0.26, 0.74), (0.74, 0.74)),
    ((0.28, 0.24), (0.72, 0.24), (0.28, 0.5), (0.72, 0.5), (0.28, 0.76), (0.72, 0.76)),
)

D4_S = 1.08
D4_VERTS = (
    (D4_S, D4_S, D4_S),
    (D4_S, -D4_S, -D4_S),
    (-D4_S, D4_S, -D4_S),
    (-D4_S, -D4_S, D4_S),
)

D4_FACES = (
    ((1, 2, 3), 1),
    ((0, 3, 2), 2),
    ((0, 1, 3), 3),
    ((0, 2, 1), 4),
)

D8_S = 1.48
D8_VERTS = (
    (0.0, -D8_S, 0.0),
    (0.0, D8_S, 0.0),
    (D8_S, 0.0, 0.0),
    (-D8_S, 0.0, 0.0),
    (0.0, 0.0, D8_S),
    (0.0, 0.0, -D8_S),
)

D8_FACES = (
    ((0, 2, 5), 1),
    ((0, 4, 2), 2),
    ((0, 3, 4), 3),
    ((0, 5, 3), 4),
    ((1, 5, 2), 5),
    ((1, 2, 4), 6),
    ((1, 4, 3), 7),
    ((1, 3, 5), 8),
)


def _rand_int(n):
    if n <= 1:
        return 0
    try:
        raw = os.urandom(2)
        val = (raw[0] << 8) | raw[1]
    except Exception:
        val = time.ticks_us() & 0xFFFF
    return val % n


def _mesh_for(sides):
    if sides == 4:
        return D4_VERTS, D4_FACES
    if sides == 8:
        return D8_VERTS, D8_FACES
    return D6_VERTS, D6_FACES


def _face_normal(verts, idxs):
    cx = 0.0
    cy = 0.0
    cz = 0.0
    n = len(idxs)
    for i in idxs:
        v = verts[i]
        cx += v[0]
        cy += v[1]
        cz += v[2]
    cx /= n
    cy /= n
    cz /= n
    l = math.sqrt(cx * cx + cy * cy + cz * cz)
    if l < 0.0001:
        return (0.0, 0.0, -1.0)
    return (cx / l, cy / l, cz / l)


def _target_angles(sides, val):
    verts, faces = _mesh_for(sides)
    idxs = faces[0][0]
    for f_idxs, f_val in faces:
        if f_val == val:
            idxs = f_idxs
            break
    nx, ny, nz = _face_normal(verts, idxs)
    r = math.sqrt(nx * nx + nz * nz)
    ry = math.atan2(nx, -nz) if r > 0.0001 else 0.0
    rx = math.atan2(-ny, r)
    return rx + 0.24, ry - 0.28


def _rot_pt(x, y, z, sx, cx, sy, cy):
    x1 = x * cy + z * sy
    z1 = -x * sy + z * cy
    y2 = y * cx - z1 * sx
    z2 = y * sx + z1 * cx
    return x1, y2, z2


def _fill_poly(s, pts, col):
    n = len(pts)
    min_y = pts[0][1]
    max_y = min_y
    for i in range(1, n):
        py = pts[i][1]
        if py < min_y:
            min_y = py
        if py > max_y:
            max_y = py
    y0 = int(min_y)
    y1 = int(max_y)
    if y1 < CLIP_TOP or y0 > CLIP_BOT:
        return
    if y0 < CLIP_TOP:
        y0 = CLIP_TOP
    if y1 > CLIP_BOT:
        y1 = CLIP_BOT
    for y in range(y0, y1 + 1):
        lx = 9999
        rx = -9999
        for i in range(n):
            ax, ay = pts[i]
            bx, by = pts[(i + 1) % n]
            if (ay <= y <= by) or (by <= y <= ay):
                if ay == by:
                    if ax < lx:
                        lx = ax
                    if ax > rx:
                        rx = ax
                    if bx < lx:
                        lx = bx
                    if bx > rx:
                        rx = bx
                else:
                    ix = ax + (bx - ax) * (y - ay) / (by - ay)
                    if ix < lx:
                        lx = ix
                    if ix > rx:
                        rx = ix
        if lx <= rx:
            ix0 = int(lx)
            ix1 = int(rx)
            if ix0 < 0:
                ix0 = 0
            if ix1 > 239:
                ix1 = 239
            if ix1 >= ix0:
                s.rect(ix0, y, ix1 - ix0 + 1, 1, col, True)


def _draw_line(s, x0, y0, x1, y1, col):
    x0 = int(x0)
    y0 = int(y0)
    x1 = int(x1)
    y1 = int(y1)
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx - dy
    while True:
        if 0 <= x0 < 240 and CLIP_TOP <= y0 <= CLIP_BOT:
            s.rect(x0, y0, 1, 1, col, True)
        if x0 == x1 and y0 == y1:
            break
        e2 = err * 2
        if e2 > -dy:
            err -= dy
            x0 += sx
        if e2 < dx:
            err += dx
            y0 += sy


def _draw_dot(s, cx, cy, r, col):
    cx = int(cx)
    cy = int(cy)
    if cy + r < CLIP_TOP or cy - r > CLIP_BOT:
        return
    if r <= 2:
        s.rect(cx - r, cy - r, r * 2 + 1, r * 2 + 1, col, True)
    else:
        s.rect(cx - r + 1, cy - r, r * 2 - 1, r * 2 + 1, col, True)
        s.rect(cx - r, cy - r + 1, r * 2 + 1, r * 2 - 1, col, True)


def _layout_slots(count):
    if count == 1:
        return ((120, 106, 164, 4.2, 4, 88),)
    if count == 2:
        return (
            (64, 106, 118, 4.4, 3, 76),
            (176, 106, 118, 4.4, 3, 76),
        )
    if count == 3:
        return (
            (68, 68, 92, 4.6, 2, 62),
            (172, 68, 92, 4.6, 2, 62),
            (120, 144, 92, 4.6, 2, 62),
        )
    return (
        (68, 68, 90, 4.6, 2, 62),
        (172, 68, 90, 4.6, 2, 62),
        (68, 144, 90, 4.6, 2, 62),
        (172, 144, 90, 4.6, 2, 62),
    )


def _draw_die_3d(s, sides, cx, cy, fov, cam_z, pip_r, rx, ry, target_val, rolling):
    verts, faces = _mesh_for(sides)
    sx = math.sin(rx)
    cxr = math.cos(rx)
    sy = math.sin(ry)
    cyr = math.cos(ry)

    rverts = []
    pverts = []
    for x, y, z in verts:
        rxv, ryv, rzv = _rot_pt(x, y, z, sx, cxr, sy, cyr)
        rverts.append((rxv, ryv, rzv))
        k = fov / (rzv + cam_z)
        pverts.append((cx + rxv * k, cy + ryv * k))

    edge_col = s.rgb(65, 72, 84)
    pip_blk = s.rgb(24, 28, 34)
    pip_red = s.rgb(218, 44, 44)

    for idxs, fval in faces:
        p0 = pverts[idxs[0]]
        p1 = pverts[idxs[1]]
        p2 = pverts[idxs[2]]
        cross = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p1[1] - p0[1]) * (p2[0] - p0[0])
        if cross <= 0:
            continue

        pts = [pverts[i] for i in idxs]
        v0 = rverts[idxs[0]]
        v1 = rverts[idxs[1]]
        v2 = rverts[idxs[2]]
        e1x, e1y, e1z = v1[0] - v0[0], v1[1] - v0[1], v1[2] - v0[2]
        e2x, e2y, e2z = v2[0] - v0[0], v2[1] - v0[1], v2[2] - v0[2]
        nx = -(e1y * e2z - e1z * e2y)
        ny = -(e1z * e2x - e1x * e2z)
        nz = -(e1x * e2y - e1y * e2x)
        nl = math.sqrt(nx * nx + ny * ny + nz * nz)
        if nl > 0.0001:
            nx /= nl
            ny /= nl
            nz /= nl

        light = nx * -0.35 + ny * -0.45 + nz * -0.82
        if light < 0.0:
            light = 0.0
        if light > 1.0:
            light = 1.0

        if sides == 6:
            shade = int(142 + light * 108)
            f_col = s.rgb(shade, shade, min(255, shade + 4))
        elif sides == 4:
            r_c = int(130 + light * 95)
            g_c = int(156 + light * 92)
            b_c = int(146 + light * 90)
            f_col = s.rgb(r_c, g_c, b_c)
        else:
            r_c = int(134 + light * 92)
            g_c = int(148 + light * 92)
            b_c = int(168 + light * 84)
            f_col = s.rgb(r_c, g_c, b_c)

        _fill_poly(s, pts, f_col)

        plen = len(pts)
        for i in range(plen):
            a = pts[i]
            b = pts[(i + 1) % plen]
            _draw_line(s, a[0], a[1], b[0], b[1], edge_col)

        if sides == 6:
            rv0 = rverts[idxs[0]]
            rv1 = rverts[idxs[1]]
            rv2 = rverts[idxs[2]]
            rv3 = rverts[idxs[3]]
            p_col = pip_red if fval == 1 else pip_blk
            pr = pip_r + 1 if (fval == 1 and pip_r >= 3) else pip_r
            for u, v in D6_PIPS[fval]:
                w0 = (1.0 - u) * (1.0 - v)
                w1 = u * (1.0 - v)
                w2 = u * v
                w3 = (1.0 - u) * v
                px = rv0[0] * w0 + rv1[0] * w1 + rv2[0] * w2 + rv3[0] * w3
                py = rv0[1] * w0 + rv1[1] * w1 + rv2[1] * w2 + rv3[1] * w3
                pz = rv0[2] * w0 + rv1[2] * w1 + rv2[2] * w2 + rv3[2] * w3
                k = fov / (pz + cam_z)
                _draw_dot(s, cx + px * k, cy + py * k, pr, p_col)
        else:
            if nz < -0.25:
                mx = 0.0
                my = 0.0
                mz = 0.0
                for i in idxs:
                    rv = rverts[i]
                    mx += rv[0]
                    my += rv[1]
                    mz += rv[2]
                mx /= plen
                my /= plen
                mz /= plen
                k = fov / (mz + cam_z)
                tx = int(cx + mx * k)
                ty = int(cy + my * k)
                txt = str(fval)
                sc = 2 if (fov >= 140 and not rolling) else 1
                tw = s.text_width(txt, sc)
                th = 16 * sc
                t_col = pip_red if (not rolling and fval == target_val) else pip_blk
                if CLIP_TOP <= ty - th // 2 and ty + th // 2 <= CLIP_BOT:
                    s.text(txt, tx - tw // 2, ty - th // 2, t_col, sc)


def _draw_die_2d(s, sides, cx, cy, box, val, rolling):
    x0 = cx - box // 2
    y0 = cy - box // 2
    bg = s.rgb(236, 238, 244) if sides == 6 else s.rgb(24, 30, 38)
    bd = s.rgb(120, 128, 142) if sides == 6 else (s.rgb(180, 186, 198) if rolling else s.GREEN)
    s.rect(x0, y0, box, box, bg, True)
    s.rect(x0, y0, box, box, bd, False)
    s.rect(x0 + 1, y0 + 1, box - 2, box - 2, bd, False)

    if sides == 6:
        r = 5 if box >= 80 else (4 if box >= 70 else 3)
        p_col = s.rgb(218, 44, 44) if val == 1 else s.rgb(24, 28, 34)
        pr = r + 2 if (val == 1 and box >= 70) else r
        for u, v in D6_PIPS[val]:
            px = x0 + int(u * box)
            py = y0 + int(v * box)
            _draw_dot(s, px, py, pr, p_col)
    else:
        tag = "D%d" % sides
        s.text(tag, x0 + 5, y0 + 4, s.rgb(130, 140, 155), 1)
        txt = str(val)
        if box >= 80 and len(txt) <= 2:
            sc = 3
        elif len(txt) <= 2:
            sc = 2
        else:
            sc = 1
        tw = s.text_width(txt, sc)
        th = 16 * sc
        col = s.WHITE if rolling else s.GREEN
        s.text(txt, cx - tw // 2, cy - th // 2 + 5, col, sc)


def _draw_screen(ctx, sides, count, use_3d, values, angles, y_offs, history, rolling, msg):
    s = ctx.screen
    s.clear()

    is_3d = use_3d and (sides in DICE_3D)
    hdr = "D%d x%d" % (sides, count)
    s.text(hdr, 10, 6, s.GREEN, 1)

    if sides in DICE_3D:
        m_txt = "3D" if is_3d else "2D"
        m_col = s.GREEN if is_3d else s.WHITE
    else:
        m_txt = "2D"
        m_col = s.rgb(150, 156, 168)
    s.text(m_txt, 230 - s.text_width(m_txt, 1), 6, m_col, 1)

    if count > 1 and not rolling:
        tot = "合計:%d" % sum(values)
        s.text(tot, (240 - s.text_width(tot, 1)) // 2, 6, s.WHITE, 1)

    s.rect(0, 25, 240, 1, s.rgb(48, 54, 66), True)

    slots = _layout_slots(count)
    for i in range(count):
        cx, cy, fov, cam_z, pip_r, box = slots[i]
        dy = y_offs[i] if i < len(y_offs) else 0
        if is_3d:
            rx, ry = angles[i]
            _draw_die_3d(s, sides, cx, cy + dy, fov, cam_z, pip_r, rx, ry, values[i], rolling)
        else:
            _draw_die_2d(s, sides, cx, cy + dy, box, values[i], rolling)

    s.rect(0, 186, 240, 1, s.rgb(40, 46, 56), True)

    if msg:
        s.text(msg, (240 - s.text_width(msg, 1)) // 2, 189, s.GREEN, 1)
    elif history:
        h_str = "履歴: " + ", ".join(history)
        if s.text_width(h_str, 1) > 224:
            h_str = h_str[:26]
        s.text(h_str, (240 - s.text_width(h_str, 1)) // 2, 189, s.rgb(165, 172, 184), 1)
    else:
        sub = "Aでサイコロを振る"
        s.text(sub, (240 - s.text_width(sub, 1)) // 2, 189, s.rgb(130, 136, 148), 1)

    h1 = "A:振る 上下:面数 X:個数"
    h2 = "Y:3D/2D 左右:回転 B:戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 206, s.rgb(145, 150, 160), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 222, s.rgb(145, 150, 160), 1)
    s.show()


def _init_values(sides, count):
    vals = []
    angs = []
    for _ in range(count):
        v = _rand_int(sides) + 1
        vals.append(v)
        if sides in DICE_3D:
            angs.append(_target_angles(sides, v))
        else:
            angs.append((0.0, 0.0))
    return vals, angs


def _roll_anim(ctx, sides, count, use_3d, history):
    is_3d = use_3d and (sides in DICE_3D)
    final_vals = [_rand_int(sides) + 1 for _ in range(count)]
    targets = [_target_angles(sides, v) if is_3d else (0.0, 0.0) for v in final_vals]

    if is_3d:
        starts = []
        for tx, ty in targets:
            sx = tx + TWO_PI * (2 + _rand_int(2)) + (_rand_int(20) - 10) * 0.12
            sy = ty + TWO_PI * (2 + _rand_int(2)) * (1 if _rand_int(2) else -1) + (_rand_int(20) - 10) * 0.12
            starts.append((sx, sy))
        steps = 13
        bounce = 16 if count <= 2 else 10
        for step in range(steps):
            t = (step + 1) / steps
            ease = 1.0 - (1.0 - t) * (1.0 - t) * (1.0 - t)
            cur_angs = []
            y_offs = []
            b_off = -int(math.sin(t * PI) * bounce)
            for i in range(count):
                rx = starts[i][0] + (targets[i][0] - starts[i][0]) * ease
                ry = starts[i][1] + (targets[i][1] - starts[i][1]) * ease
                cur_angs.append((rx, ry))
                y_offs.append(b_off)
            if ctx.power.screen_on():
                _draw_screen(ctx, sides, count, use_3d, final_vals, cur_angs, y_offs, history, True, "")
            time.sleep_ms(18)
    else:
        steps = 10
        for step in range(steps):
            tmp_vals = [_rand_int(sides) + 1 for _ in range(count)]
            y_offs = [-4 if step % 2 == 0 else 4 for _ in range(count)]
            if ctx.power.screen_on():
                _draw_screen(ctx, sides, count, use_3d, tmp_vals, targets, y_offs, history, True, "")
            time.sleep_ms(22 + step * 10)

    return final_vals, targets


def run(ctx):
    die_idx = int(ctx.storage.load("die_idx", 0))
    if die_idx < 0 or die_idx >= len(DICE_TYPES):
        die_idx = 0
    count = int(ctx.storage.load("count", 1))
    if count < 1 or count > 4:
        count = 1
    use_3d = bool(ctx.storage.load("use_3d", True))

    sides = DICE_TYPES[die_idx]
    values, angles = _init_values(sides, count)
    history = []
    msg = ""
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            _draw_screen(ctx, sides, count, use_3d, values, angles, (0, 0, 0, 0), history, False, msg)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e in ("b", "back"):
            return
        elif e in ("a", "press"):
            msg = ""
            ctx.input.clear()
            values, angles = _roll_anim(ctx, sides, count, use_3d, history)
            entry = str(values[0]) if count == 1 else str(sum(values))
            history.insert(0, entry)
            if len(history) > 6:
                history = history[:6]
            ctx.input.clear()
            dirty = True
        elif e == "up":
            die_idx = (die_idx - 1) % len(DICE_TYPES)
            sides = DICE_TYPES[die_idx]
            ctx.storage.save("die_idx", die_idx)
            values, angles = _init_values(sides, count)
            history = []
            msg = ""
            dirty = True
        elif e == "down":
            die_idx = (die_idx + 1) % len(DICE_TYPES)
            sides = DICE_TYPES[die_idx]
            ctx.storage.save("die_idx", die_idx)
            values, angles = _init_values(sides, count)
            history = []
            msg = ""
            dirty = True
        elif e == "x":
            count = (count % 4) + 1
            ctx.storage.save("count", count)
            values, angles = _init_values(sides, count)
            history = []
            msg = ""
            dirty = True
        elif e == "y":
            if sides in DICE_3D:
                use_3d = not use_3d
                ctx.storage.save("use_3d", use_3d)
                msg = "表示: " + ("3D" if use_3d else "2D")
            else:
                msg = "D4/D6/D8のみ3D対応"
            dirty = True
        elif e in ("left", "right"):
            if use_3d and sides in DICE_3D:
                delta = 0.35 if e == "right" else -0.35
                angles = [(rx, ry + delta) for rx, ry in angles]
                msg = ""
                dirty = True

        time.sleep_ms(15)