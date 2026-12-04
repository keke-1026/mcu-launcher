import gc
import os
import time

try:
    from binascii import unhexlify
except ImportError:
    from ubinascii import unhexlify

NAME = "オセロ"
ICON = "32x32:000000001ffffff83ffffffc600180066001800661e1878663f18cc667f9986667f9986667f9986667f9986663f18cc661e1878660018006600180067ffffffe7ffffffe600180066001800661e1878663318fc666199fe666199fe666199fe666199fe663318fc661e1878660018006600180063ffffffc1ffffff800000000"

EMPTY = 0
BLACK = 1
WHITE = 2

BOARD_X = 24
BOARD_Y = 26
CELL = 24

DIRS = (
    (-1, -1), (0, -1), (1, -1),
    (-1, 0),           (1, 0),
    (-1, 1),  (0, 1),  (1, 1),
)

WEIGHTS = (
    120, -25,  20,   5,   5,  20, -25, 120,
    -25, -45,  -5,  -5,  -5,  -5, -45, -25,
     20,  -5,  15,   3,   3,  15,  -5,  20,
      5,  -5,   3,   3,   3,   3,  -5,   5,
      5,  -5,   3,   3,   3,   3,  -5,   5,
     20,  -5,  15,   3,   3,  15,  -5,  20,
    -25, -45,  -5,  -5,  -5,  -5, -45, -25,
    120, -25,  20,   5,   5,  20, -25, 120,
)

DISC_FILL = unhexlify(
    "03f0000ffc001ffe003fff007fff807fff80"
    "ffffc0ffffc0ffffc0ffffc0ffffc0ffffc0"
    "7fff807fff803fff001ffe000ffc0003f000"
)

DISC_RING = unhexlify(
    "03f0000c0c00100200200100400080400080"
    "800040800040800040800040800040800040"
    "4000804000802001001002000c0c0003f000"
)

LEVEL_NAMES = ("よわい", "ふつう", "つよい")


def _rand_int(n):
    if n <= 1:
        return 0
    try:
        raw = os.urandom(2)
        val = (raw[0] << 8) | raw[1]
    except Exception:
        val = time.ticks_us() & 0xFFFF
    return val % n


def _new_board():
    b = bytearray(64)
    b[27] = WHITE
    b[28] = BLACK
    b[35] = BLACK
    b[36] = WHITE
    return b


def _board_to_str(board):
    return "".join(str(v) for v in board)


def _str_to_board(raw):
    if not isinstance(raw, str) or len(raw) != 64:
        return None
    b = bytearray(64)
    for i in range(64):
        ch = raw[i]
        if ch == "0":
            b[i] = EMPTY
        elif ch == "1":
            b[i] = BLACK
        elif ch == "2":
            b[i] = WHITE
        else:
            return None
    return b


def _save_game(ctx, board, turn, mode, level, first, last_move, cursor):
    ctx.storage.save("saved_game", {
        "board": _board_to_str(board),
        "turn": turn,
        "mode": mode,
        "level": level,
        "first": first,
        "last_move": last_move,
        "cursor": cursor,
    })


def _clear_saved_game(ctx):
    ctx.storage.save("saved_game", None)


def _load_saved_game(ctx):
    data = ctx.storage.load("saved_game", None)
    if not isinstance(data, dict):
        return None
    board = _str_to_board(data.get("board"))
    if board is None:
        return None
    turn = data.get("turn")
    mode = data.get("mode")
    level = data.get("level")
    first = data.get("first")
    last_move = data.get("last_move", -1)
    cursor = data.get("cursor", 27)
    if turn not in (BLACK, WHITE) or mode not in (0, 1) or level not in (0, 1, 2) or first not in (0, 1):
        return None
    if not isinstance(last_move, int) or last_move < -1 or last_move > 63:
        last_move = -1
    if not isinstance(cursor, int) or cursor < 0 or cursor > 63:
        cursor = 27
    return {
        "board": board,
        "turn": turn,
        "mode": mode,
        "level": level,
        "first": first,
        "last_move": last_move,
        "cursor": cursor,
    }


