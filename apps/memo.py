import time

from launcher.keyboard import input_text
from launcher.marquee import Marquee, fit_text

NAME = "メモ"
ICON = "32x32:00000000000000000000000007ffffe007ffffe0060000600600006006000060067ffe60067ffe60060000600600006006000060067ffe60067ffe60060000600600006006000060067ffe60067ffe60060000600600006006000060067fc060067fc060060000600600006007ffffe007ffffe0000000000000000000000000"

MAX_NOTES = 30
MAX_LEN = 120


def _now_str(ctx):
    t = ctx.time.now()
    if t is None:
        return ""
    return "%02d/%02d %02d:%02d" % (t[1], t[2], t[3], t[4])


def _wrap_text(s, text, max_w):
    lines = []
    cur = ""
    w = 0
    for ch in text:
        cw = s.text_width(ch, 1)
        if cur and w + cw > max_w:
            lines.append(cur)
            cur = ch
            w = cw
        else:
            cur += ch
            w += cw
    if cur or not lines:
        lines.append(cur)
    return lines


def _draw_list(s, notes, cursor, mq=None):
    s.clear()
    if mq is not None:
        mq.begin(("memo_list", cursor, len(notes)))
    s.text("メモ", 10, 8, s.GREEN, 1)
    cnt = "%d件" % len(notes)
    s.text(cnt, 230 - s.text_width(cnt, 1), 8, s.rgb(160, 160, 160), 1)
    s.rect(0, 28, 240, 1, s.rgb(50, 50, 50), True)

    if not notes:
        m1 = "メモがありません"
        m2 = "Xボタンで新規作成"
        s.text(m1, (240 - s.text_width(m1, 1)) // 2, 88, s.WHITE, 1)
        s.text(m2, (240 - s.text_width(m2, 1)) // 2, 112, s.rgb(160, 160, 160), 1)
    else:
        per_page = 5
        top = (cursor // per_page) * per_page
        for idx in range(top, min(top + per_page, len(notes))):
            item = notes[idx]
            y = 36 + (idx - top) * 30
            sel = (idx == cursor)
            if sel:
                s.rect(6, y - 3, 228, 24, s.rgb(35, 55, 40), True)
            col = s.GREEN if sel else s.WHITE
            dt = item.get("at", "")[:5]
            dt_w = s.text_width(dt, 1) if dt else 0
            max_w = 212 - dt_w
            raw_txt = item.get("text", "")
            title = mq.text(s, raw_txt, max_w) if (sel and mq is not None) else fit_text(s, raw_txt, max_w)
            s.text(title, 10, y, col, 1)
            if dt:
                s.text(dt, 230 - dt_w, y, s.rgb(140, 140, 140) if not sel else col, 1)

    h1 = "上下:選択 A:開く X:新規"
    h2 = "B / Y長押:ホームへ戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)
    s.show()


def _view_note(ctx, notes, idx):
    s = ctx.screen
    scroll = 0
    confirm_del = False
    dirty = True

    while True:
        item = notes[idx]
        lines = _wrap_text(s, item.get("text", ""), 220)
        max_lines = 7
        max_scroll = max(0, len(lines) - max_lines)
        if scroll > max_scroll:
            scroll = max_scroll

        if dirty and ctx.power.screen_on():
            s.clear()
            hdr = "メモ %d/%d" % (idx + 1, len(notes))
            s.text(hdr, 10, 8, s.GREEN, 1)
            dt = item.get("at", "")
            if dt:
                s.text(dt, 230 - s.text_width(dt, 1), 8, s.rgb(160, 160, 160), 1)
            s.rect(0, 28, 240, 1, s.rgb(50, 50, 50), True)

            for i in range(min(max_lines, len(lines) - scroll)):
                s.text(lines[scroll + i], 10, 36 + i * 22, s.WHITE, 1)

            if confirm_del:
                s.rect(18, 86, 204, 68, s.rgb(30, 30, 36), True)
                s.rect(18, 86, 204, 68, s.RED, False)
                q = "このメモを削除しますか?"
                op = "A:削除  B:キャンセル"
                s.text(q, (240 - s.text_width(q, 1)) // 2, 98, s.WHITE, 1)
                s.text(op, (240 - s.text_width(op, 1)) // 2, 126, s.RED, 1)
            else:
                h1 = "A:編集 X:削除 上下:移動"
                h2 = "B:一覧へ Y長押:ホーム"
                s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
                s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "back":
            return "home"
        if confirm_del:
            if e in ("a", "press"):
                notes.pop(idx)
                ctx.storage.save("notes", notes)
                return "list"
            elif e in ("b", "x", "y"):
                confirm_del = False
                dirty = True
            time.sleep_ms(15)
            continue

        if e == "b":
            return "list"
        elif e == "up" and scroll > 0:
            scroll -= 1
            dirty = True
        elif e == "down" and scroll < max_scroll:
            scroll += 1
            dirty = True
        elif e in ("a", "press"):
            ctx.input.clear()
            edited = input_text(ctx, title="メモ編集", initial=item.get("text", ""), max_len=MAX_LEN, allow_jp=True)
            ctx.input.clear()
            if edited is not None and edited.strip():
                notes[idx] = {"text": edited, "at": _now_str(ctx)}
                ctx.storage.save("notes", notes)
            dirty = True
        elif e == "x":
            confirm_del = True
            dirty = True

        time.sleep_ms(15)


def run(ctx):
    notes = ctx.storage.load("notes", [])
    if not isinstance(notes, list):
        notes = []
    cursor = 0
    mq = Marquee()
    dirty = True

    while True:
        if notes and cursor >= len(notes):
            cursor = len(notes) - 1
        elif not notes:
            cursor = 0

        if dirty and ctx.power.screen_on():
            _draw_list(ctx.screen, notes, cursor, mq=mq)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e in ("back", "b"):
            return
        elif e == "up" and notes:
            cursor = (cursor - 1) % len(notes)
            dirty = True
        elif e == "down" and notes:
            cursor = (cursor + 1) % len(notes)
            dirty = True
        elif e == "x":
            if len(notes) < MAX_NOTES:
                ctx.input.clear()
                txt = input_text(ctx, title="新規メモ", initial="", max_len=MAX_LEN, allow_jp=True)
                ctx.input.clear()
                if txt is not None and txt.strip():
                    notes.insert(0, {"text": txt, "at": _now_str(ctx)})
                    ctx.storage.save("notes", notes)
                    cursor = 0
            mq.reset()
            dirty = True
        elif e in ("a", "press") and notes:
            ctx.input.clear()
            res = _view_note(ctx, notes, cursor)
            ctx.input.clear()
            if res == "home":
                return
            mq.reset()
            dirty = True

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)