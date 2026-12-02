import time

try:
    import urandom as random
except ImportError:
    import random

from launcher.storage import Storage

NAME = "2048"
ICON = "32x32:00000000000000003ffe7ffc3ffe7ffc3ffe600c3ffe600c3ffe600c3ffe600c3ffe600c3ffe600c3ffe600c3ffe600c3ffe600c3ffe7ffc3ffe7ffc00000000000000003ffe7ffc3ffe7ffc30067ffc30067ffc3006783c3006783c3006783c3006783c3006783c30067ffc30067ffc3ffe7ffc3ffe7ffc0000000000000000"

TILE_W = 44
TILE_H = 41
GAP = 4
PAD = 4
BOARD_W = TILE_W * 4 + GAP * 3 + PAD * 2
BOARD_H = TILE_H * 4 + GAP * 3 + PAD * 2
BOARD_X = (240 - BOARD_W) // 2
BOARD_Y = 28

SLIDE_EASE = (45, 86)
POP_EXPAND = (4,)
SPAWN_PCT = (62,)
MOVE_COOLDOWN_MS = 160


def _anim_enabled():
    return bool(Storage("settings").load("animation", True))


def _cell_xy(r, c):
    return (
        BOARD_X + PAD + c * (TILE_W + GAP),
        BOARD_Y + PAD + r * (TILE_H + GAP),
    )


def _copy_grid(grid):
    return [row[:] for row in grid]


def _empty_cells(grid):
    cells = []
    for r in range(4):
        for c in range(4):
            if grid[r][c] == 0:
                cells.append((r, c))
    return cells


def _spawn(grid):
    cells = _empty_cells(grid)
    if not cells:
        return None
    r, c = cells[random.getrandbits(8) % len(cells)]
    grid[r][c] = 4 if (random.getrandbits(8) % 10) == 0 else 2
    return (r, c)


def _new_game():
    grid = [[0, 0, 0, 0] for _ in range(4)]
    _spawn(grid)
    pos = _spawn(grid)
    return grid, 0, None, 0, pos


def _slide_line(cells):
    nz = [(r, c, v) for (r, c, v) in cells if v > 0]
    res = [0, 0, 0, 0]
    moves = []
    merged = []
    gained = 0
    dst = 0
    i = 0
    n = len(nz)
    while i < n:
        r1, c1, v1 = nz[i]
        dr, dc, _ = cells[dst]
        if i + 1 < n and nz[i + 1][2] == v1:
            r2, c2, _ = nz[i + 1]
            nv = v1 * 2
            res[dst] = nv
            moves.append((v1, r1, c1, dr, dc))
            moves.append((v1, r2, c2, dr, dc))
            merged.append((dr, dc))
            gained += nv
            i += 2
        else:
            res[dst] = v1
            moves.append((v1, r1, c1, dr, dc))
            i += 1
        dst += 1
    return res, gained, moves, merged


def _move(grid, direction):
    new_grid = [[0, 0, 0, 0] for _ in range(4)]
    total_gained = 0
    all_moves = []
    all_merged = []

    for idx in range(4):
        if direction == "left":
            cells = [(idx, c, grid[idx][c]) for c in range(4)]
        elif direction == "right":
            cells = [(idx, c, grid[idx][c]) for c in range(3, -1, -1)]
        elif direction == "up":
            cells = [(r, idx, grid[r][idx]) for r in range(4)]
        else:
            cells = [(r, idx, grid[r][idx]) for r in range(3, -1, -1)]

        res, gained, moves, merged = _slide_line(cells)
        total_gained += gained
        all_moves.extend(moves)
        all_merged.extend(merged)
        for k in range(4):
            r, c, _ = cells[k]
            new_grid[r][c] = res[k]

    moved = (new_grid != grid)
    return new_grid, total_gained, moved, all_moves, all_merged


def _can_move(grid):
    for r in range(4):
        for c in range(4):
            v = grid[r][c]
            if v == 0:
                return True
            if c < 3 and v == grid[r][c + 1]:
                return True
            if r < 3 and v == grid[r + 1][c]:
                return True
    return False


def _valid_grid(g):
    if not isinstance(g, list) or len(g) != 4:
        return False
    for row in g:
        if not isinstance(row, list) or len(row) != 4:
            return False
        for v in row:
            if not isinstance(v, int) or v < 0:
                return False
    return True


def _load_state(ctx):
    if ctx.storage is None:
        g, sc, pg, ps, pos = _new_game()
        return g, sc, 0, pg, ps, pos
    d = ctx.storage.load("state", None)
    if not isinstance(d, dict) or not _valid_grid(d.get("grid")):
        best = d.get("best", 0) if isinstance(d, dict) else 0
        if not isinstance(best, int) or best < 0:
            best = 0
        g, sc, pg, ps, pos = _new_game()
        return g, sc, best, pg, ps, pos

    grid = d["grid"]
    score = d.get("score", 0)
    best = d.get("best", 0)
    if not isinstance(score, int) or score < 0:
        score = 0
    if not isinstance(best, int) or best < score:
        best = score
    prev_grid = d.get("prev_grid", None)
    if not _valid_grid(prev_grid):
        prev_grid = None
    prev_score = d.get("prev_score", 0)
    if not isinstance(prev_score, int) or prev_score < 0:
        prev_score = 0
    return grid, score, best, prev_grid, prev_score, None


