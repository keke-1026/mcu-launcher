import time
from launcher.ctx import ICON_BACKSPACE_HEX

NAME = "電卓"
ICON = "32x32:000000000000000003ffffc003ffffc007ffffe007ffffe0070000e0070000e0070000e0070000e0070000e0070000e007ffffe007ffffe007739ce007739ce0070000e0070000e007739ce007739ce0070000e0070000e007739ce007739ce0070000e0070000e007739ce007739ce007ffffe007ffffe003ffffc003ffffc0"

KEYS = (
    ("7", "8", "9", "del", "C"),
    ("4", "5", "6", "*", "/"),
    ("1", "2", "3", "+", "-"),
    ("0", ".", "+/-", "%", "="),
)


def _fmt_num(val):
    if val != val or val == float("inf") or val == float("-inf"):
        return "Error"
    if abs(val) < 1e-12:
        return "0"
    r = round(val, 10)
    if r == int(r) and abs(r) < 1e12:
        return str(int(r))
    s = "%.10f" % r
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    if len(s) > 13:
        s = "%.6g" % r
    return s


def _calc(a, b, op):
    if op == "+":
        return a + b
    if op == "-":
        return a - b
    if op == "*":
        return a * b
    if op == "/":
        if b == 0:
            return None
        return a / b
    return b


def _save_draft(ctx, cur, acc, op, fresh, kx, ky):
    if ctx.storage is None:
        return
    if cur == "Error":
        ctx.storage.save("draft", {"cur": "0", "acc": None, "op": None, "fresh": True, "kx": kx, "ky": ky})
    else:
        ctx.storage.save("draft", {"cur": cur, "acc": acc, "op": op, "fresh": fresh, "kx": kx, "ky": ky})


def _load_draft(ctx):
    if ctx.storage is None:
        return "0", None, None, True, 1, 1
    d = ctx.storage.load("draft", None)
    if not isinstance(d, dict):
        return "0", None, None, True, 1, 1
    cur = d.get("cur", "0")
    if not isinstance(cur, str) or not cur or cur == "Error":
        cur = "0"
    acc = d.get("acc", None)
    if not isinstance(acc, (int, float)):
        acc = None
    op = d.get("op", None)
    if op not in ("+", "-", "*", "/"):
        op = None
        acc = None
    fresh = bool(d.get("fresh", True))
    kx = d.get("kx", 1)
    ky = d.get("ky", 1)
    if not isinstance(kx, int) or kx < 0 or kx >= 5:
        kx = 1
    if not isinstance(ky, int) or ky < 0 or ky >= 4:
        ky = 1
    return cur, acc, op, fresh, kx, ky