def _count_discs(board):
    bc = 0
    wc = 0
    for v in board:
        if v == BLACK:
            bc += 1
        elif v == WHITE:
            wc += 1
    return bc, wc


def _get_flips(board, idx, color):
    if board[idx] != EMPTY:
        return None
    opp = WHITE if color == BLACK else BLACK
    x0 = idx & 7
    y0 = idx >> 3
    flips = []
    for dx, dy in DIRS:
        x = x0 + dx
        y = y0 + dy
        line = []
        while 0 <= x < 8 and 0 <= y < 8:
            pos = (y << 3) | x
            v = board[pos]
            if v == opp:
                line.append(pos)
            elif v == color:
                if line:
                    flips.extend(line)
                break
            else:
                break
            x += dx
            y += dy
    return flips if flips else None


def _valid_moves(board, color):
    moves = {}
    for idx in range(64):
        if board[idx] == EMPTY:
            flips = _get_flips(board, idx, color)
            if flips:
                moves[idx] = flips
    return moves


def _apply_move(board, idx, color, flips):
    nb = bytearray(board)
    nb[idx] = color
    for p in flips:
        nb[p] = color
    return nb


def _eval_board(board, ai_color, empties):
    opp = WHITE if ai_color == BLACK else BLACK
    my_cnt = 0
    op_cnt = 0
    pos_score = 0
    for i in range(64):
        v = board[i]
        if v == ai_color:
            my_cnt += 1
            pos_score += WEIGHTS[i]
        elif v == opp:
            op_cnt += 1
            pos_score -= WEIGHTS[i]
    if empties == 0:
        if my_cnt > op_cnt:
            return 10000 + (my_cnt - op_cnt)
        if my_cnt < op_cnt:
            return -10000 + (my_cnt - op_cnt)
        return 0
    if empties <= 10:
        return (my_cnt - op_cnt) * 18 + pos_score
    my_mob = len(_valid_moves(board, ai_color))
    op_mob = len(_valid_moves(board, opp))
    return pos_score + (my_mob - op_mob) * 12


def _search(board, turn, ai_color, depth, alpha, beta, empties, nodes):
    nodes[0] += 1
    if depth <= 0 or empties <= 0 or nodes[0] >= 1000:
        return _eval_board(board, ai_color, empties)

    opp = WHITE if turn == BLACK else BLACK
    moves = _valid_moves(board, turn)
    if not moves:
        opp_moves = _valid_moves(board, opp)
        if not opp_moves:
            return _eval_board(board, ai_color, 0)
        return _search(board, opp, ai_color, depth - 1, alpha, beta, empties, nodes)

    ordered = sorted(moves.keys(), key=lambda m: WEIGHTS[m], reverse=True)
    if turn == ai_color:
        best = -99999
        for m in ordered:
            nb = _apply_move(board, m, turn, moves[m])
            val = _search(nb, opp, ai_color, depth - 1, alpha, beta, empties - 1, nodes)
            if val > best:
                best = val
            if best > alpha:
                alpha = best
            if alpha >= beta or nodes[0] >= 1000:
                break
        return best
    else:
        best = 99999
        for m in ordered:
            nb = _apply_move(board, m, turn, moves[m])
            val = _search(nb, opp, ai_color, depth - 1, alpha, beta, empties - 1, nodes)
            if val < best:
                best = val
            if best < beta:
                beta = best
            if alpha >= beta or nodes[0] >= 1000:
                break
        return best


