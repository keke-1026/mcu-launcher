import gc
import os
import sys
import time

try:
    from binascii import unhexlify
except ImportError:
    from ubinascii import unhexlify

try:
    import usocket as socket
except ImportError:
    import socket

try:
    import ussl as ssl
except ImportError:
    import ssl

try:
    import ujson as json
except ImportError:
    import json

from launcher.marquee import Marquee, fit_text
from launcher.storage import Storage

NAME = "ストア"
ICON = "32x32:0000000000000000000000000000000007ffffe00ffffff00ffffff00e718e701c718e381c718e381c618638186186181cf3cf381ffffff80ffffff00f9e79f00e0000700e0000700e0000700e0000700e0000700e0000700e0000700e0000700e0000700ffffff00ffffff007ffffe000000000000000000000000000000000"

APPS_DIR = "/apps"
DEFAULT_STORE_URL = "https://raw.githubusercontent.com/keke-1026/mcu-launcher/main/apps/catalog.json"
HOME_CFG_PATH = "/data/home.json"
INSTALLED_PATH = "/data/store_installed.json"
DEFAULTS_PATH = "/data/store_defaults.json"
CATALOG_TMP_PATH = "/data/_catalog.tmp"
TABS = ("すべて", "ゲーム", "ツール", "管理")


def _ensure_data_dir():
    try:
        os.mkdir("/data")
    except OSError:
        pass


def _load_json(path, default):
    try:
        with open(path, "r") as f:
            return json.load(f)
    except Exception:
        return default


def _save_json(path, data):
    _ensure_data_dir()
    tmp = path + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(data, f)
        try:
            os.remove(path)
        except OSError:
            pass
        os.rename(tmp, path)
    except Exception:
        try:
            with open(path, "w") as f:
                json.dump(data, f)
        except Exception:
            pass


def _input_search(ctx, query):
    gc.collect()
    try:
        from launcher.keyboard import input_text
        return input_text(ctx, title="アプリ検索(空で解除)", initial=query, max_len=16, allow_jp=True)
    finally:
        sys.modules.pop("launcher.keyboard", None)
        gc.collect()


def _get_store_url():
    raw = Storage("settings").load("store_url", DEFAULT_STORE_URL)
    if isinstance(raw, str):
        u = raw.strip()
        if u.startswith("http://") or u.startswith("https://"):
            return u
    return DEFAULT_STORE_URL


def _valid_app_id(app_id):
    if not isinstance(app_id, str) or not app_id or len(app_id) > 32:
        return False
    if app_id.startswith("_"):
        return False
    for ch in app_id:
        o = ord(ch)
        ok = (48 <= o <= 57) or (65 <= o <= 90) or (97 <= o <= 122) or ch == "_"
        if not ok:
            return False
    return True