def _save_state(ctx, grid, score, best, prev_grid, prev_score):
    if ctx.storage is None:
        return
    ctx.storage.save("state", {
        "grid": grid,
        "score": score,
        "best": best,
        "prev_grid": prev_grid,
        "prev_score": prev_score,
    })


def _tile_colors(s, v):
    if v == 0:
        return s.rgb(36, 40, 48), s.WHITE
    if v == 2:
        return s.rgb(215, 210, 200), s.rgb(30, 30, 35)
    if v == 4:
        return s.rgb(220, 198, 160), s.rgb(30, 30, 35)
    if v == 8:
        return s.rgb(235, 158, 92), s.WHITE
    if v == 16:
        return s.rgb(240, 126, 70), s.WHITE
    if v == 32:
        return s.rgb(235, 96, 70), s.WHITE
    if v == 64:
        return s.rgb(222, 66, 46), s.WHITE
    if v == 128:
        return s.rgb(232, 196, 84), s.rgb(25, 25, 30)
    if v == 256:
        return s.rgb(232, 184, 62), s.rgb(25, 25, 30)
    if v == 512:
        return s.rgb(232, 172, 42), s.rgb(25, 25, 30)
    if v == 1024:
        return s.rgb(224, 154, 24), s.WHITE
    if v == 2048:
        return s.GREEN, s.BLACK
    if v == 4096:
        return s.rgb(64, 196, 230), s.BLACK
    if v == 8192:
        return s.rgb(88, 128, 240), s.WHITE
    if v == 16384:
        return s.rgb(168, 86, 224), s.WHITE
    if v == 32768:
        return s.rgb(228, 76, 152), s.WHITE
    return s.rgb(242, 244, 248), s.rgb(20, 22, 28)


