import time

from launcher import qrcode
from launcher.keyboard import input_text
from launcher.marquee import Marquee, fit_text
from launcher.storage import Storage

NAME = "QRコード"
ICON = "32x32:00000000000000003ff30ffc3ff30ffc3030cc0c3030cc0c3333cccc3333cccc30330c0c30330c0c3ff0cffc3ff0cffc00033000000330003333ccf03333ccf00cccf30c0cccf30c00033cf000033cf03ff0cf0c3ff0cf0c3033c3cc3033c3cc33333c3033333c303030ccfc3030ccfc3ff333cc3ff333cc0000000000000000"

MAX_ITEMS = 20
MAX_DATA_LEN = 64
MAX_TITLE_LEN = 16


def _fit_text(s, text, max_w):
    return fit_text(s, text, max_w)


def _draw_fitted_center(s, raw, x0, y, max_w, col, mq=None):
    if s.text_width(raw, 1) <= max_w:
        s.text(raw, x0 + (max_w - s.text_width(raw, 1)) // 2, y, col, 1)
    else:
        disp = mq.text(s, raw, max_w) if mq is not None else _fit_text(s, raw, max_w)
        s.text(disp, x0, y, col, 1)


def _qr_escape(text):
    out = []
    for ch in text:
        if ch in "\\;,:\"":
            out.append("\\" + ch)
        else:
            out.append(ch)
    return "".join(out)


def _build_wifi_qr(ssid, password):
    es = _qr_escape(ssid)
    if password:
        ep = _qr_escape(password)
        return "WIFI:T:WPA;S:%s;P:%s;;" % (es, ep)
    return "WIFI:T:nopass;S:%s;;" % es


def _auto_title(kind, data, ssid=""):
    if kind == "wifi":
        return ("WiFi:" + ssid)[:MAX_TITLE_LEN] if ssid else "WiFi"
    if kind == "url":
        t = data
        if t.startswith("https://"):
            t = t[8:]
        elif t.startswith("http://"):
            t = t[7:]
        return (t.strip() or "URL")[:MAX_TITLE_LEN]
    return (data.strip() or "メモ")[:MAX_TITLE_LEN]


def _load_items(storage):
    raw = storage.load("items", [])
    if not isinstance(raw, list):
        return []
    out = []
    for it in raw:
        if isinstance(it, dict):
            title = it.get("title")
            data = it.get("data")
            kind = it.get("kind", "text")
            if isinstance(data, str) and data:
                if not isinstance(title, str) or not title.strip():
                    title = _auto_title(kind, data)
                if kind not in ("text", "url", "wifi"):
                    kind = "text"
                out.append({"title": title[:MAX_TITLE_LEN], "data": data, "kind": kind})
        if len(out) >= MAX_ITEMS:
            break
    return out


def _save_items(storage, items):
    storage.save("items", items[:MAX_ITEMS])


def _kind_tag(kind):
    if kind == "url":
        return "URL"
    if kind == "wifi":
        return "WiFi"
    return "TEXT"


def _confirm_delete(ctx, title):
    s = ctx.screen
    sel = 1
    mq = Marquee()
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            mq.begin(("qr_del", sel))
            bx, by, bw, bh = 18, 66, 204, 108
            s.rect(bx, by, bw, bh, s.rgb(20, 24, 30), True)
            s.rect(bx, by, bw, bh, s.RED, False)
            m1 = "このQRを削除しますか?"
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


def _select_create_kind(ctx):
    s = ctx.screen
    opts = (
        ("テキスト / メモ", "text"),
        ("URL (https://)", "url"),
        ("現在のWi-Fiを共有", "cur_wifi"),
        ("Wi-Fiを手入力", "wifi"),
    )
    sel = 0
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            s.text("QRを新規作成", 10, 8, s.GREEN, 1)
            s.rect(0, 28, 240, 1, s.rgb(50, 55, 65), True)
            for i, (label, _) in enumerate(opts):
                y = 44 + i * 36
                active = (i == sel)
                bg = s.rgb(26, 42, 34) if active else s.rgb(22, 26, 32)
                bd = s.GREEN if active else s.rgb(55, 60, 70)
                s.rect(10, y, 220, 28, bg, True)
                s.rect(10, y, 220, 28, bd, False)
                col = s.GREEN if active else s.WHITE
                s.text(label, 20, y + 6, col, 1)
            h1 = "上下:選択 A:決定"
            h2 = "B / Y長押:戻る"
            s.text(h1, (240 - s.text_width(h1, 1)) // 2, 200, s.rgb(150, 150, 150), 1)
            s.text(h2, (240 - s.text_width(h2, 1)) // 2, 218, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e == "back":
            return "exit"
        elif e == "b":
            return None
        elif e == "up":
            sel = (sel - 1) % len(opts)
            dirty = True
        elif e == "down":
            sel = (sel + 1) % len(opts)
            dirty = True
        elif e in ("a", "press"):
            return opts[sel][1]
        time.sleep_ms(15)


def _create_item(ctx, kind):
    if kind == "text":
        ctx.input.clear()
        val = input_text(ctx, title="テキスト入力", initial="", max_len=MAX_DATA_LEN, allow_jp=True)
        ctx.input.clear()
        if not val or not val.strip():
            return None, ""
        data = val.strip()
        return {"title": _auto_title("text", data), "data": data, "kind": "text"}, ""

    if kind == "url":
        ctx.input.clear()
        val = input_text(ctx, title="URL入力", initial="https://", max_len=MAX_DATA_LEN, allow_jp=True)
        ctx.input.clear()
        if not val or not val.strip() or val.strip() == "https://":
            return None, ""
        data = val.strip()
        return {"title": _auto_title("url", data), "data": data, "kind": "url"}, ""

    if kind == "cur_wifi":
        st = Storage("settings")
        ssid = st.load("wifi_ssid", None)
        pw = st.load("wifi_password", "")
        if not ssid:
            ssid = ctx.net.current_ssid()
            pw = ""
        if not ssid:
            return None, "Wi-Fi設定がありません"
        data = _build_wifi_qr(ssid, pw or "")
        return {"title": _auto_title("wifi", data, ssid), "data": data, "kind": "wifi"}, ""

    if kind == "wifi":
        ctx.input.clear()
        ssid = input_text(ctx, title="Wi-Fi SSID", initial="", max_len=32, allow_jp=False)
        ctx.input.clear()
        if not ssid or not ssid.strip():
            return None, ""
        ssid = ssid.strip()
        pw = input_text(ctx, title="パスワード(空でなし)", initial="", max_len=32, allow_jp=False)
        ctx.input.clear()
        if pw is None:
            return None, ""
        data = _build_wifi_qr(ssid, pw)
        return {"title": _auto_title("wifi", data, ssid), "data": data, "kind": "wifi"}, ""

    return None, ""


def _draw_qr_view(ctx, item, err_msg, mq=None):
    s = ctx.screen
    s.clear()
    if mq is not None:
        mq.begin(("qr_view", item["title"], item["data"]))
    _draw_fitted_center(s, item["title"], 8, 4, 224, s.GREEN, mq=mq)

    if err_msg:
        s.rect(20, 44, 200, 128, s.rgb(28, 22, 24), True)
        s.rect(20, 44, 200, 128, s.RED, False)
        t1 = "QR生成エラー"
        t2 = err_msg
        s.text(t1, (240 - s.text_width(t1, 1)) // 2, 82, s.RED, 1)
        s.text(t2, (240 - s.text_width(t2, 1)) // 2, 112, s.WHITE, 1)
    else:
        try:
            qrcode.draw(s, item["data"], 120, 110, max_box=162)
        except Exception:
            s.rect(20, 44, 200, 128, s.rgb(28, 22, 24), True)
            s.rect(20, 44, 200, 128, s.RED, False)
            t1 = "QR生成エラー"
            t2 = "文字数を減らしてください"
            s.text(t1, (240 - s.text_width(t1, 1)) // 2, 82, s.RED, 1)
            s.text(t2, (240 - s.text_width(t2, 1)) // 2, 112, s.WHITE, 1)

    _draw_fitted_center(s, item["data"], 7, 196, 226, s.rgb(180, 185, 195), mq=mq)

    hint = "A:メニュー  B:戻る"
    s.text(hint, (240 - s.text_width(hint, 1)) // 2, 218, s.rgb(145, 150, 160), 1)
    s.show()


def _qr_menu(ctx, is_saved):
    s = ctx.screen
    if is_saved:
        opts = (("タイトル変更", "rename"), ("内容を編集", "edit"), ("このQRを削除", "delete"), ("閉じる", "close"))
    else:
        opts = (("タイトル変更", "rename"), ("内容を編集", "edit"), ("閉じる", "close"))
    sel = 0
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            bh = 34 + len(opts) * 26
            by = (240 - bh) // 2
            bx, bw = 30, 180
            s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
            s.rect(bx, by, bw, bh, s.GREEN, False)
            hdr = "QRメニュー"
            s.text(hdr, (240 - s.text_width(hdr, 1)) // 2, by + 6, s.GREEN, 1)
            for i, (label, act) in enumerate(opts):
                ry = by + 28 + i * 26
                is_s = (i == sel)
                bg = s.GREEN if is_s else s.rgb(32, 37, 46)
                fg = s.BLACK if is_s else (s.RED if act == "delete" else s.WHITE)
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


def _show_qr_screen(ctx, items, item_idx, temp_item=None):
    is_saved = (temp_item is None)
    item = items[item_idx] if is_saved else temp_item
    ctx.power.keep_awake(True)
    mq = Marquee()
    dirty = True
    try:
        while True:
            if dirty and ctx.power.screen_on():
                _draw_qr_view(ctx, item, "", mq=mq)
                dirty = False

            e = ctx.input.poll()
            if e == "wake":
                mq.reset()
                dirty = True
            elif e == "back":
                return "exit", ""
            elif e == "b":
                return "list", ""
            elif e in ("a", "press"):
                ctx.input.clear()
                act = _qr_menu(ctx, is_saved)
                ctx.input.clear()
                if act == "exit":
                    return "exit", ""
                if act == "rename":
                    new_t = input_text(ctx, title="タイトル変更", initial=item["title"], max_len=MAX_TITLE_LEN, allow_jp=True)
                    ctx.input.clear()
                    if new_t is not None and new_t.strip():
                        item["title"] = new_t.strip()
                        if is_saved:
                            _save_items(ctx.storage, items)
                elif act == "edit":
                    if item["kind"] == "wifi":
                        ssid = input_text(ctx, title="Wi-Fi SSID", initial="", max_len=32, allow_jp=False)
                        ctx.input.clear()
                        if ssid is not None and ssid.strip():
                            pw = input_text(ctx, title="パスワード(空でなし)", initial="", max_len=32, allow_jp=False)
                            ctx.input.clear()
                            if pw is not None:
                                item["data"] = _build_wifi_qr(ssid.strip(), pw)
                                if is_saved:
                                    _save_items(ctx.storage, items)
                    else:
                        new_d = input_text(ctx, title="内容を編集", initial=item["data"], max_len=MAX_DATA_LEN, allow_jp=True)
                        ctx.input.clear()
                        if new_d is not None and new_d.strip():
                            item["data"] = new_d.strip()
                            if is_saved:
                                _save_items(ctx.storage, items)
                elif act == "delete" and is_saved:
                    if _confirm_delete(ctx, item["title"]):
                        items.pop(item_idx)
                        _save_items(ctx.storage, items)
                        return "list", "削除しました"
                mq.reset()
                dirty = True

            if ctx.power.screen_on() and mq.tick():
                dirty = True
            time.sleep_ms(15)
    finally:
        ctx.power.keep_awake(False)


def _draw_list(ctx, items, cursor, top, msg, mq=None):
    s = ctx.screen
    s.clear()
    if mq is not None:
        mq.begin(("qr_list", cursor, len(items)))
    s.text("QRメーカー", 10, 6, s.GREEN, 1)
    cnt = "%d/%d" % (len(items), MAX_ITEMS)
    s.text(cnt, 230 - s.text_width(cnt, 1), 6, s.rgb(160, 165, 175), 1)
    s.rect(0, 26, 240, 1, s.rgb(50, 55, 65), True)

    total = len(items) + 1
    visible = 5
    for idx in range(top, min(top + visible, total)):
        y = 34 + (idx - top) * 29
        sel = (idx == cursor)
        if sel:
            s.rect(8, y - 3, 224, 24, s.rgb(26, 42, 34), True)
            s.rect(8, y - 3, 224, 24, s.GREEN, False)
        if idx == 0:
            label = "+ 新しく作る"
            col = s.GREEN if sel else s.WHITE
            s.text(label, 14, y + 1, col, 1)
        else:
            it = items[idx - 1]
            col = s.GREEN if sel else s.WHITE
            tag = _kind_tag(it["kind"])
            tw = s.text_width(tag, 1)
            max_w = 204 - tw
            title = mq.text(s, it["title"], max_w) if (sel and mq is not None) else _fit_text(s, it["title"], max_w)
            s.text(title, 14, y + 1, col, 1)
            tag_col = s.GREEN if sel else s.rgb(130, 140, 155)
            s.text(tag, 226 - tw, y + 1, tag_col, 1)

    if msg:
        s.text(msg, (240 - s.text_width(msg, 1)) // 2, 182, s.GREEN, 1)

    h1 = "上下:選択 A:開く X:削除"
    h2 = "B / Y長押:戻る"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 202, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 219, s.rgb(150, 150, 150), 1)
    s.show()


def run(ctx):
    items = _load_items(ctx.storage)
    cursor = 0
    top = 0
    msg = ""
    mq = Marquee()
    dirty = True

    while True:
        total = len(items) + 1
        if cursor >= total:
            cursor = total - 1
        if cursor < top:
            top = cursor
        elif cursor >= top + 5:
            top = cursor - 4

        if dirty and ctx.power.screen_on():
            _draw_list(ctx, items, cursor, top, msg, mq=mq)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e in ("b", "back"):
            return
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
            if _confirm_delete(ctx, items[idx]["title"]):
                items.pop(idx)
                _save_items(ctx.storage, items)
                msg = "削除しました"
            ctx.input.clear()
            mq.reset()
            dirty = True
        elif e in ("a", "press"):
            msg = ""
            if cursor == 0:
                ctx.input.clear()
                kind = _select_create_kind(ctx)
                ctx.input.clear()
                if kind == "exit":
                    return
                if kind is not None:
                    new_item, err = _create_item(ctx, kind)
                    if err:
                        msg = err
                    elif new_item is not None:
                        if len(items) < MAX_ITEMS:
                            items.insert(0, new_item)
                            _save_items(ctx.storage, items)
                            cursor = 1
                            res, res_msg = _show_qr_screen(ctx, items, 0)
                            if res == "exit":
                                return
                            msg = res_msg
                        else:
                            res, _ = _show_qr_screen(ctx, items, 0, temp_item=new_item)
                            if res == "exit":
                                return
                            msg = "保存上限(20件)のため未保存"
            else:
                ctx.input.clear()
                res, res_msg = _show_qr_screen(ctx, items, cursor - 1)
                ctx.input.clear()
                if res == "exit":
                    return
                msg = res_msg
            mq.reset()
            dirty = True

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)