def _parse_icon(icon):
    if not isinstance(icon, str) or ":" not in icon:
        return None
    head, hex_data = icon.split(":", 1)
    if "x" not in head:
        return None
    try:
        w_s, h_s = head.strip().split("x", 1)
        w, h = int(w_s), int(h_s)
        if w <= 0 or h <= 0 or w > 64 or h > 64:
            return None
        raw = unhexlify(hex_data.strip())
        if len(raw) < ((w + 7) // 8) * h:
            return None
        return (w, h, raw)
    except Exception:
        return None


def _parse_url(url):
    if url.startswith("https://"):
        scheme = "https"
        rest = url[8:]
        default_port = 443
    elif url.startswith("http://"):
        scheme = "http"
        rest = url[7:]
        default_port = 80
    else:
        raise ValueError("URL形式エラー")

    slash = rest.find("/")
    if slash < 0:
        host_port = rest
        path = "/"
    else:
        host_port = rest[:slash]
        path = rest[slash:]

    if ":" in host_port:
        host, port_s = host_port.rsplit(":", 1)
        port = int(port_s)
    else:
        host = host_port
        port = default_port
    return scheme, host, port, path


def _resolve_url(base_url, rel):
    if not isinstance(rel, str) or not rel:
        return ""
    if rel.startswith("http://") or rel.startswith("https://"):
        return rel
    scheme, host, port, path = _parse_url(base_url)
    default_port = 443 if scheme == "https" else 80
    origin = "%s://%s" % (scheme, host) if port == default_port else "%s://%s:%d" % (scheme, host, port)
    if rel.startswith("//"):
        return scheme + ":" + rel
    if rel.startswith("/"):
        return origin + rel
    q = path.find("?")
    if q >= 0:
        path = path[:q]
    slash = path.rfind("/")
    base_dir = path[:slash + 1] if slash >= 0 else "/"
    return origin + base_dir + rel


def _wrap_ssl(sock, host):
    try:
        return ssl.wrap_socket(sock, server_hostname=host)
    except TypeError:
        return ssl.wrap_socket(sock)


def _open_http(url, max_redirects=4):
    cur = url
    for _ in range(max_redirects + 1):
        scheme, host, port, path = _parse_url(cur)
        gc.collect()
        ai = socket.getaddrinfo(host, port, 0, socket.SOCK_STREAM)[0]
        raw_sock = socket.socket(ai[0], ai[1], ai[2])
        try:
            raw_sock.settimeout(12)
            raw_sock.connect(ai[-1])
            s = _wrap_ssl(raw_sock, host) if scheme == "https" else raw_sock
            req = (
                "GET %s HTTP/1.1\r\n"
                "Host: %s\r\n"
                "User-Agent: MCULauncher/1.3\r\n"
                "Accept-Encoding: identity\r\n"
                "Connection: close\r\n\r\n"
            ) % (path, host)
            s.write(req.encode("utf-8"))

            status_line = s.readline()
            if not status_line:
                raise OSError("応答なし")
            parts = status_line.split(None, 2)
            status = int(parts[1]) if len(parts) >= 2 else 0

            headers = {}
            while True:
                line = s.readline()
                if not line or line == b"\r\n" or line == b"\n":
                    break
                colon = line.find(b":")
                if colon > 0:
                    k = line[:colon].decode("ascii", "ignore").strip().lower()
                    v = line[colon + 1:].decode("ascii", "ignore").strip()
                    headers[k] = v

            if status in (301, 302, 303, 307, 308) and "location" in headers:
                nxt = _resolve_url(cur, headers["location"])
                try:
                    s.close()
                except Exception:
                    pass
                cur = nxt
                continue

            if status != 200:
                try:
                    s.close()
                except Exception:
                    pass
                raise OSError("HTTP %d" % status)

            return s, headers
        except Exception:
            try:
                raw_sock.close()
            except Exception:
                pass
            raise
    raise OSError("リダイレクト過多")


def _stream_body(s, headers, on_chunk):
    te = headers.get("transfer-encoding", "").lower()
    if "chunked" in te:
        while True:
            line = s.readline()
            if not line:
                break
            semi = line.find(b";")
            if semi >= 0:
                line = line[:semi]
            sz_s = line.strip()
            if not sz_s:
                continue
            rem = int(sz_s, 16)
            if rem <= 0:
                break
            while rem > 0:
                data = s.read(1024 if rem > 1024 else rem)
                if not data:
                    break
                on_chunk(data)
                rem -= len(data)
            s.readline()
    else:
        cl_s = headers.get("content-length")
        if cl_s is not None:
            try:
                rem = int(cl_s)
            except Exception:
                rem = -1
        else:
            rem = -1

        if rem >= 0:
            while rem > 0:
                data = s.read(1024 if rem > 1024 else rem)
                if not data:
                    break
                on_chunk(data)
                rem -= len(data)
        else:
            while True:
                data = s.read(1024)
                if not data:
                    break
                on_chunk(data)


def _http_get_json(url):
    _ensure_data_dir()
    gc.collect()
    s, headers = _open_http(url)
    total = [0]
    try:
        with open(CATALOG_TMP_PATH, "wb") as f:
            def _write(chunk):
                if total[0] + len(chunk) > 65536:
                    raise OSError("カタログ過大")
                f.write(chunk)
                total[0] += len(chunk)
            _stream_body(s, headers, _write)
    except Exception:
        try:
            os.remove(CATALOG_TMP_PATH)
        except OSError:
            pass
        raise
    finally:
        try:
            s.close()
        except Exception:
            pass
    s = None
    headers = None
    gc.collect()
    try:
        with open(CATALOG_TMP_PATH, "r") as f:
            return json.load(f)
    finally:
        try:
            os.remove(CATALOG_TMP_PATH)
        except OSError:
            pass


def _http_download_file(url, dest_path, on_progress=None):
    tmp_path = dest_path + ".tmp"
    gc.collect()
    s, headers = _open_http(url)
    cl_s = headers.get("content-length")
    try:
        content_len = int(cl_s) if cl_s is not None else 0
    except Exception:
        content_len = 0

    total = [0]
    head = [b""]
    last_cb = [0]
    try:
        with open(tmp_path, "wb") as f:
            def _write(chunk):
                if len(head[0]) < 64:
                    head[0] += chunk[:64 - len(head[0])]
                f.write(chunk)
                total[0] += len(chunk)
                if on_progress is not None:
                    now = time.ticks_ms()
                    if time.ticks_diff(now, last_cb[0]) >= 90 or (content_len > 0 and total[0] >= content_len):
                        last_cb[0] = now
                        on_progress(total[0], content_len)
            _stream_body(s, headers, _write)
    except Exception:
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise
    finally:
        try:
            s.close()
        except Exception:
            pass

    h_low = head[0].lstrip().lower()
    if total[0] < 16 or h_low.startswith(b"<!doctype") or h_low.startswith(b"<html"):
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise OSError("無効なファイル")

    try:
        os.remove(dest_path)
    except OSError:
        pass
    os.rename(tmp_path, dest_path)


def _scan_installed_ids():
    out = set()
    try:
        for fn in os.listdir(APPS_DIR):
            if fn.endswith(".py") and not fn.startswith("_"):
                out.add(fn[:-3])
    except OSError:
        pass
    return out


def _load_locked_apps():
    cfg = _load_json(HOME_CFG_PATH, None)
    if isinstance(cfg, dict) and isinstance(cfg.get("app_locked"), list):
        return set(x for x in cfg["app_locked"] if isinstance(x, str))
    return set(("settings", "store"))


def _add_home_app_lock(app_id):
    cfg = _load_json(HOME_CFG_PATH, None)
    if not isinstance(cfg, dict):
        return
    locked = cfg.get("app_locked")
    if not isinstance(locked, list):
        locked = ["settings", "store"]
        cfg["app_locked"] = locked
    if app_id not in locked:
        locked.append(app_id)
        _save_json(HOME_CFG_PATH, cfg)


def _rmtree_safe(path):
    try:
        st = os.stat(path)
    except OSError:
        return
    if (st[0] & 0x4000) == 0:
        try:
            os.remove(path)
        except OSError:
            pass
        return
    try:
        for name in os.listdir(path):
            _rmtree_safe(path + "/" + name)
        os.rmdir(path)
    except OSError:
        pass


def _delete_app(app_id, remove_data):
    try:
        os.remove("%s/%s.py" % (APPS_DIR, app_id))
    except OSError:
        pass

    inst = _load_json(INSTALLED_PATH, {})
    if isinstance(inst, dict) and app_id in inst:
        inst.pop(app_id, None)
        _save_json(INSTALLED_PATH, inst)

    if remove_data:
        _rmtree_safe("/data/%s.json" % app_id)
        _rmtree_safe("/data/%s" % app_id)


def _fetch_catalog(url):
    raw = _http_get_json(url)
    if not isinstance(raw, dict):
        raise ValueError("JSON形式エラー")
    store_name = raw.get("store_name", "MCU Store")
    if not isinstance(store_name, str) or not store_name.strip():
        store_name = "MCU Store"
    base_url = raw.get("base_url", "")
    if not isinstance(base_url, str) or not (base_url.startswith("http://") or base_url.startswith("https://")):
        base_url = url

    apps = []
    defaults = []
    raw_apps = raw.pop("apps", [])
    raw = None
    gc.collect()
    if isinstance(raw_apps, list):
        while raw_apps:
            it = raw_apps.pop(0)
            if not isinstance(it, dict):
                continue
            aid = it.get("id", "")
            if not _valid_app_id(aid):
                continue
            name = it.get("name", aid)
            if not isinstance(name, str) or not name.strip():
                name = aid
            ver = str(it.get("ver", "1.0.0"))[:10]
            author = str(it.get("author", ""))[:14]
            cat = str(it.get("category", "ツール"))[:8]
            desc = str(it.get("desc", ""))
            sz_raw = it.get("size_kb", 0)
            try:
                size_kb = int(sz_raw)
            except Exception:
                size_kb = 0
            url_rel = it.get("url", "")
            full_url = _resolve_url(base_url, url_rel)
            if not full_url:
                continue
            is_def = bool(it.get("default", False))
            is_lck = bool(it.get("locked", False))
            if is_def:
                defaults.append(aid)
            apps.append({
                "id": aid,
                "name": name.strip()[:24],
                "ver": ver,
                "author": author,
                "category": cat,
                "size_kb": size_kb,
                "desc": desc,
                "url": full_url,
                "icon": _parse_icon(it.get("icon", "")),
                "default": is_def,
                "locked": is_lck,
            })
            it = None
    raw_apps = None
    gc.collect()

    if defaults:
        for req in ("settings", "store"):
            if req not in defaults:
                defaults.append(req)
        _save_json(DEFAULTS_PATH, {"defaults": defaults, "url": url})

    return store_name[:20], apps


def _fit_text(s, text, max_w):
    return fit_text(s, text, max_w)


def _draw_fitted_center(s, raw, x0, y, max_w, col, mq=None):
    if s.text_width(raw, 1) <= max_w:
        s.text(raw, x0 + (max_w - s.text_width(raw, 1)) // 2, y, col, 1)
    else:
        disp = mq.text(s, raw, max_w) if mq is not None else _fit_text(s, raw, max_w)
        s.text(disp, x0, y, col, 1)


def _wrap_lines(s, text, max_w, max_lines=3):
    if not text:
        return []
    out = []
    for para in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if not para:
            continue
        cur = ""
        w = 0
        for ch in para:
            cw = s.text_width(ch, 1)
            if w + cw > max_w and cur:
                out.append(cur)
                if len(out) >= max_lines:
                    return out
                cur = ch
                w = cw
            else:
                cur += ch
                w += cw
        if cur:
            out.append(cur)
            if len(out) >= max_lines:
                return out
    return out


def _app_state(app, files_set, inst_map):
    aid = app["id"]
    if aid not in files_set:
        return "new", ""
    cur_ver = inst_map.get(aid, "")
    if cur_ver and cur_ver != app["ver"]:
        return "update", cur_ver
    return "installed", cur_ver


def _filter_apps(apps, tab, query, files_set, inst_map):
    q = query.strip().lower() if query else ""
    out = []
    for a in apps:
        st, _ = _app_state(a, files_set, inst_map)
        if tab == 1 and a["category"] != "ゲーム":
            continue
        elif tab == 2 and a["category"] not in ("ツール", "システム"):
            continue
        elif tab == 3 and st not in ("installed", "update"):
            continue
        if q:
            hay = (a["name"] + " " + a["id"] + " " + a["category"] + " " + a["desc"]).lower()
            if q not in hay:
                continue
        out.append(a)
    if tab == 3:
        out.sort(key=lambda x: 0 if _app_state(x, files_set, inst_map)[0] == "update" else 1)
    return out


def _draw_search_glyph(s, x, y, col):
    s.rect(x + 2, y, 5, 1, col, True)
    s.rect(x + 2, y + 6, 5, 1, col, True)
    s.rect(x + 1, y + 1, 1, 5, col, True)
    s.rect(x + 7, y + 1, 1, 5, col, True)
    s.rect(x + 7, y + 6, 2, 2, col, True)
    s.rect(x + 9, y + 8, 2, 2, col, True)


def _draw_app_icon_box(s, app, x, y, box_size, col, bg, bd):
    s.rect(x, y, box_size, box_size, bg, True)
    s.rect(x, y, box_size, box_size, bd, False)
    parsed = app["icon"]
    if parsed is not None:
        w, h, raw = parsed
        scale = max(1, min((box_size - 4) // w, (box_size - 4) // h))
        dw, dh = w * scale, h * scale
        ix = x + (box_size - dw) // 2
        iy = y + (box_size - dh) // 2
        s.bitmap(w, h, raw, ix, iy, col, scale)
    else:
        first = app["name"][0]
        s.text(first, x + (box_size - s.text_width(first, 1)) // 2, y + (box_size - 16) // 2, col, 1)


def _draw_status_screen(ctx, title, line1, line2=""):
    if not ctx.power.screen_on():
        return
    s = ctx.screen
    s.clear()
    s.text(title, 10, 8, s.GREEN, 1)
    s.rect(0, 28, 240, 1, s.rgb(50, 56, 68), True)
    t1 = _fit_text(s, line1, 220)
    s.text(t1, (240 - s.text_width(t1, 1)) // 2, 98, s.WHITE, 1)
    if line2:
        t2 = _fit_text(s, line2, 220)
        s.text(t2, (240 - s.text_width(t2, 1)) // 2, 124, s.rgb(160, 166, 178), 1)
    s.show()


def _delete_dialog(ctx, label):
    s = ctx.screen
    opts = (
        ("アプリのみ削除(データ残す)", "app", False),
        ("データも一緒に削除", "all", True),
        ("キャンセル", "cancel", False),
    )
    sel = 2
    mq = Marquee()
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            mq.begin(("del", sel))
            bx, by, bw, bh = 14, 52, 212, 136
            s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
            s.rect(bx, by, bw, bh, s.RED, False)
            _draw_fitted_center(s, label + " を削除", bx + 8, by + 8, bw - 16, s.WHITE, mq=mq)
            s.rect(bx + 8, by + 28, bw - 16, 1, s.rgb(55, 60, 72), True)
            for i, (txt, _, danger) in enumerate(opts):
                ry = by + 36 + i * 30
                is_s = (i == sel)
                if is_s:
                    bg = s.RED if danger else s.GREEN
                    fg = s.BLACK
                else:
                    bg = s.rgb(32, 37, 46)
                    fg = s.RED if danger else s.WHITE
                s.rect(bx + 10, ry, bw - 20, 24, bg, True)
                _draw_fitted_center(s, txt, bx + 13, ry + 4, bw - 26, fg, mq=(mq if is_s else None))
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e in ("b", "back"):
            return "cancel"
        elif e == "up":
            sel = (sel - 1) % len(opts)
            dirty = True
        elif e == "down":
            sel = (sel + 1) % len(opts)
            dirty = True
        elif e in ("a", "press"):
            return opts[sel][1]

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)


def _store_menu(ctx, has_query):
    s = ctx.screen
    opts = []
    if has_query:
        opts.append(("検索を解除", "clear_search"))
    opts.append(("カタログ再読込", "reload"))
    opts.append(("デフォルト復元", "restore"))
    opts.append(("閉じる", "close"))

    sel = 0
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            bh = 36 + len(opts) * 26
            by = (240 - bh) // 2
            bx, bw = 28, 184
            s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
            s.rect(bx, by, bw, bh, s.GREEN, False)
            hdr = "ストアメニュー"
            s.text(hdr, (240 - s.text_width(hdr, 1)) // 2, by + 8, s.GREEN, 1)
            for i, (label, _) in enumerate(opts):
                ry = by + 30 + i * 26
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


def _draw_detail(ctx, app, st, cur_ver, locked, buttons, sel, dl_prog, msg, mq=None):
    s = ctx.screen
    s.clear()
    if mq is not None:
        mq.begin(("dtl", app["id"], sel, st))

    _draw_app_icon_box(s, app, 10, 6, 44, s.GREEN, s.rgb(22, 28, 36), s.rgb(58, 66, 78))

    name_disp = mq.text(s, app["name"], 168) if mq is not None else _fit_text(s, app["name"], 168)
    s.text(name_disp, 62, 6, s.WHITE, 1)

    sub_parts = []
    if app["author"]:
        sub_parts.append(app["author"])
    if app["default"]:
        sub_parts.append("標準")
    if locked:
        sub_parts.append("保護")
    sub_txt = " ・ ".join(sub_parts) if sub_parts else app["id"]
    sub_disp = mq.text(s, sub_txt, 168) if mq is not None else _fit_text(s, sub_txt, 168)
    s.text(sub_disp, 62, 27, s.GREEN, 1)

    s.rect(10, 56, 220, 1, s.rgb(44, 50, 62), True)
    s.rect(84, 62, 1, 28, s.rgb(44, 50, 62), True)
    s.rect(156, 62, 1, 28, s.rgb(44, 50, 62), True)

    v_val = ("v" + app["ver"]) if st != "update" else ("->" + app["ver"])
    sz_val = ("%d KB" % app["size_kb"]) if app["size_kb"] > 0 else "--"
    c_val = app["category"]

    cols = (
        (10, 74, v_val, "バージョン"),
        (85, 71, sz_val, "サイズ"),
        (157, 73, c_val, "カテゴリ"),
    )
    for cx, cw, top_t, bot_t in cols:
        t1 = _fit_text(s, top_t, cw - 4)
        t2 = _fit_text(s, bot_t, cw - 4)
        s.text(t1, cx + (cw - s.text_width(t1, 1)) // 2, 59, s.WHITE, 1)
        s.text(t2, cx + (cw - s.text_width(t2, 1)) // 2, 77, s.rgb(138, 145, 158), 1)

    s.rect(10, 96, 220, 1, s.rgb(44, 50, 62), True)

    by = 102
    bh = 28
    if dl_prog is not None:
        got, tot = dl_prog
        s.rect(10, by, 220, bh, s.rgb(22, 28, 36), True)
        s.rect(10, by, 220, bh, s.GREEN, False)
        if tot > 0:
            pct = min(100, (got * 100) // tot)
            fw = max(4, (216 * pct) // 100)
            s.rect(12, by + 2, fw, bh - 4, s.rgb(26, 72, 42), True)
            p_txt = "ダウンロード中 %d%%" % pct
        else:
            p_txt = "ダウンロード中 %.1fKB" % (got / 1024.0)
        s.text(p_txt, (240 - s.text_width(p_txt, 1)) // 2, by + 6, s.WHITE, 1)
    elif len(buttons) == 1:
        lbl, _, style = buttons[0]
        bg = s.GREEN if style == "primary" else s.rgb(36, 40, 48)
        fg = s.BLACK if style == "primary" else s.rgb(130, 136, 148)
        s.rect(10, by, 220, bh, bg, True)
        s.text(lbl, (240 - s.text_width(lbl, 1)) // 2, by + 6, fg, 1)
    else:
        bw = 106
        for i, (lbl, _, style) in enumerate(buttons):
            bx = 10 + i * 114
            is_s = (i == sel)
            if style == "disabled":
                bg = s.rgb(34, 38, 46) if is_s else s.rgb(24, 28, 34)
                bd = s.rgb(95, 100, 112) if is_s else s.rgb(48, 54, 64)
                fg = s.rgb(125, 132, 144)
            elif is_s:
                bg = s.RED if style == "danger" else s.GREEN
                bd = bg
                fg = s.BLACK
            else:
                bg = s.rgb(26, 30, 38)
                bd = s.RED if style == "danger" else s.rgb(62, 70, 82)
                fg = s.RED if style == "danger" else s.WHITE
            s.rect(bx, by, bw, bh, bg, True)
            s.rect(bx, by, bw, bh, bd, False)
            _draw_fitted_center(s, lbl, bx + 4, by + 6, bw - 8, fg, mq=(mq if is_s else None))

    s.text("このアプリについて", 10, 136, s.rgb(175, 182, 194), 1)
    lines = _wrap_lines(s, app["desc"] or "説明はありません", 220, max_lines=3)
    for i, ln in enumerate(lines):
        s.text(ln, 10, 156 + i * 18, s.WHITE, 1)

    if msg:
        m_disp = _fit_text(s, msg, 224)
        s.text(m_disp, (240 - s.text_width(m_disp, 1)) // 2, 216, s.GREEN, 1)
    else:
        hint = "左右:切替 A:実行 B:戻る" if len(buttons) > 1 else "A:インストール B:戻る"
        s.text(hint, (240 - s.text_width(hint, 1)) // 2, 216, s.rgb(140, 146, 158), 1)
    s.show()


def _install_app(ctx, app, inst_map, on_progress=None):
    ctx.power.keep_awake(True)
    gc.collect()
    try:
        dest = "%s/%s.py" % (APPS_DIR, app["id"])
        _http_download_file(app["url"], dest, on_progress=on_progress)
        inst_map[app["id"]] = app["ver"]
        _save_json(INSTALLED_PATH, inst_map)
        if app["locked"]:
            _add_home_app_lock(app["id"])
        return True, "インストール完了"
    except Exception as ex:
        return False, "失敗: " + str(ex)[:18]
    finally:
        ctx.power.keep_awake(False)
        gc.collect()


def _restore_defaults(ctx, apps, files_set, inst_map):
    targets = [a for a in apps if a["default"] and a["id"] not in files_set]
    if not targets:
        return "欠けているデフォルトなし"
    ok_cnt = 0
    for i, a in enumerate(targets):
        _draw_status_screen(ctx, "デフォルト復元 (%d/%d)" % (i + 1, len(targets)), a["name"], "v" + a["ver"])
        ok, _ = _install_app(ctx, a, inst_map)
        if ok:
            files_set.add(a["id"])
            ok_cnt += 1
    return "復元完了: %d/%d件" % (ok_cnt, len(targets))


def _detail_screen(ctx, app, files_set, inst_map):
    sel = 1
    msg = ""
    mq = Marquee()
    dirty = True

    while True:
        st, cur_ver = _app_state(app, files_set, inst_map)
        locked = app["id"] in _load_locked_apps()

        if st == "new":
            buttons = [("インストール", "install", "primary")]
            sel = 0
        else:
            left_btn = ("保護中", "locked", "disabled") if locked else ("削除", "delete", "danger")
            right_lbl = "更新" if st == "update" else "再導入"
            buttons = [left_btn, (right_lbl, "install", "primary")]
            if sel >= len(buttons):
                sel = 1

        if dirty and ctx.power.screen_on():
            _draw_detail(ctx, app, st, cur_ver, locked, buttons, sel, None, msg, mq=mq)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e == "back":
            return "exit", ""
        elif e == "b":
            return "list", msg
        elif e in ("left", "right") and len(buttons) > 1:
            sel ^= 1
            msg = ""
            dirty = True
        elif e in ("a", "press"):
            _, act, style = buttons[sel]
            if style == "disabled":
                msg = "削除保護されています"
                dirty = True
            elif act == "install":
                if not ctx.net.connected():
                    msg = "Wi-Fi未接続です"
                else:
                    ctx.input.clear()
                    if ctx.power.screen_on():
                        _draw_detail(ctx, app, st, cur_ver, locked, buttons, sel, (0, 0), "")

                    def _on_prog(got, tot):
                        if ctx.power.screen_on():
                            _draw_detail(ctx, app, st, cur_ver, locked, buttons, sel, (got, tot), "")

                    ok, res_msg = _install_app(ctx, app, inst_map, on_progress=_on_prog)
                    if ok:
                        files_set.add(app["id"])
                    msg = res_msg
                    mq.reset()
                    ctx.input.clear()
                dirty = True
            elif act == "delete":
                ctx.input.clear()
                choice = _delete_dialog(ctx, app["name"])
                ctx.input.clear()
                if choice in ("app", "all"):
                    _delete_app(app["id"], choice == "all")
                    files_set.discard(app["id"])
                    inst_map.pop(app["id"], None)
                    msg = "データごと削除しました" if choice == "all" else "アプリを削除しました"
                mq.reset()
                dirty = True

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)


def _draw_list(ctx, store_name, tab, query, shown, cursor, top, files_set, inst_map, msg, err_msg, mq=None):
    s = ctx.screen
    s.clear()
    if mq is not None:
        mq.begin(("list", tab, query, cursor))

    s.rect(8, 4, 224, 22, s.rgb(24, 28, 36), True)
    s.rect(8, 4, 224, 22, s.GREEN if query else s.rgb(52, 58, 70), False)
    _draw_search_glyph(s, 14, 10, s.GREEN if query else s.rgb(150, 158, 170))
    bar_txt = ("検索: " + query) if query else (store_name + " を検索")
    bar_disp = mq.text(s, bar_txt, 166) if (mq is not None and query) else _fit_text(s, bar_txt, 166)
    s.text(bar_disp, 30, 7, s.WHITE if query else s.rgb(145, 152, 164), 1)
    if shown and not err_msg:
        cnt = "%d件" % len(shown)
        s.text(cnt, 226 - s.text_width(cnt, 1), 7, s.rgb(130, 138, 152), 1)

    dim = s.rgb(120, 126, 138)
    tw_tab = 240 // len(TABS)
    for i, label in enumerate(TABS):
        x0 = i * tw_tab
        col = s.GREEN if i == tab else dim
        s.text(label, x0 + (tw_tab - s.text_width(label, 1)) // 2, 29, col, 1)
        if i == tab:
            s.rect(x0 + 8, 47, tw_tab - 16, 2, s.GREEN, True)
    s.rect(0, 49, 240, 1, s.rgb(44, 50, 62), True)

    if err_msg:
        s.text("カタログ取得失敗", (240 - s.text_width("カタログ取得失敗", 1)) // 2, 92, s.RED, 1)
        e_disp = _fit_text(s, err_msg, 220)
        s.text(e_disp, (240 - s.text_width(e_disp, 1)) // 2, 118, s.WHITE, 1)
        s.text("押込メニューから再読込", (240 - s.text_width("押込メニューから再読込", 1)) // 2, 148, s.GREEN, 1)
    elif not shown:
        empty = "該当するアプリがありません"
        s.text(empty, (240 - s.text_width(empty, 1)) // 2, 112, s.rgb(160, 166, 178), 1)
    else:
        visible = 3
        for idx in range(top, min(top + visible, len(shown))):
            a = shown[idx]
            cy = 54 + (idx - top) * 50
            sel = (idx == cursor)
            card_bg = s.rgb(24, 38, 32) if sel else s.rgb(18, 22, 28)
            card_bd = s.GREEN if sel else s.rgb(42, 48, 60)
            s.rect(8, cy, 224, 46, card_bg, True)
            s.rect(8, cy, 224, 46, card_bd, False)
            if sel:
                s.rect(9, cy + 1, 222, 44, card_bd, False)

            ic_col = s.GREEN if sel else s.WHITE
            _draw_app_icon_box(s, a, 13, cy + 5, 36, ic_col, s.rgb(26, 30, 38), s.rgb(58, 66, 78))

            st, _ = _app_state(a, files_set, inst_map)
            if st == "update":
                pill_txt = "更新"
                p_bg = s.rgb(240, 200, 60)
                p_fg = s.BLACK
                p_bd = p_bg
            elif st == "installed":
                pill_txt = "導入済"
                p_bg = s.rgb(26, 32, 42)
                p_fg = s.rgb(145, 152, 166)
                p_bd = s.rgb(60, 68, 82)
            else:
                pill_txt = "入手"
                p_bg = s.GREEN if sel else s.rgb(22, 54, 36)
                p_fg = s.BLACK if sel else s.GREEN
                p_bd = s.GREEN

            pw = max(42, s.text_width(pill_txt, 1) + 10)
            px = 226 - pw
            py = cy + 13
            s.rect(px, py, pw, 20, p_bg, True)
            s.rect(px, py, pw, 20, p_bd, False)
            s.text(pill_txt, px + (pw - s.text_width(pill_txt, 1)) // 2, py + 2, p_fg, 1)

            text_w = px - 58
            meta = "%s ・ v%s" % (a["category"], a["ver"])
            if sel and mq is not None:
                n_disp = mq.text(s, a["name"], text_w)
                m_disp = mq.text(s, meta, text_w)
            else:
                n_disp = _fit_text(s, a["name"], text_w)
                m_disp = _fit_text(s, meta, text_w)
            s.text(n_disp, 54, cy + 6, s.GREEN if sel else s.WHITE, 1)
            s.text(m_disp, 54, cy + 25, s.rgb(142, 150, 164), 1)

    if msg:
        m_disp = _fit_text(s, msg, 224)
        s.text(m_disp, (240 - s.text_width(m_disp, 1)) // 2, 205, s.GREEN, 1)
        h2 = "押込:メニュー B:戻る"
        s.text(h2, (240 - s.text_width(h2, 1)) // 2, 222, s.rgb(142, 148, 160), 1)
    else:
        h1 = "左右:タブ A:詳細 X:検索"
        h2 = "押込:メニュー B:戻る"
        s.text(h1, (240 - s.text_width(h1, 1)) // 2, 205, s.rgb(142, 148, 160), 1)
        s.text(h2, (240 - s.text_width(h2, 1)) // 2, 222, s.rgb(142, 148, 160), 1)
    s.show()


def run(ctx):
    store_url = _get_store_url()
    store_name = "MCU Store"
    apps = []
    files_set = _scan_installed_ids()
    inst_map = _load_json(INSTALLED_PATH, {})
    if not isinstance(inst_map, dict):
        inst_map = {}

    tab = 0
    query = ""
    cursor = 0
    top = 0
    msg = ""
    err_msg = ""
    mq = Marquee()

    def load_catalog():
        nonlocal store_name, apps, err_msg, msg, cursor, top, files_set
        apps = []
        gc.collect()
        files_set = _scan_installed_ids()
        if not ctx.net.connected():
            err_msg = "Wi-Fiに接続してください"
            return
        _draw_status_screen(ctx, "ストア", "カタログを取得中...")
        try:
            store_name, apps = _fetch_catalog(store_url)
            err_msg = ""
            msg = ""
            cursor = 0
            top = 0
        except Exception as ex:
            apps = []
            err_msg = str(ex)[:26]
        mq.reset()
        ctx.input.clear()

    load_catalog()
    dirty = True

    while True:
        shown = _filter_apps(apps, tab, query, files_set, inst_map)
        if shown:
            if cursor >= len(shown):
                cursor = len(shown) - 1
            if cursor < top:
                top = cursor
            elif cursor >= top + 3:
                top = cursor - 2
        else:
            cursor = 0
            top = 0

        if dirty and ctx.power.screen_on():
            _draw_list(ctx, store_name, tab, query, shown, cursor, top, files_set, inst_map, msg, err_msg, mq=mq)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e in ("b", "back"):
            return
        elif e == "right":
            tab = (tab + 1) % len(TABS)
            cursor = 0
            top = 0
            msg = ""
            dirty = True
        elif e == "left":
            tab = (tab - 1) % len(TABS)
            cursor = 0
            top = 0
            msg = ""
            dirty = True
        elif e == "up" and shown:
            cursor = (cursor - 1) % len(shown)
            msg = ""
            dirty = True
        elif e == "down" and shown:
            cursor = (cursor + 1) % len(shown)
            msg = ""
            dirty = True
        elif e == "x":
            ctx.input.clear()
            raw_q = _input_search(ctx, query)
            ctx.input.clear()
            if raw_q is not None:
                query = raw_q.strip()
                cursor = 0
                top = 0
                msg = ""
            mq.reset()
            dirty = True
        elif e == "press":
            ctx.input.clear()
            act = _store_menu(ctx, bool(query))
            ctx.input.clear()
            if act == "exit":
                return
            if act == "clear_search":
                query = ""
                cursor = 0
                top = 0
                msg = ""
            elif act == "reload":
                store_url = _get_store_url()
                load_catalog()
            elif act == "restore":
                if not ctx.net.connected():
                    msg = "Wi-Fi未接続です"
                elif not apps:
                    msg = "カタログ未取得です"
                else:
                    msg = _restore_defaults(ctx, apps, files_set, inst_map)
                    ctx.input.clear()
            mq.reset()
            dirty = True
        elif e == "a" and shown:
            ctx.input.clear()
            res, r_msg = _detail_screen(ctx, shown[cursor], files_set, inst_map)
            ctx.input.clear()
            if res == "exit":
                return
            if r_msg:
                msg = r_msg
            files_set = _scan_installed_ids()
            mq.reset()
            dirty = True

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)