def _format_tile(s, v, max_w):
    txt = str(v)
    if len(txt) <= 2 and s.text_width(txt, 2) <= max_w - 4:
        return txt, 2
    if s.text_width(txt, 1) <= max_w - 2:
        return txt, 1
    if v >= 1000000:
        return "%dM" % (v // 1000000), 1
    return "%dK" % (v // 1000), 1


def _draw_chrome(s, score, best):
    s.clear()
    scr_txt = "SCR:%d" % score
    best_txt = "BEST:%d" % best
    s.text(scr_txt, 10, 6, s.WHITE, 1)
    s.text(best_txt, 230 - s.text_width(best_txt, 1), 6, s.GREEN, 1)

    s.rect(BOARD_X, BOARD_Y, BOARD_W, BOARD_H, s.rgb(22, 26, 32), True)
    s.rect(BOARD_X, BOARD_Y, BOARD_W, BOARD_H, s.rgb(65, 70, 80), False)

    empty_bg = s.rgb(36, 40, 48)
    for r in range(4):
        for c in range(4):
            x, y = _cell_xy(r, c)
            s.rect(x, y, TILE_W, TILE_H, empty_bg, True)

    hint = "B:戻す X:新規 Y長押:終了"
    s.text(hint, (240 - s.text_width(hint, 1)) // 2, 220, s.rgb(150, 150, 150), 1)


def _draw_tile(s, x, y, w, h, v, highlight=False, show_text=True):
    bg, fg = _tile_colors(s, v)
    s.rect(x, y, w, h, bg, True)
    if highlight:
        s.rect(x, y, w, h, s.WHITE, False)
    if show_text and v > 0:
        txt, sc = _format_tile(s, v, w)
        tw = s.text_width(txt, sc)
        th = 16 * sc
        s.text(txt, x + (w - tw) // 2, y + (h - th) // 2, fg, sc)


def _draw_banner(s, title, sub, border_col):
    bx, by, bw, bh = 18, 84, 204, 72
    s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
    s.rect(bx, by, bw, bh, border_col, False)
    s.rect(bx + 1, by + 1, bw - 2, bh - 2, border_col, False)
    s.text(title, (240 - s.text_width(title, 1)) // 2, by + 14, border_col, 1)
    s.text(sub, (240 - s.text_width(sub, 1)) // 2, by + 42, s.WHITE, 1)


def _draw(s, grid, score, best, last_spawn, mode):
    _draw_chrome(s, score, best)

    for r in range(4):
        for c in range(4):
            v = grid[r][c]
            if v > 0:
                x, y = _cell_xy(r, c)
                _draw_tile(s, x, y, TILE_W, TILE_H, v, highlight=(last_spawn == (r, c)))

    if mode == "over":
        _draw_banner(s, "GAME OVER", "B:戻す  A/X:新規", s.RED)
    elif mode == "confirm":
        _draw_banner(s, "新規開始しますか?", "A:はい  B:いいえ", s.GREEN)

    s.show()


def _animate_move(ctx, moves, grid, merged, spawn_pos, old_score, new_score, old_best, new_best):
    if not ctx.power.screen_on():
        return
    s = ctx.screen

    has_slide = False
    for _, r0, c0, r1, c1 in moves:
        if r0 != r1 or c0 != c1:
            has_slide = True
            break

    if has_slide:
        for pct in SLIDE_EASE:
            _draw_chrome(s, old_score, old_best)
            for v, r0, c0, r1, c1 in moves:
                x0, y0 = _cell_xy(r0, c0)
                x1, y1 = _cell_xy(r1, c1)
                x = x0 + ((x1 - x0) * pct) // 100
                y = y0 + ((y1 - y0) * pct) // 100
                _draw_tile(s, x, y, TILE_W, TILE_H, v)
            s.show()

    merged_set = set(merged)
    for step in range(len(POP_EXPAND)):
        _draw_chrome(s, new_score, new_best)
        ex = POP_EXPAND[step]
        sp = SPAWN_PCT[step]

        for r in range(4):
            for c in range(4):
                v = grid[r][c]
                if v == 0:
                    continue
                if (r, c) in merged_set or (r, c) == spawn_pos:
                    continue
                x, y = _cell_xy(r, c)
                _draw_tile(s, x, y, TILE_W, TILE_H, v)

        if spawn_pos is not None:
            sr, sc = spawn_pos
            sv = grid[sr][sc]
            if sv > 0:
                sx, sy = _cell_xy(sr, sc)
                sw = max(8, (TILE_W * sp) // 100)
                sh = max(8, (TILE_H * sp) // 100)
                ox = sx + (TILE_W - sw) // 2
                oy = sy + (TILE_H - sh) // 2
                _draw_tile(s, ox, oy, sw, sh, sv, highlight=True, show_text=(sp >= 60))

        for mr, mc in merged:
            mv = grid[mr][mc]
            if mv > 0:
                mx, my = _cell_xy(mr, mc)
                _draw_tile(s, mx - ex, my - ex, TILE_W + ex * 2, TILE_H + ex * 2, mv, highlight=True)

        s.show()


def run(ctx):
    s = ctx.screen
    anim = _anim_enabled()
    grid, score, best, prev_grid, prev_score, last_spawn = _load_state(ctx)
    mode = "over" if not _can_move(grid) else "play"
    last_move_ms = time.ticks_add(time.ticks_ms(), -MOVE_COOLDOWN_MS)
    last_move_dir = None
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            _draw(s, grid, score, best, last_spawn, mode)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            _save_state(ctx, grid, score, best, prev_grid, prev_score)
            return
        elif mode == "confirm":
            if e in ("a", "press"):
                grid, score, prev_grid, prev_score, last_spawn = _new_game()
                mode = "play"
                _save_state(ctx, grid, score, best, prev_grid, prev_score)
                dirty = True
            elif e in ("b", "x"):
                mode = "play"
                dirty = True
        elif mode == "over":
            if e == "b" and prev_grid is not None:
                grid = _copy_grid(prev_grid)
                score = prev_score
                prev_grid = None
                last_spawn = None
                mode = "play"
                _save_state(ctx, grid, score, best, prev_grid, prev_score)
                dirty = True
            elif e in ("a", "press", "x"):
                grid, score, prev_grid, prev_score, last_spawn = _new_game()
                mode = "play"
                _save_state(ctx, grid, score, best, prev_grid, prev_score)
                dirty = True
        else:
            if e in ("left", "right", "up", "down"):
                now = time.ticks_ms()
                if e == last_move_dir and time.ticks_diff(now, last_move_ms) < MOVE_COOLDOWN_MS:
                    continue
                new_grid, gained, moved, moves, merged = _move(grid, e)
                if moved:
                    old_score = score
                    old_best = best
                    prev_grid = _copy_grid(grid)
                    prev_score = score
                    grid = new_grid
                    score += gained
                    if score > best:
                        best = score
                    last_spawn = _spawn(grid)
                    if anim:
                        _animate_move(ctx, moves, grid, merged, last_spawn, old_score, score, old_best, best)
                    if not _can_move(grid):
                        mode = "over"
                    if ctx.power.screen_on():
                        _draw(s, grid, score, best, last_spawn, mode)
                        dirty = False
                    else:
                        dirty = True
                    _save_state(ctx, grid, score, best, prev_grid, prev_score)
                    ctx.input.clear()
                    last_move_ms = time.ticks_ms()
                    last_move_dir = e
            elif e == "b":
                if prev_grid is not None:
                    grid = _copy_grid(prev_grid)
                    score = prev_score
                    prev_grid = None
                    last_spawn = None
                    _save_state(ctx, grid, score, best, prev_grid, prev_score)
                    dirty = True
            elif e == "x":
                if score > 0:
                    mode = "confirm"
                else:
                    grid, score, prev_grid, prev_score, last_spawn = _new_game()
                    _save_state(ctx, grid, score, best, prev_grid, prev_score)
                dirty = True

        time.sleep_ms(15)