def _choose_cpu_move(board, moves, ai_color, level):
    keys = list(moves.keys())
    if len(keys) == 1:
        return keys[0]

    if level == 0:
        return keys[_rand_int(len(keys))]

    bc, wc = _count_discs(board)
    empties = 64 - bc - wc

    if level == 1:
        best_score = -99999
        best_list = []
        for m in keys:
            sc = WEIGHTS[m] + len(moves[m]) * 2
            if sc > best_score:
                best_score = sc
                best_list = [m]
            elif sc == best_score:
                best_list.append(m)
        return best_list[_rand_int(len(best_list))]

    depth = 4 if empties <= 10 else 3
    opp = WHITE if ai_color == BLACK else BLACK
    ordered = sorted(keys, key=lambda m: WEIGHTS[m], reverse=True)
    best_score = -99999
    best_move = ordered[0]
    alpha = -99999
    beta = 99999
    nodes = [0]

    for m in ordered:
        nb = _apply_move(board, m, ai_color, moves[m])
        val = _search(nb, opp, ai_color, depth - 1, alpha, beta, empties - 1, nodes)
        if val > best_score:
            best_score = val
            best_move = m
        if best_score > alpha:
            alpha = best_score
        if nodes[0] >= 1000:
            break
    gc.collect()
    return best_move


def _draw_mini_disc(s, x, y, color):
    if color == BLACK:
        s.rect(x + 1, y + 1, 10, 10, s.rgb(20, 22, 26), True)
        s.rect(x + 1, y + 1, 10, 10, s.rgb(130, 138, 150), False)
    else:
        s.rect(x + 1, y + 1, 10, 10, s.WHITE, True)
        s.rect(x + 1, y + 1, 10, 10, s.rgb(160, 165, 175), False)


