import gc
import os
import time

from launcher.keyboard import input_text

MAX_EDIT_BYTES = 12288


def _is_dir(path):
    try:
        return (os.stat(path)[0] & 0x4000) != 0
    except OSError:
        return False


def _join(base, name):
    if base == "/":
        return "/" + name
    return base + "/" + name


def _parent(path):
    if path == "/" or "/" not in path:
        return "/"
    p = path.rsplit("/", 1)[0]
    return p if p else "/"


def _fmt_size(path):
    try:
        sz = os.stat(path)[6]
        if sz < 1024:
            return "%dB" % sz
        return "%.1fK" % (sz / 1024.0)
    except OSError:
        return ""


def _list_entries(cwd):
    dirs = []
    files = []
    try:
        names = sorted(os.listdir(cwd))
    except OSError:
        names = []
    for name in names:
        full = _join(cwd, name)
        if _is_dir(full):
            dirs.append((name, True, ""))
        else:
            files.append((name, False, _fmt_size(full)))
    entries = []
    if cwd != "/":
        entries.append(("..", True, ""))
    entries.extend(dirs)
    entries.extend(files)
    return entries


def _confirm_warning(ctx):
    s = ctx.screen
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            s.text("警告: ファイル書き換え", 10, 10, s.RED, 1)
            s.rect(0, 30, 240, 1, s.rgb(80, 40, 40), True)

            lines = (
                "全ファイルの書き換えを",
                "許可します。",
                "",
                "システムファイルを破損すると",
                "再構築が必要になります。",
            )
            for i, line in enumerate(lines):
                if line:
                    s.text(line, 12, 46 + i * 22, s.WHITE, 1)

            h1 = "A:同意して開く"
            h2 = "B / Y長押:中止して戻る"
            s.text(h1, (240 - s.text_width(h1, 1)) // 2, 198, s.GREEN, 1)
            s.text(h2, (240 - s.text_width(h2, 1)) // 2, 216, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e in ("back", "b"):
            return False
        elif e in ("a", "press"):
            return True
        time.sleep_ms(15)


def _line_menu(ctx):
    s = ctx.screen
    opts = ("下に行を挿入", "この行を削除", "ファイルを削除", "キャンセル")
    sel = 0
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            s.text("編集メニュー", 10, 8, s.GREEN, 1)
            s.rect(0, 28, 240, 1, s.rgb(50, 50, 50), True)
            for i, label in enumerate(opts):
                y = 44 + i * 32
                if i == sel:
                    s.rect(12, y - 4, 216, 24, s.rgb(35, 55, 40), True)
                col = s.RED if i == 2 else (s.GREEN if i == sel else s.WHITE)
                s.text(label, 20, y, col, 1)
            h1 = "上下:選択 A:決定 B:戻る"
            s.text(h1, (240 - s.text_width(h1, 1)) // 2, 214, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e in ("back", "b"):
            return None
        elif e == "up":
            sel = (sel - 1) % len(opts)
            dirty = True
        elif e == "down":
            sel = (sel + 1) % len(opts)
            dirty = True
        elif e in ("a", "press"):
            return sel if sel < 3 else None
        time.sleep_ms(15)


def _confirm_exit_unsaved(ctx):
    s = ctx.screen
    opts = ("保存して戻る", "保存せず戻る", "編集を続ける")
    sel = 0
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            s.text("未保存の変更があります", 10, 8, s.RED, 1)
            s.rect(0, 28, 240, 1, s.rgb(50, 50, 50), True)
            for i, label in enumerate(opts):
                y = 50 + i * 34
                if i == sel:
                    s.rect(12, y - 4, 216, 26, s.rgb(35, 55, 40), True)
                s.text(label, 20, y, s.GREEN if i == sel else s.WHITE, 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e in ("back", "b"):
            return 2
        elif e == "up":
            sel = (sel - 1) % len(opts)
            dirty = True
        elif e == "down":
            sel = (sel + 1) % len(opts)
            dirty = True
        elif e in ("a", "press"):
            return sel
        time.sleep_ms(15)


def _save_file(filepath, lines):
    tmp = filepath + ".tmp"
    with open(tmp, "w") as f:
        f.write("\n".join(lines))
    os.rename(tmp, filepath)


def _edit_file(ctx, filepath):
    try:
        st = os.stat(filepath)
        if st[6] > MAX_EDIT_BYTES:
            return "12KB超のため編集不可"
        with open(filepath, "r") as f:
            raw = f.read()
    except Exception:
        return "読込不可(バイナリ等)"

    lines = raw.split("\n")
    raw = None
    gc.collect()

    s = ctx.screen
    cur = 0
    top = 0
    h_off = 0
    modified = False
    msg = ""
    dirty = True
    fname = filepath.rsplit("/", 1)[-1]

    while True:
        if cur < top:
            top = cur
        elif cur >= top + 6:
            top = cur - 5

        if dirty and ctx.power.screen_on():
            s.clear()
            title = ("*" if modified else "") + fname[:18]
            s.text(title, 8, 6, s.GREEN, 1)
            pos_str = "%d/%d" % (cur + 1, len(lines))
            s.text(pos_str, 232 - s.text_width(pos_str, 1), 6, s.rgb(160, 160, 160), 1)
            s.rect(0, 26, 240, 1, s.rgb(50, 50, 50), True)

            for idx in range(top, min(top + 6, len(lines))):
                y = 32 + (idx - top) * 24
                sel = (idx == cur)
                if sel:
                    s.rect(4, y - 2, 232, 21, s.rgb(35, 55, 40), True)
                prefix = "%2d:" % (idx + 1)
                s.text(prefix, 6, y, s.GREEN if sel else s.rgb(130, 130, 130), 1)
                body = lines[idx][h_off:]
                disp = ""
                w = 0
                for ch in body:
                    cw = s.text_width(ch, 1)
                    if w + cw > 196:
                        break
                    disp += ch
                    w += cw
                s.text(disp, 34, y, s.WHITE, 1)

            if msg:
                s.text(msg, (240 - s.text_width(msg, 1)) // 2, 180, s.GREEN, 1)

            h1 = "A:行編集 X:行/削除 Y:保存"
            h2 = "上下:行 左右:横移動 B:戻る"
            s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
            s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "up":
            cur = (cur - 1) % len(lines)
            h_off = 0
            msg = ""
            dirty = True
        elif e == "down":
            cur = (cur + 1) % len(lines)
            h_off = 0
            msg = ""
            dirty = True
        elif e == "right":
            if h_off < len(lines[cur]):
                h_off += 6
                dirty = True
        elif e == "left":
            if h_off > 0:
                h_off = max(0, h_off - 6)
                dirty = True
        elif e in ("a", "press"):
            ctx.input.clear()
            edited = input_text(ctx, title="L%d:%s" % (cur + 1, fname[:12]), initial=lines[cur], max_len=160, allow_jp=True)
            ctx.input.clear()
            if edited is not None and edited != lines[cur]:
                lines[cur] = edited
                modified = True
                msg = ""
            dirty = True
        elif e == "x":
            ctx.input.clear()
            act = _line_menu(ctx)
            ctx.input.clear()
            if act == 0:
                lines.insert(cur + 1, "")
                cur += 1
                modified = True
                msg = "行を追加しました"
            elif act == 1:
                if len(lines) > 1:
                    lines.pop(cur)
                    if cur >= len(lines):
                        cur = len(lines) - 1
                else:
                    lines[0] = ""
                modified = True
                msg = "行を削除しました"
            elif act == 2:
                try:
                    os.remove(filepath)
                    return "削除: " + fname[:14]
                except OSError:
                    msg = "削除に失敗しました"
            dirty = True
        elif e == "y":
            try:
                _save_file(filepath, lines)
                modified = False
                msg = "保存しました"
            except Exception:
                msg = "保存に失敗しました"
            dirty = True
        elif e in ("b", "back"):
            if not modified:
                return ""
            ctx.input.clear()
            choice = _confirm_exit_unsaved(ctx)
            ctx.input.clear()
            if choice == 0:
                try:
                    _save_file(filepath, lines)
                    return "保存: " + fname[:14]
                except Exception:
                    msg = "保存に失敗しました"
                    dirty = True
            elif choice == 1:
                return ""
            else:
                dirty = True

        time.sleep_ms(15)


def run(ctx):
    ctx.input.clear()
    if not _confirm_warning(ctx):
        return ""

    s = ctx.screen
    cwd = "/"
    entries = _list_entries(cwd)
    cursor = 0
    top = 0
    msg = ""
    dirty = True

    while True:
        if entries:
            if cursor >= len(entries):
                cursor = len(entries) - 1
            if cursor < top:
                top = cursor
            elif cursor >= top + 5:
                top = cursor - 4
        else:
            cursor = 0
            top = 0

        if dirty and ctx.power.screen_on():
            s.clear()
            path_disp = cwd if len(cwd) <= 24 else "..." + cwd[-21:]
            s.text(path_disp, 8, 8, s.GREEN, 1)
            s.rect(0, 28, 240, 1, s.rgb(50, 50, 50), True)

            if not entries:
                s.text("空のフォルダ", 72, 96, s.rgb(150, 150, 150), 1)
            else:
                for idx in range(top, min(top + 5, len(entries))):
                    name, is_dir, sz = entries[idx]
                    y = 36 + (idx - top) * 28
                    sel = (idx == cursor)
                    if sel:
                        s.rect(6, y - 3, 228, 22, s.rgb(35, 55, 40), True)
                    col = s.GREEN if sel else s.WHITE
                    label = ("[D] " + name[:17]) if is_dir else name[:18]
                    s.text(label, 10, y, col, 1)
                    if sz:
                        s.text(sz, 230 - s.text_width(sz, 1), y, col, 1)

            if msg:
                s.text(msg, (240 - s.text_width(msg, 1)) // 2, 180, s.GREEN, 1)

            h1 = "A:開く X:新規ファイル"
            h2 = "B:上へ/戻る Y長押:終了"
            s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
            s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "back":
            return ""
        elif e == "b":
            if cwd == "/":
                return ""
            cwd = _parent(cwd)
            entries = _list_entries(cwd)
            cursor = 0
            top = 0
            msg = ""
            dirty = True
        elif e == "up" and entries:
            cursor = (cursor - 1) % len(entries)
            msg = ""
            dirty = True
        elif e == "down" and entries:
            cursor = (cursor + 1) % len(entries)
            msg = ""
            dirty = True
        elif e == "x":
            ctx.input.clear()
            new_name = input_text(ctx, title="新規ファイル名", initial="", max_len=32, allow_jp=False)
            ctx.input.clear()
            if new_name and "/" not in new_name:
                target = _join(cwd, new_name)
                try:
                    with open(target, "w") as f:
                        f.write("")
                    res = _edit_file(ctx, target)
                    entries = _list_entries(cwd)
                    msg = res if res else "作成: " + new_name[:14]
                except OSError:
                    msg = "作成に失敗しました"
            dirty = True
        elif e in ("a", "press") and entries:
            name, is_dir, _ = entries[cursor]
            if name == "..":
                cwd = _parent(cwd)
                entries = _list_entries(cwd)
                cursor = 0
                top = 0
                msg = ""
            elif is_dir:
                cwd = _join(cwd, name)
                entries = _list_entries(cwd)
                cursor = 0
                top = 0
                msg = ""
            else:
                target = _join(cwd, name)
                ctx.input.clear()
                res = _edit_file(ctx, target)
                ctx.input.clear()
                entries = _list_entries(cwd)
                msg = res
            dirty = True

        time.sleep_ms(15)