def _draw(s, expr, cur, kx, ky):
    s.clear()

    s.rect(6, 6, 228, 56, s.rgb(24, 28, 34), True)
    s.rect(6, 6, 228, 56, s.rgb(70, 75, 85), False)

    if expr:
        ex_disp = expr[-26:]
        s.text(ex_disp, 228 - s.text_width(ex_disp, 1), 11, s.rgb(160, 160, 160), 1)

    disp = cur[-13:]
    col_val = s.RED if cur == "Error" else s.WHITE
    s.text(disp, 228 - s.text_width(disp, 2), 28, col_val, 2)

    kw, kh = 43, 32
    gx, gy = 3, 2
    x0 = (240 - (kw * 5 + gx * 4)) // 2
    y0 = 68

    for r in range(4):
        for c in range(5):
            x = x0 + c * (kw + gx)
            y = y0 + r * (kh + gy)
            sel = (c == kx and r == ky)
            key = KEYS[r][c]

            if sel:
                bg = s.GREEN
                fg = s.BLACK
            elif key == "=":
                bg = s.rgb(32, 68, 44)
                fg = s.GREEN
            elif key in ("+", "-", "*", "/", "%", "C", "del"):
                bg = s.rgb(42, 46, 56)
                fg = s.WHITE
            else:
                bg = s.rgb(30, 34, 42)
                fg = s.WHITE

            s.rect(x, y, kw, kh, bg, True)
            s.rect(x, y, kw, kh, s.WHITE if sel else s.rgb(65, 70, 80), False)

            if key == "del":
                s.bitmap(32, 32, ICON_BACKSPACE_HEX, x + (kw - 32) // 2, y, fg, 1)
            else:
                tw = s.text_width(key, 1)
                s.text(key, x + (kw - tw) // 2, y + 8, fg, 1)

    hint = "A:入力 B:削除 X:C Y長押:戻る"
    s.text(hint, (240 - s.text_width(hint, 1)) // 2, 218, s.rgb(150, 150, 150), 1)
    s.show()


def run(ctx):
    s = ctx.screen
    cur, acc, op, fresh, kx, ky = _load_draft(ctx)
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            expr = ""
            if acc is not None and op is not None:
                expr = _fmt_num(acc) + " " + op
            _draw(s, expr, cur, kx, ky)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            _save_draft(ctx, cur, acc, op, fresh, kx, ky)
            return
        elif e == "right":
            kx = (kx + 1) % 5
            dirty = True
        elif e == "left":
            kx = (kx - 1) % 5
            dirty = True
        elif e == "down":
            ky = (ky + 1) % 4
            dirty = True
        elif e == "up":
            ky = (ky - 1) % 4
            dirty = True
        elif e == "x":
            cur = "0"
            acc = None
            op = None
            fresh = True
            _save_draft(ctx, cur, acc, op, fresh, kx, ky)
            dirty = True
        elif e == "b":
            if cur == "Error" or fresh:
                cur = "0"
                fresh = True
            elif len(cur) > 1 and not (len(cur) == 2 and cur.startswith("-")):
                cur = cur[:-1]
            else:
                cur = "0"
                fresh = True
            _save_draft(ctx, cur, acc, op, fresh, kx, ky)
            dirty = True
        elif e in ("a", "press"):
            key = KEYS[ky][kx]
            if key == "C":
                cur = "0"
                acc = None
                op = None
                fresh = True
            elif key == "del":
                if cur == "Error" or fresh:
                    cur = "0"
                    fresh = True
                elif len(cur) > 1 and not (len(cur) == 2 and cur.startswith("-")):
                    cur = cur[:-1]
                else:
                    cur = "0"
                    fresh = True
            elif key in "0123456789":
                if cur == "Error" or fresh:
                    cur = key
                    fresh = False
                elif len(cur) < 12:
                    cur = key if cur == "0" else cur + key
            elif key == ".":
                if cur == "Error" or fresh:
                    cur = "0."
                    fresh = False
                elif "." not in cur and len(cur) < 12:
                    cur += "."
            elif key == "+/-":
                if cur != "Error" and cur != "0":
                    cur = cur[1:] if cur.startswith("-") else "-" + cur
            elif key == "%":
                if cur != "Error":
                    try:
                        val = float(cur) / 100.0
                        cur = _fmt_num(val)
                        fresh = True
                    except Exception:
                        cur = "Error"
                        fresh = True
            elif key in ("+", "-", "*", "/"):
                if cur != "Error":
                    val = float(cur)
                    if acc is not None and op is not None and not fresh:
                        res = _calc(acc, val, op)
                        if res is None:
                            cur = "Error"
                            acc = None
                            op = None
                            fresh = True
                            _save_draft(ctx, cur, acc, op, fresh, kx, ky)
                            dirty = True
                            continue
                        acc = res
                        cur = _fmt_num(acc)
                    else:
                        acc = val
                    op = key
                    fresh = True
            elif key == "=":
                if cur != "Error" and acc is not None and op is not None:
                    res = _calc(acc, float(cur), op)
                    if res is None:
                        cur = "Error"
                    else:
                        cur = _fmt_num(res)
                    acc = None
                    op = None
                    fresh = True
            _save_draft(ctx, cur, acc, op, fresh, kx, ky)
            dirty = True

        time.sleep_ms(15)