def _draw_title(ctx, mode, level, first, sel, stats, saved):
    s = ctx.screen
    s.clear()
    has_saved = saved is not None
    title = "オセロ"
    s.text(title, (240 - s.text_width(title, 2)) // 2, 6 if has_saved else 10, s.GREEN, 2)
    s.rect(12, 41 if has_saved else 46, 216, 1, s.rgb(55, 62, 72), True)

    mode_val = "CPU対戦" if mode == 0 else "対人対戦"
    level_val = LEVEL_NAMES[level] if mode == 0 else "---"
    if mode == 0:
        first_val = "あなた(黒)" if first == 0 else "CPU(黒)"
    else:
        first_val = "黒から" if first == 0 else "白から"

    rows = [
        ("対戦モード", mode_val, True, False),
        ("CPUの強さ", level_val, mode == 0, False),
        ("先手", first_val, True, False),
    ]
    if has_saved:
        rows.append(("つづきから", "", True, True))
    rows.append(("対局スタート", "", True, True))

    y0 = 47 if has_saved else 56
    step = 27 if has_saved else 32
    rh = 23 if has_saved else 26
    ty_off = 3 if has_saved else 5

    for i, (label, val, enabled, is_btn) in enumerate(rows):
        y = y0 + i * step
        active = (i == sel)
        if active:
            bg = s.GREEN if is_btn else s.rgb(26, 42, 34)
            s.rect(12, y, 216, rh, bg, True)
            s.rect(12, y, 216, rh, s.GREEN, False)
        elif is_btn:
            s.rect(12, y, 216, rh, s.rgb(24, 34, 28), True)
            s.rect(12, y, 216, rh, s.rgb(70, 95, 78), False)

        if is_btn:
            col = s.BLACK if active else s.GREEN
            s.text(label, (240 - s.text_width(label, 1)) // 2, y + ty_off, col, 1)
        else:
            if not enabled:
                col = s.rgb(90, 95, 105)
            else:
                col = s.GREEN if active else s.WHITE
            s.text(label, 20, y + ty_off, col, 1)
            disp = "< " + val + " >" if (active and enabled) else val
            s.text(disp, 220 - s.text_width(disp, 1), y + ty_off, col, 1)

    if has_saved:
        sbc, swc = _count_discs(saved["board"])
        sm = "CPU" if saved["mode"] == 0 else "対人"
        st_txt = "中断: 黒%d-白%d (%s)" % (sbc, swc, sm)
        s.text(st_txt, (240 - s.text_width(st_txt, 1)) // 2, 184, s.GREEN, 1)
        rec_y = 202
    else:
        rec_y = 192

    rec = "CPU戦績: %d勝 %d敗 %d分" % (stats[0], stats[1], stats[2])
    s.text(rec, (240 - s.text_width(rec, 1)) // 2, rec_y, s.rgb(165, 172, 182), 1)

    hint = "上下:選択 左右/A:変更 B:戻る"
    s.text(hint, (240 - s.text_width(hint, 1)) // 2, 220 if has_saved else 218, s.rgb(140, 145, 155), 1)
    s.show()


def _title_screen(ctx, mode, level, first, stats, saved):
    has_saved = saved is not None
    total = 5 if has_saved else 4
    sel = 3
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            _draw_title(ctx, mode, level, first, sel, stats, saved)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e in ("b", "back"):
            return None
        elif e == "up":
            sel = (sel - 1) % total
            if sel == 1 and mode != 0:
                sel = 0
            dirty = True
        elif e == "down":
            sel = (sel + 1) % total
            if sel == 1 and mode != 0:
                sel = 2
            dirty = True
        elif e in ("left", "right"):
            d = 1 if e == "right" else -1
            if sel == 0:
                mode = (mode + d) % 2
                dirty = True
            elif sel == 1 and mode == 0:
                level = (level + d) % 3
                dirty = True
            elif sel == 2:
                first = (first + d) % 2
                dirty = True
        elif e in ("a", "press"):
            if sel == 0:
                mode ^= 1
                dirty = True
            elif sel == 1 and mode == 0:
                level = (level + 1) % 3
                dirty = True
            elif sel == 2:
                first ^= 1
                dirty = True
            elif has_saved and sel == 3:
                return ("resume",)
            else:
                return ("new", mode, level, first)

        time.sleep_ms(15)


def _draw_board(ctx, board, turn, cursor, moves, show_guide, last_move, status_text, mode, human_color, show_cursor=True):
    s = ctx.screen
    s.clear()

    bc, wc = _count_discs(board)
    _draw_mini_disc(s, 6, 6, BLACK)
    b_txt = "%2d" % bc
    s.text(b_txt, 20, 4, s.GREEN if turn == BLACK else s.WHITE, 1)
    if turn == BLACK:
        s.rect(6, 21, 32, 2, s.GREEN, True)

    w_txt = "%2d" % wc
    s.text(w_txt, 220 - s.text_width(w_txt, 1), 4, s.GREEN if turn == WHITE else s.WHITE, 1)
    _draw_mini_disc(s, 222, 6, WHITE)
    if turn == WHITE:
        s.rect(202, 21, 32, 2, s.GREEN, True)

    if mode == 0:
        if turn == human_color:
            t_label = "あなたの番"
            t_col = s.GREEN
        else:
            t_label = "CPUの番"
            t_col = s.rgb(240, 200, 90)
    else:
        t_label = "黒の番" if turn == BLACK else "白の番"
        t_col = s.GREEN
    s.text(t_label, (240 - s.text_width(t_label, 1)) // 2, 4, t_col, 1)
    s.rect(0, 24, 240, 1, s.rgb(50, 56, 66), True)

    bg_green = s.rgb(18, 96, 48)
    grid_col = s.rgb(10, 54, 28)
    guide_col = s.rgb(125, 220, 145)
    black_fill = s.rgb(18, 20, 24)
    black_ring = s.rgb(112, 120, 132)
    white_fill = s.rgb(245, 246, 250)
    white_ring = s.rgb(180, 186, 196)
    last_col = s.rgb(240, 75, 75)

    s.rect(BOARD_X, BOARD_Y, CELL * 8, CELL * 8, bg_green, True)
    for i in range(9):
        s.rect(BOARD_X + i * CELL, BOARD_Y, 1, CELL * 8 + 1, grid_col, True)
        s.rect(BOARD_X, BOARD_Y + i * CELL, CELL * 8 + 1, 1, grid_col, True)

    for sx in (2, 6):
        for sy in (2, 6):
            s.rect(BOARD_X + sx * CELL - 1, BOARD_Y + sy * CELL - 1, 3, 3, grid_col, True)

    for idx in range(64):
        cx = BOARD_X + (idx & 7) * CELL
        cy = BOARD_Y + (idx >> 3) * CELL
        v = board[idx]
        if v == BLACK:
            s.bitmap(18, 18, DISC_FILL, cx + 3, cy + 3, black_fill, 1)
            s.bitmap(18, 18, DISC_RING, cx + 3, cy + 3, black_ring, 1)
        elif v == WHITE:
            s.bitmap(18, 18, DISC_FILL, cx + 3, cy + 3, white_fill, 1)
            s.bitmap(18, 18, DISC_RING, cx + 3, cy + 3, white_ring, 1)
        elif show_guide and idx in moves:
            s.rect(cx + 9, cy + 9, 6, 6, guide_col, True)

        if idx == last_move and v != EMPTY:
            s.rect(cx + 10, cy + 10, 4, 4, last_col, True)

    if show_cursor:
        cx = BOARD_X + (cursor & 7) * CELL
        cy = BOARD_Y + (cursor >> 3) * CELL
        c_col = s.GREEN if cursor in moves else s.rgb(240, 220, 80)
        s.rect(cx + 1, cy + 1, CELL - 1, CELL - 1, c_col, False)
        s.rect(cx + 2, cy + 2, CELL - 3, CELL - 3, c_col, False)

    if status_text:
        s.text(status_text, (240 - s.text_width(status_text, 1)) // 2, 222, s.WHITE, 1)
    else:
        hint = "A:置く X:ガイド B:メニュー"
        s.text(hint, (240 - s.text_width(hint, 1)) // 2, 222, s.rgb(150, 156, 166), 1)
    s.show()


def _pause_menu(ctx):
    s = ctx.screen
    items = ("再開", "やり直す", "タイトルへ", "終了")
    sel = 0
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            bx, by, bw, bh = 36, 52, 168, 136
            s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
            s.rect(bx, by, bw, bh, s.GREEN, False)
            hdr = "メニュー"
            s.text(hdr, (240 - s.text_width(hdr, 1)) // 2, by + 6, s.GREEN, 1)
            for i, label in enumerate(items):
                ry = by + 28 + i * 25
                is_s = (i == sel)
                bg = s.GREEN if is_s else s.rgb(32, 37, 46)
                fg = s.BLACK if is_s else s.WHITE
                s.rect(bx + 10, ry, bw - 20, 22, bg, True)
                s.text(label, bx + (bw - s.text_width(label, 1)) // 2, ry + 3, fg, 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            return "exit"
        elif e == "b":
            return "resume"
        elif e == "up":
            sel = (sel - 1) % len(items)
            dirty = True
        elif e == "down":
            sel = (sel + 1) % len(items)
            dirty = True
        elif e in ("a", "press"):
            if sel == 0:
                return "resume"
            if sel == 1:
                return "restart"
            if sel == 2:
                return "title"
            return "exit"
        time.sleep_ms(15)


def _result_popup(ctx, board, last_move, mode, human_color):
    s = ctx.screen
    bc, wc = _count_discs(board)
    if bc == wc:
        headline = "引き分け"
        h_col = s.WHITE
    elif mode == 0:
        win_col = BLACK if bc > wc else WHITE
        if win_col == human_color:
            headline = "あなたの勝ち!"
            h_col = s.GREEN
        else:
            headline = "CPUの勝ち"
            h_col = s.RED
    else:
        headline = "黒の勝ち!" if bc > wc else "白の勝ち!"
        h_col = s.GREEN

    score_txt = "黒 %d - %d 白" % (bc, wc)
    items = ("もう1回", "盤面を見る", "タイトルへ")
    sel = 0
    viewing = False
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            if viewing:
                _draw_board(ctx, board, 0, 0, {}, False, last_move, "B/A:結果へ戻る", mode, human_color, show_cursor=False)
            else:
                _draw_board(ctx, board, 0, 0, {}, False, last_move, "", mode, human_color, show_cursor=False)
                bx, by, bw, bh = 26, 46, 188, 148
                s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
                s.rect(bx, by, bw, bh, h_col, False)
                s.rect(bx + 1, by + 1, bw - 2, bh - 2, h_col, False)
                s.text(headline, (240 - s.text_width(headline, 1)) // 2, by + 10, h_col, 1)
                s.text(score_txt, (240 - s.text_width(score_txt, 1)) // 2, by + 32, s.WHITE, 1)
                s.rect(bx + 12, by + 54, bw - 24, 1, s.rgb(55, 62, 72), True)

                for i, label in enumerate(items):
                    ry = by + 62 + i * 26
                    is_s = (i == sel)
                    bg = s.GREEN if is_s else s.rgb(32, 37, 46)
                    fg = s.BLACK if is_s else s.WHITE
                    s.rect(bx + 12, ry, bw - 24, 22, bg, True)
                    s.text(label, bx + (bw - s.text_width(label, 1)) // 2, ry + 3, fg, 1)
                s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            return "exit"
        elif viewing:
            if e in ("a", "b", "press", "x"):
                viewing = False
                dirty = True
        else:
            if e == "b":
                return "title"
            elif e == "up":
                sel = (sel - 1) % len(items)
                dirty = True
            elif e == "down":
                sel = (sel + 1) % len(items)
                dirty = True
            elif e in ("a", "press"):
                if sel == 0:
                    return "restart"
                if sel == 1:
                    viewing = True
                    dirty = True
                else:
                    return "title"
        time.sleep_ms(15)


def _play_game(ctx, mode, level, first, stats, saved=None):
    if saved is not None:
        board = bytearray(saved["board"])
        turn = saved["turn"]
        mode = saved["mode"]
        level = saved["level"]
        first = saved["first"]
        last_move = saved["last_move"]
        cursor = saved["cursor"]
    else:
        board = _new_board()
        turn = BLACK if (mode == 0 or first == 0) else WHITE
        last_move = -1
        cursor = 27
        _clear_saved_game(ctx)

    if mode == 0:
        human_color = BLACK if first == 0 else WHITE
        cpu_color = WHITE if human_color == BLACK else BLACK
    else:
        human_color = 0
        cpu_color = 0

    show_guide = bool(ctx.storage.load("guide", True))
    status_text = ""
    dirty = True

    while True:
        moves = _valid_moves(board, turn)
        if not moves:
            opp = WHITE if turn == BLACK else BLACK
            opp_moves = _valid_moves(board, opp)
            if not opp_moves:
                _clear_saved_game(ctx)
                bc, wc = _count_discs(board)
                if mode == 0:
                    if bc == wc:
                        stats[2] += 1
                    elif (BLACK if bc > wc else WHITE) == human_color:
                        stats[0] += 1
                    else:
                        stats[1] += 1
                    ctx.storage.save("stats", stats)
                ctx.input.clear()
                return _result_popup(ctx, board, last_move, mode, human_color)

            who = "黒" if turn == BLACK else "白"
            pass_msg = who + "は置けないためパス"
            if ctx.power.screen_on():
                _draw_board(ctx, board, turn, cursor, {}, show_guide, last_move, pass_msg, mode, human_color, show_cursor=False)
            wait_start = time.ticks_ms()
            while time.ticks_diff(time.ticks_ms(), wait_start) < 1100:
                ev = ctx.input.poll()
                if ev == "back":
                    return "exit"
                if ev in ("a", "press"):
                    break
                time.sleep_ms(20)
            turn = opp
            _save_game(ctx, board, turn, mode, level, first, last_move, cursor)
            status_text = ""
            dirty = True
            ctx.input.clear()
            continue

        if mode == 0 and turn == cpu_color:
            if ctx.power.screen_on():
                _draw_board(ctx, board, turn, cursor, {}, False, last_move, "CPU思考中...", mode, human_color, show_cursor=False)
            t0 = time.ticks_ms()
            mv = _choose_cpu_move(board, moves, cpu_color, level)
            elapsed = time.ticks_diff(time.ticks_ms(), t0)
            if elapsed < 260:
                time.sleep_ms(260 - elapsed)
            board = _apply_move(board, mv, cpu_color, moves[mv])
            last_move = mv
            cursor = mv
            turn = human_color
            _save_game(ctx, board, turn, mode, level, first, last_move, cursor)
            status_text = ""
            dirty = True
            ctx.input.clear()
            continue

        if dirty and ctx.power.screen_on():
            _draw_board(ctx, board, turn, cursor, moves, show_guide, last_move, status_text, mode, human_color, show_cursor=True)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            return "exit"
        elif e == "b":
            ctx.input.clear()
            act = _pause_menu(ctx)
            ctx.input.clear()
            if act == "resume":
                dirty = True
            else:
                return act
        elif e == "x":
            show_guide = not show_guide
            ctx.storage.save("guide", show_guide)
            status_text = "ガイド: " + ("ON" if show_guide else "OFF")
            dirty = True
        elif e == "left":
            x = ((cursor & 7) - 1) & 7
            cursor = (cursor & 56) | x
            status_text = ""
            dirty = True
        elif e == "right":
            x = ((cursor & 7) + 1) & 7
            cursor = (cursor & 56) | x
            status_text = ""
            dirty = True
        elif e == "up":
            y = ((cursor >> 3) - 1) & 7
            cursor = (y << 3) | (cursor & 7)
            status_text = ""
            dirty = True
        elif e == "down":
            y = ((cursor >> 3) + 1) & 7
            cursor = (y << 3) | (cursor & 7)
            status_text = ""
            dirty = True
        elif e in ("a", "press"):
            if cursor in moves:
                board = _apply_move(board, cursor, turn, moves[cursor])
                last_move = cursor
                turn = WHITE if turn == BLACK else BLACK
                _save_game(ctx, board, turn, mode, level, first, last_move, cursor)
                status_text = ""
                dirty = True
                ctx.input.clear()
            else:
                status_text = "そこには置けません"
                dirty = True

        time.sleep_ms(15)


def run(ctx):
    mode = int(ctx.storage.load("mode", 0))
    if mode not in (0, 1):
        mode = 0
    level = int(ctx.storage.load("level", 1))
    if level not in (0, 1, 2):
        level = 1
    first = int(ctx.storage.load("first", 0))
    if first not in (0, 1):
        first = 0

    raw_stats = ctx.storage.load("stats", [0, 0, 0])
    if isinstance(raw_stats, list) and len(raw_stats) == 3:
        stats = [int(raw_stats[0]), int(raw_stats[1]), int(raw_stats[2])]
    else:
        stats = [0, 0, 0]

    while True:
        saved = _load_saved_game(ctx)
        res = _title_screen(ctx, mode, level, first, stats, saved)
        if res is None:
            return
        if res[0] == "resume":
            play_mode = saved["mode"]
            play_level = saved["level"]
            play_first = saved["first"]
            cur_saved = saved
        else:
            mode, level, first = res[1], res[2], res[3]
            ctx.storage.save("mode", mode)
            ctx.storage.save("level", level)
            ctx.storage.save("first", first)
            play_mode, play_level, play_first = mode, level, first
            cur_saved = None
        ctx.input.clear()

        while True:
            act = _play_game(ctx, play_mode, play_level, play_first, stats, saved=cur_saved)
            cur_saved = None
            if act == "restart":
                continue
            if act == "title":
                break
            return