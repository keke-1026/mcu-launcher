import gc
import os
import sys
import time

try:
    from binascii import unhexlify
except ImportError:
    from ubinascii import unhexlify

try:
    import ujson as json
except ImportError:
    import json

import config
from launcher import lock
from launcher.marquee import Marquee, fit_text
from launcher.storage import Storage

APPS_DIR = "/apps"
HOME_CFG_PATH = "/data/home.json"
STORE_INSTALLED_PATH = "/data/store_installed.json"
SLIDE_STEPS = (64, 136, 196, 228)
ENTER_STEPS = (84, 44, 18, 5)
LAUNCH_STEPS = (-24, -68, -124, -172)
DOCK_STEPS = (48, 108, 168, 212)
CC_STEPS = (-184, -120, -60, -16)

WEEKDAYS = ("月", "火", "水", "木", "金", "土", "日")
IDLE_OPTIONS = (0, 30, 60, 120, 300)

DEFAULT_DOCK = ("album", "settings", "sleep")
DEFAULT_DOCK_LOCKED = ("album", "settings")
DEFAULT_APP_LOCKED = ("settings", "store")

ICON_ALBUM_HEX = (
    "000000000000000000000000007ffff0"
    "00fffff800e0003800e0001800e00018"
    "18e0001818e0001818e0001818e00018"
    "18e0001818e0081818e11c1818e39e18"
    "18e3ff1818e7ff1818efff9818e00018"
    "18e0001818fffff818fffff8187ffff0"
    "1800000018000000180000001fffff00"
    "0fffff00000000000000000000000000"
)

ICON_SLEEP_HEX = (
    "0000000000000000000000000003c000"
    "0003c0000003c0000003c0000063c600"
    "00e3c70001e3c78003c3c3c00783c1e0"
    "0783c1e00703c0e00e03c0700e03c070"
    "0e0000700e0000700e0000700e000070"
    "070000e0078001e003c003c001e00780"
    "00f00f00007ffe00003ffc00000ff000"
    "00000000000000000000000000000000"
)

ICON_SETTINGS_FALLBACK_HEX = (
    "00000000000000000003c0000003c000"
    "0007e00001c7e38003e7e7c007ffffe0"
    "03ffffc001fc3f8001f00f8003e007c0"
    "1fe007f83fc003fc3fc003fc3fc003fc"
    "3fc003fc3fc003fc3fc003fc1fe007f8"
    "03e007c001f00f8001fc3f8003ffffc0"
    "07ffffe003e7e7c001c7e3800007e000"
    "0003c0000003c0000000000000000000"
)

ICON_FOLDER_HEX = (
    "00000000000000000000000000000000"
    "0ff800001ffc0000380e00003007fffc"
    "7003fffe60000006600000067ffffffe"
    "7ffffffe600000066000000660000006"
    "60000006600000066000000660000006"
    "60000006600000066000000660000006"
    "60000006600000067ffffffe3ffffffc"
    "00000000000000000000000000000000"
)

ICON_FOLDER = (32, 32, unhexlify(ICON_FOLDER_HEX))


def _anim_enabled():
    return bool(Storage("settings").load("animation", True))


def _home_grid():
    val = Storage("settings").load("home_grid", 1)
    return val if val in (1, 2, 3) else 1


def _read_meta(path):
    name = None
    icon = None
    try:
        with open(path) as f:
            for _ in range(40):
                line = f.readline()
                if not line:
                    break
                if line.startswith("NAME") and "=" in line:
                    name = _literal(line)
                elif line.startswith("ICON") and "=" in line:
                    icon = _literal(line)
    except OSError:
        pass
    return name, icon


def _literal(line):
    rest = line.split("=", 1)[1].split("#", 1)[0].strip()
    if len(rest) >= 2 and rest[0] in "\"'" and rest[-1] == rest[0]:
        return rest[1:-1]
    return None


def _parse_icon(icon):
    if not icon or ":" not in icon:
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


def scan():
    apps = []
    try:
        files = sorted(os.listdir(APPS_DIR))
    except OSError:
        files = []
    for fn in files:
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        mod = fn[:-3]
        name, icon = _read_meta(APPS_DIR + "/" + fn)
        apps.append((mod, name or mod, _parse_icon(icon)))
    return apps


def _ensure_data_dir():
    try:
        os.mkdir("/data")
    except OSError:
        pass


def _load_home_cfg():
    try:
        with open(HOME_CFG_PATH, "r") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data, True
    except Exception:
        pass
    return {
        "home": [],
        "dock": list(DEFAULT_DOCK),
        "dock_locked": list(DEFAULT_DOCK_LOCKED),
        "app_locked": list(DEFAULT_APP_LOCKED),
    }, False


def _save_home_cfg(cfg):
    _ensure_data_dir()
    tmp = HOME_CFG_PATH + ".tmp"
    try:
        with open(tmp, "w") as f:
            json.dump(cfg, f)
        try:
            os.remove(HOME_CFG_PATH)
        except OSError:
            pass
        os.rename(tmp, HOME_CFG_PATH)
    except Exception:
        try:
            with open(HOME_CFG_PATH, "w") as f:
                json.dump(cfg, f)
        except Exception:
            pass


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


def _delete_app_files(mod, remove_data):
    try:
        os.remove("%s/%s.py" % (APPS_DIR, mod))
    except OSError:
        pass
    try:
        with open(STORE_INSTALLED_PATH, "r") as f:
            inst = json.load(f)
        if isinstance(inst, dict) and mod in inst:
            inst.pop(mod, None)
            with open(STORE_INSTALLED_PATH, "w") as f:
                json.dump(inst, f)
    except Exception:
        pass
    if remove_data:
        _rmtree_safe("/data/%s.json" % mod)
        _rmtree_safe("/data/%s" % mod)


def _sync_home_cfg(cfg, apps, existed=True):
    app_map = {}
    for mod, name, icon in apps:
        app_map[mod] = (mod, name, icon)

    changed = not existed

    if "home" not in cfg or not isinstance(cfg["home"], list):
        cfg["home"] = []
        changed = True
    if "dock" not in cfg or not isinstance(cfg["dock"], list):
        cfg["dock"] = list(DEFAULT_DOCK)
        changed = True
    if "dock_locked" not in cfg or not isinstance(cfg["dock_locked"], list):
        cfg["dock_locked"] = list(DEFAULT_DOCK_LOCKED)
        changed = True
    if "app_locked" not in cfg or not isinstance(cfg["app_locked"], list):
        cfg["app_locked"] = list(DEFAULT_APP_LOCKED)
        changed = True

    seen = set()
    new_home = []
    for entry in cfg["home"]:
        if isinstance(entry, str):
            if entry in app_map and entry not in seen:
                new_home.append(entry)
                seen.add(entry)
            else:
                changed = True
        elif isinstance(entry, dict):
            fname = entry.get("name", "フォルダ")
            if not isinstance(fname, str) or not fname.strip():
                fname = "フォルダ"
                changed = True
            else:
                fname = fname.strip()[:12]
            fapps = entry.get("apps", [])
            clean_fapps = []
            if isinstance(fapps, list):
                for mod in fapps:
                    if isinstance(mod, str) and mod in app_map and mod not in seen:
                        clean_fapps.append(mod)
                        seen.add(mod)
                    else:
                        changed = True
            else:
                changed = True
            if clean_fapps:
                new_home.append({"name": fname, "apps": clean_fapps})
            else:
                changed = True
        else:
            changed = True

    for mod, _, _ in apps:
        if mod not in seen:
            new_home.append(mod)
            seen.add(mod)
            changed = True

    cfg["home"] = new_home

    dock_seen = set()
    new_dock = []
    for item in cfg["dock"]:
        if isinstance(item, str) and item not in dock_seen:
            if item in ("album", "sleep") or item in app_map:
                new_dock.append(item)
                dock_seen.add(item)
            else:
                changed = True
        else:
            changed = True
    cfg["dock"] = new_dock

    cfg["dock_locked"] = [x for x in cfg["dock_locked"] if isinstance(x, str)]
    cfg["app_locked"] = [x for x in cfg["app_locked"] if isinstance(x, str)]

    if changed:
        _save_home_cfg(cfg)
    return app_map


def _build_home_entries(cfg, app_map):
    entries = []
    for idx, entry in enumerate(cfg["home"]):
        if isinstance(entry, str):
            info = app_map.get(entry)
            if info:
                entries.append(("app", entry, info[1], info[2], 0))
        elif isinstance(entry, dict):
            entries.append(("folder", idx, entry["name"], ICON_FOLDER, len(entry["apps"])))
    return entries


def _build_folder_entries(folder_dict, app_map):
    entries = []
    for mod in folder_dict["apps"]:
        info = app_map.get(mod)
        if info:
            entries.append(("app", mod, info[1], info[2], 0))
    return entries


def _build_dock_items(cfg, app_map):
    settings_icon = None
    if "settings" in app_map and app_map["settings"][2] is not None:
        settings_icon = app_map["settings"][2]
    if settings_icon is None:
        settings_icon = (32, 32, unhexlify(ICON_SETTINGS_FALLBACK_HEX))

    album_icon = (32, 32, unhexlify(ICON_ALBUM_HEX))
    sleep_icon = (32, 32, unhexlify(ICON_SLEEP_HEX))

    items = []
    for key in cfg["dock"]:
        if key == "album":
            items.append(("album", "アルバム", album_icon))
        elif key == "sleep":
            items.append(("sleep", "スリープ", sleep_icon))
        elif key == "settings":
            label = app_map["settings"][1] if "settings" in app_map else "設定"
            items.append(("settings", label, settings_icon))
        elif key in app_map:
            items.append((key, app_map[key][1], app_map[key][2]))
    return items


def _fit_text(s, text, max_w):
    return fit_text(s, text, max_w)


def _draw_fitted_center(s, raw, x0, y, max_w, col, mq=None):
    if s.text_width(raw, 1) <= max_w:
        s.text(raw, x0 + (max_w - s.text_width(raw, 1)) // 2, y, col, 1)
    else:
        disp = mq.text(s, raw, max_w) if mq is not None else _fit_text(s, raw, max_w)
        s.text(disp, x0, y, col, 1)


def _weekday(y, m, d):
    if m < 3:
        y -= 1
        m += 12
    w = (y + y // 4 - y // 100 + y // 400 + (13 * m + 8) // 5 + d) % 7
    return WEEKDAYS[(w + 6) % 7]


def _draw_wifi(s, bars):
    dim = s.rgb(70, 70, 70)
    heights = (4, 7, 10, 13)
    for i in range(4):
        bh = heights[i]
        col = s.WHITE if i < bars else dim
        s.rect(8 + i * 5, 20 - bh, 3, bh, col, True)
    if bars == 0:
        for d in range(5):
            s.rect(29 + d, 14 + d, 2, 2, s.RED, True)
            s.rect(33 - d, 14 + d, 2, 2, s.RED, True)


def _clock_text(ctx):
    t = ctx.time.now()
    if t is None:
        return "--:--"
    return "%02d:%02d" % (t[3], t[4])


def _date_text(ctx):
    t = ctx.time.now()
    if t is None:
        return "時刻未同期"
    wd = _weekday(t[0], t[1], t[2])
    return "%04d/%02d/%02d (%s)" % (t[0], t[1], t[2], wd)


def _bg_lines(ctx):
    s = ctx.screen
    lines = []
    t_txt = ctx.timer.status_text()
    if t_txt:
        lines.append((t_txt, s.RED if ctx.timer.alarm_at is not None else s.WHITE))
    s_txt = ctx.sw.status_text()
    if s_txt:
        lines.append((s_txt, s.WHITE))
    return lines


def _draw_status_bar(s, bars, clock_str, show_top_bar=True, mask_bg=False, top_status=None, mq=None):
    if mask_bg:
        s.rect(0, 0, s.width, 24, s.BLACK, True)
    _draw_wifi(s, bars)
    if top_status is not None:
        txt, col = top_status
        _draw_fitted_center(s, txt, 48, 6, 144, col, mq=mq)
    elif show_top_bar:
        s.rect(104, 3, 32, 2, s.rgb(75, 80, 90), True)
    s.text(clock_str, s.width - s.text_width(clock_str, 1) - 6, 6, s.WHITE, 1)


def _draw_footer(s, index, total, bg_lines, oy=0, show_dock_bar=True, hint_txt=None):
    if hint_txt:
        hy = 180 + oy
        if -16 < hy < s.height:
            s.text(hint_txt, (s.width - s.text_width(hint_txt, 1)) // 2, hy, s.rgb(240, 210, 80), 1)
    elif len(bg_lines) == 1:
        txt, col = bg_lines[0]
        ty = 180 + oy
        if -16 < ty < s.height:
            s.text(txt, (s.width - s.text_width(txt, 1)) // 2, ty, col, 1)
    elif len(bg_lines) >= 2:
        t1, c1 = bg_lines[0]
        t2, c2 = bg_lines[1]
        y1 = 172 + oy
        y2 = 190 + oy
        if -16 < y1 < s.height:
            s.text(t1, (s.width - s.text_width(t1, 1)) // 2, y1, c1, 1)
        if -16 < y2 < s.height:
            s.text(t2, (s.width - s.text_width(t2, 1)) // 2, y2, c2, 1)
    counter = "%d/%d" % (index + 1, total)
    cy = 210 + oy
    if -16 < cy < s.height:
        s.text(counter, (s.width - s.text_width(counter, 1)) // 2, cy, s.WHITE, 1)
    if show_dock_bar:
        by = 233 + oy
        if 0 <= by < s.height:
            s.rect(104, by, 32, 2, s.rgb(75, 80, 90), True)


def _draw_grid_footer(s, entries, index, grid, oy=0, show_dock_bar=True, hint_txt=None, mq=None):
    total = len(entries)
    per_page = grid * grid
    page = index // per_page
    total_pages = max(1, (total + per_page - 1) // per_page)
    if hint_txt:
        ny = 190 + oy
        if -16 < ny < s.height:
            s.text(hint_txt, (s.width - s.text_width(hint_txt, 1)) // 2, ny, s.rgb(240, 210, 80), 1)
        cy = 212 + oy
    elif grid == 3 and total > 0:
        ny = 190 + oy
        if -16 < ny < s.height:
            _draw_fitted_center(s, entries[index][2], 8, ny, 224, s.GREEN, mq=mq)
        cy = 212 + oy
    else:
        cy = 208 + oy
    counter = "%d/%d" % (page + 1, total_pages)
    if -16 < cy < s.height:
        s.text(counter, (s.width - s.text_width(counter, 1)) // 2, cy, s.WHITE, 1)
    if show_dock_bar:
        by = 233 + oy
        if 0 <= by < s.height:
            s.rect(104, by, 32, 2, s.rgb(75, 80, 90), True)


def _draw_item(s, entry, ox, oy=0, swap_state=0, mq=None):
    kind, _, name, parsed_icon, count = entry
    swap_col = s.rgb(240, 210, 80)
    if swap_state == 2:
        bx = 72 + ox
        by = 38 + oy
        if bx + 96 > 0 and bx < s.width and by + 92 > 0 and by < s.height:
            s.rect(bx, by, 96, 92, swap_col, False)
            s.rect(bx + 1, by + 1, 94, 90, swap_col, False)
    elif swap_state == 1:
        bx = 72 + ox
        by = 38 + oy
        if bx + 96 > 0 and bx < s.width and by + 92 > 0 and by < s.height:
            s.rect(bx, by, 96, 92, s.rgb(180, 120, 40), False)

    ic_col = swap_col if swap_state == 2 else s.WHITE
    if parsed_icon is not None:
        w, h, raw = parsed_icon
        scale = max(1, min(64 // w, 64 // h))
        dw, dh = w * scale, h * scale
        ix = 80 + (80 - dw) // 2 + ox
        iy = 44 + (80 - dh) // 2 + oy
        if iy + dh > 0 and iy < s.height:
            s.bitmap(w, h, raw, ix, iy, ic_col, scale)
    else:
        bx = 80 + ox
        by = 44 + oy
        if bx + 80 > 0 and bx < s.width and by + 80 > 0 and by < s.height:
            s.rect(bx, by, 80, 80, ic_col)
        first = name[0]
        fy = 64 + oy
        if -48 < fy < s.height:
            s.text(first, 120 - s.text_width(first, 3) // 2 + ox, fy, ic_col, 3)

    if kind == "folder":
        badge = str(count)
        bw = max(18, s.text_width(badge, 1) + 8)
        bx = 148 + ox
        by = 46 + oy
        if -18 < by < s.height and bx + bw > 0 and bx < s.width:
            s.rect(bx, by, bw, 18, s.GREEN, True)
            s.text(badge, bx + (bw - s.text_width(badge, 1)) // 2, by + 1, s.BLACK, 1)

    ty = 136 + oy
    if -32 < ty < s.height:
        t_col = swap_col if swap_state == 2 else s.GREEN
        if s.text_width(name, 2) > 224:
            _draw_fitted_center(s, name, 8 + ox, ty + 8, 224, t_col, mq=mq)
        else:
            s.text(name, (s.width - s.text_width(name, 2)) // 2 + ox, ty, t_col, 2)


def _draw_grid_page(s, entries, grid, page, sel_index, ox=0, oy=0, show_sel=True, swap_src=None, mq=None):
    per_page = grid * grid
    start = page * per_page
    if grid == 2:
        cw, ch, gx, gy, x0, y0 = 108, 80, 8, 8, 8, 28
    else:
        cw, ch, gx, gy, x0, y0 = 72, 50, 4, 4, 8, 26

    swap_col = s.rgb(240, 210, 80)
    src_col = s.rgb(230, 140, 50)

    for local in range(per_page):
        idx = start + local
        if idx >= len(entries):
            break
        kind, _, name, parsed_icon, count = entries[idx]
        r = local // grid
        c = local % grid
        cx = x0 + c * (cw + gx) + ox
        cy = y0 + r * (ch + gy) + oy
        if cx + cw <= 0 or cx >= s.width or cy + ch <= 0 or cy >= s.height:
            continue

        sel = show_sel and (idx == sel_index)
        is_src = (swap_src is not None and idx == swap_src)
        if sel and swap_src is not None:
            bg = s.rgb(48, 42, 20)
            bd = swap_col
            ic_col = swap_col
        elif is_src:
            bg = s.rgb(44, 30, 18)
            bd = src_col
            ic_col = src_col
        elif sel:
            bg = s.rgb(26, 40, 32)
            bd = s.GREEN
            ic_col = s.GREEN
        else:
            bg = s.rgb(20, 24, 30)
            bd = s.rgb(55, 60, 70)
            ic_col = s.WHITE

        s.rect(cx, cy, cw, ch, bg, True)
        s.rect(cx, cy, cw, ch, bd, False)
        if sel or is_src:
            s.rect(cx + 1, cy + 1, cw - 2, ch - 2, bd, False)

        if parsed_icon is not None:
            w, h, raw = parsed_icon
            scale = max(1, min(32 // w, 32 // h))
            dw, dh = w * scale, h * scale
            ix = cx + (cw - dw) // 2
            iy = cy + (12 + (32 - dh) // 2 if grid == 2 else (ch - dh) // 2)
            s.bitmap(w, h, raw, ix, iy, ic_col, scale)
        else:
            bx = cx + (cw - 32) // 2
            by = cy + (12 if grid == 2 else (ch - 32) // 2)
            s.rect(bx, by, 32, 32, ic_col, False)
            first = name[0]
            s.text(first, bx + (32 - s.text_width(first, 1)) // 2, by + 8, ic_col, 1)

        if kind == "folder":
            badge = str(count)
            bw = max(14, s.text_width(badge, 1) + 4)
            bx = cx + cw - bw - 3
            by = cy + 3
            b_bg = swap_col if (sel and swap_src is not None) else s.GREEN
            s.rect(bx, by, bw, 15, b_bg, True)
            s.text(badge, bx + (bw - s.text_width(badge, 1)) // 2, by, s.BLACK, 1)

        if grid == 2:
            ly = cy + 54
            if -16 < ly < s.height:
                _draw_fitted_center(s, name, cx + 5, ly, cw - 10, ic_col, mq=(mq if sel else None))


def _draw_home_content(s, entries, index, grid, bg_lines, oy=0, show_dock_bar=True, swap_src=None, hint_txt=None, mq=None):
    if not entries:
        msg = "No apps"
        ty = 110 + oy
        if -32 < ty < s.height:
            s.text(msg, (s.width - s.text_width(msg, 2)) // 2, ty, s.WHITE, 2)
    elif grid == 1:
        st = 0
        if swap_src is not None:
            st = 2 if index != swap_src else 1
        _draw_item(s, entries[index], 0, oy, swap_state=st, mq=mq)
        _draw_footer(s, index, len(entries), bg_lines, oy=oy, show_dock_bar=show_dock_bar, hint_txt=hint_txt)
    else:
        page = index // (grid * grid)
        _draw_grid_page(s, entries, grid, page, index, 0, oy, True, swap_src=swap_src, mq=mq)
        _draw_grid_footer(s, entries, index, grid, oy=oy, show_dock_bar=show_dock_bar, hint_txt=hint_txt, mq=mq)


def _top_status_for(s, grid, bg_lines, folder_name=None, folder_cnt=0, swap_src=None):
    if swap_src is not None:
        return ("入替先を選択", s.rgb(240, 210, 80))
    if folder_name is not None:
        return ("%s(%d)" % (folder_name, folder_cnt), s.GREEN)
    if grid > 1 and bg_lines:
        return bg_lines[0]
    return None


def _draw(ctx, entries, index, grid, bars, clock_str, bg_lines, folder_name=None, swap_src=None, mq=None):
    s = ctx.screen
    s.clear()
    in_folder = folder_name is not None
    if mq is not None:
        mq.begin(("home", folder_name, index, grid, swap_src))
    hint_txt = "A:入替確定  B:取消" if swap_src is not None else ("A:起動 押込:編集 B:戻る" if in_folder and grid == 1 else None)
    _draw_home_content(
        s, entries, index, grid, bg_lines, 0,
        show_dock_bar=(not in_folder and swap_src is None),
        swap_src=swap_src,
        hint_txt=hint_txt,
        mq=mq,
    )
    top_st = _top_status_for(s, grid, bg_lines, folder_name=folder_name, folder_cnt=len(entries), swap_src=swap_src)
    _draw_status_bar(s, bars, clock_str, show_top_bar=(not in_folder and swap_src is None), top_status=top_st, mq=mq)
    s.show()


def _animate(ctx, entries, old_idx, new_idx, direction, bars, clock_str, bg_lines, folder_name=None, swap_src=None):
    if len(entries) <= 1 or old_idx == new_idx:
        return
    s = ctx.screen
    in_folder = folder_name is not None
    old_e = entries[old_idx]
    new_e = entries[new_idx]
    total = len(entries)
    hint_txt = "A:入替確定  B:取消" if swap_src is not None else ("A:起動 押込:編集 B:戻る" if in_folder else None)
    top_st = _top_status_for(s, 1, bg_lines, folder_name=folder_name, folder_cnt=total, swap_src=swap_src)
    old_st = (2 if old_idx != swap_src else 1) if swap_src is not None else 0
    new_st = (2 if new_idx != swap_src else 1) if swap_src is not None else 0
    for d in SLIDE_STEPS:
        s.clear()
        _draw_item(s, old_e, -d * direction, 0, swap_state=old_st)
        _draw_item(s, new_e, (s.width - d) * direction, 0, swap_state=new_st)
        _draw_footer(s, new_idx, total, bg_lines, show_dock_bar=(not in_folder and swap_src is None), hint_txt=hint_txt)
        _draw_status_bar(s, bars, clock_str, show_top_bar=(not in_folder and swap_src is None), top_status=top_st)
        s.show()


def _animate_grid_page(ctx, entries, grid, old_page, new_page, new_idx, direction, bars, clock_str, bg_lines, folder_name=None, swap_src=None):
    if old_page == new_page:
        return
    s = ctx.screen
    in_folder = folder_name is not None
    hint_txt = "A:入替確定  B:取消" if swap_src is not None else None
    top_st = _top_status_for(s, grid, bg_lines, folder_name=folder_name, folder_cnt=len(entries), swap_src=swap_src)
    for d in SLIDE_STEPS:
        s.clear()
        _draw_grid_page(s, entries, grid, old_page, new_idx, -d * direction, 0, False, swap_src=swap_src)
        _draw_grid_page(s, entries, grid, new_page, new_idx, (s.width - d) * direction, 0, True, swap_src=swap_src)
        _draw_grid_footer(s, entries, new_idx, grid, oy=0, show_dock_bar=(not in_folder and swap_src is None), hint_txt=hint_txt)
        _draw_status_bar(s, bars, clock_str, show_top_bar=(not in_folder and swap_src is None), top_status=top_st)
        s.show()


def _animate_enter(ctx, entries, index, grid, bars, clock_str, bg_lines, folder_name=None):
    if not entries or not ctx.power.screen_on():
        return
    s = ctx.screen
    in_folder = folder_name is not None
    top_st = _top_status_for(s, grid, bg_lines, folder_name=folder_name, folder_cnt=len(entries))
    for oy in ENTER_STEPS:
        s.clear()
        if grid == 1:
            _draw_item(s, entries[index], 0, oy)
            _draw_footer(s, index, len(entries), bg_lines, show_dock_bar=(not in_folder))
        else:
            page = index // (grid * grid)
            _draw_grid_page(s, entries, grid, page, index, 0, oy, True)
            _draw_grid_footer(s, entries, index, grid, oy=0, show_dock_bar=(not in_folder))
        _draw_status_bar(s, bars, clock_str, show_top_bar=(not in_folder), mask_bg=(grid > 1), top_status=top_st)
        s.show()


def _animate_launch(ctx, entries, index, grid, bars, clock_str, bg_lines, folder_name=None):
    if not entries or not ctx.power.screen_on():
        return
    s = ctx.screen
    in_folder = folder_name is not None
    top_st = _top_status_for(s, grid, bg_lines, folder_name=folder_name, folder_cnt=len(entries))
    for oy in LAUNCH_STEPS:
        s.clear()
        if grid == 1:
            _draw_item(s, entries[index], 0, oy)
            _draw_footer(s, index, len(entries), bg_lines, show_dock_bar=(not in_folder))
        else:
            page = index // (grid * grid)
            _draw_grid_page(s, entries, grid, page, index, 0, oy, True)
            _draw_grid_footer(s, entries, index, grid, oy=0, show_dock_bar=(not in_folder))
        _draw_status_bar(s, bars, clock_str, show_top_bar=(not in_folder), mask_bg=(grid > 1), top_status=top_st)
        s.show()


def _draw_dock_content(s, dock_items, dock_idx, oy=0, swap_src=None, msg="", mq=None):
    bar_y = 30 + oy
    if 0 <= bar_y < s.height:
        s.rect(104, bar_y, 32, 2, s.rgb(75, 80, 90), True)

    if swap_src is not None:
        title = "入替先を選択"
        t_col = s.rgb(240, 210, 80)
    else:
        title = "クイックメニュー"
        t_col = s.rgb(170, 175, 185)
    ty = 40 + oy
    if -16 < ty < s.height:
        s.text(title, (s.width - s.text_width(title, 1)) // 2, ty, t_col, 1)

    total = len(dock_items)
    if total == 0:
        m1 = "ドックは空です"
        m2 = "ホームで押込から追加"
        y1 = 104 + oy
        y2 = 128 + oy
        if -16 < y1 < s.height:
            s.text(m1, (s.width - s.text_width(m1, 1)) // 2, y1, s.WHITE, 1)
        if -16 < y2 < s.height:
            s.text(m2, (s.width - s.text_width(m2, 1)) // 2, y2, s.rgb(150, 155, 165), 1)
    else:
        vis = min(3, total)
        start = 0
        if total > 3:
            start = dock_idx - 1
            if start < 0:
                start = 0
            if start > total - 3:
                start = total - 3

        cw, ch, gap = 68, 96, 8
        row_w = cw * vis + gap * (vis - 1)
        x0 = (s.width - row_w) // 2
        cy = 76 + oy
        swap_col = s.rgb(240, 210, 80)
        src_col = s.rgb(230, 140, 50)

        for slot in range(vis):
            idx = start + slot
            _, label, icon_data = dock_items[idx]
            cx = x0 + slot * (cw + gap)
            sel = (idx == dock_idx)
            is_src = (swap_src is not None and idx == swap_src)
            if sel and swap_src is not None:
                bg = s.rgb(48, 42, 20)
                bd = swap_col
                fg = swap_col
            elif is_src:
                bg = s.rgb(44, 30, 18)
                bd = src_col
                fg = src_col
            elif sel:
                bg = s.rgb(26, 40, 32)
                bd = s.GREEN
                fg = s.GREEN
            else:
                bg = s.rgb(24, 28, 34)
                bd = s.rgb(65, 70, 80)
                fg = s.WHITE

            if cy + ch > 0 and cy < s.height:
                s.rect(cx, cy, cw, ch, bg, True)
                s.rect(cx, cy, cw, ch, bd, False)
                if sel or is_src:
                    s.rect(cx + 1, cy + 1, cw - 2, ch - 2, bd, False)

                if icon_data is not None:
                    w, h, raw = icon_data
                    scale = max(1, min(32 // w, 32 // h))
                    dw, dh = w * scale, h * scale
                    ix = cx + (cw - dw) // 2
                    iy = cy + 14 + (32 - dh) // 2
                    if iy + dh > 0 and iy < s.height:
                        s.bitmap(w, h, raw, ix, iy, fg, scale)
                else:
                    bx = cx + (cw - 32) // 2
                    by = cy + 14
                    if by + 32 > 0 and by < s.height:
                        s.rect(bx, by, 32, 32, fg, False)
                        first = label[0]
                        s.text(first, bx + (32 - s.text_width(first, 1)) // 2, by + 8, fg, 1)

                ly = cy + 62
                if -16 < ly < s.height:
                    _draw_fitted_center(s, label, cx + 3, ly, cw - 6, fg, mq=(mq if sel else None))

        if total > 3:
            ay = 116 + oy
            if -16 < ay < s.height:
                if start > 0:
                    s.text("<", 2, ay, s.WHITE, 1)
                if start + 3 < total:
                    s.text(">", s.width - 10, ay, s.WHITE, 1)
            cnt_txt = "%d/%d" % (dock_idx + 1, total)
            cty = 178 + oy
            if -16 < cty < s.height:
                s.text(cnt_txt, (s.width - s.text_width(cnt_txt, 1)) // 2, cty, s.rgb(170, 175, 185), 1)

    if msg:
        my = 194 + oy
        if -16 < my < s.height:
            m_disp = _fit_text(s, msg, 224)
            s.text(m_disp, (s.width - s.text_width(m_disp, 1)) // 2, my, s.rgb(240, 210, 80), 1)

    if swap_src is not None:
        hint = "左右:選択 A:確定 B:取消"
    elif total == 0:
        hint = "上/B:ホームへ戻る"
    else:
        hint = "上/B:戻 A:起動 押込:編集"
    hy = 214 + oy
    if -16 < hy < s.height:
        s.text(hint, (s.width - s.text_width(hint, 1)) // 2, hy, s.rgb(150, 150, 150), 1)


def _draw_dock(ctx, dock_items, dock_idx, bars, clock_str, swap_src=None, msg="", mq=None):
    s = ctx.screen
    s.clear()
    if mq is not None:
        mq.begin(("dock", dock_idx, swap_src))
    _draw_dock_content(s, dock_items, dock_idx, 0, swap_src=swap_src, msg=msg, mq=mq)
    _draw_status_bar(s, bars, clock_str, show_top_bar=False)
    s.show()


def _animate_to_dock(ctx, entries, index, grid, bg_lines, dock_items, dock_idx, bars, clock_str):
    if not ctx.power.screen_on():
        return
    s = ctx.screen
    for d in DOCK_STEPS:
        s.clear()
        _draw_home_content(s, entries, index, grid, bg_lines, oy=-d)
        _draw_dock_content(s, dock_items, dock_idx, oy=s.height - d)
        _draw_status_bar(s, bars, clock_str, show_top_bar=False, mask_bg=True)
        s.show()


def _animate_from_dock(ctx, entries, index, grid, bg_lines, dock_items, dock_idx, bars, clock_str):
    if not ctx.power.screen_on():
        return
    s = ctx.screen
    for d in DOCK_STEPS:
        s.clear()
        _draw_home_content(s, entries, index, grid, bg_lines, oy=-(s.height - d))
        _draw_dock_content(s, dock_items, dock_idx, oy=d)
        _draw_status_bar(s, bars, clock_str, show_top_bar=False, mask_bg=True)
        s.show()


def _popup_menu(ctx, title, options):
    s = ctx.screen
    sel = 0
    mq = Marquee()
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            mq.begin(("pop", sel))
            row_h = 24
            bh = 36 + len(options) * row_h
            by = (240 - bh) // 2
            bx, bw = 24, 192
            s.rect(bx, by, bw, bh, s.rgb(18, 22, 28), True)
            s.rect(bx, by, bw, bh, s.GREEN, False)
            _draw_fitted_center(s, title, bx + 8, by + 6, bw - 16, s.GREEN, mq=mq)
            s.rect(bx + 8, by + 24, bw - 16, 1, s.rgb(50, 56, 68), True)
            for i, opt in enumerate(options):
                label, act, style = opt[0], opt[1], opt[2]
                ry = by + 30 + i * row_h
                is_s = (i == sel)
                if style == "disabled":
                    bg = s.rgb(36, 40, 48) if is_s else s.rgb(26, 30, 38)
                    fg = s.rgb(130, 136, 148)
                elif is_s:
                    bg = s.RED if style == "danger" else s.GREEN
                    fg = s.BLACK
                else:
                    bg = s.rgb(32, 37, 46)
                    fg = s.RED if style == "danger" else s.WHITE
                s.rect(bx + 10, ry, bw - 20, 21, bg, True)
                _draw_fitted_center(s, label, bx + 14, ry + 3, bw - 28, fg, mq=(mq if is_s else None))
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e in ("b", "back"):
            return None
        elif e == "up":
            sel = (sel - 1) % len(options)
            dirty = True
        elif e == "down":
            sel = (sel + 1) % len(options)
            dirty = True
        elif e in ("a", "press"):
            if options[sel][2] == "disabled":
                continue
            return options[sel][1]

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)


def _confirm_dialog(ctx, line1, line2, ok_label="OK", danger=True):
    s = ctx.screen
    sel = 1
    mq = Marquee()
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            mq.begin(("cfm", sel))
            bx, by, bw, bh = 18, 66, 204, 108
            s.rect(bx, by, bw, bh, s.rgb(20, 24, 30), True)
            s.rect(bx, by, bw, bh, s.RED if danger else s.GREEN, False)
            _draw_fitted_center(s, line1, bx + 8, by + 12, bw - 16, s.WHITE)
            _draw_fitted_center(s, line2, bx + 8, by + 34, bw - 16, s.rgb(180, 185, 195), mq=mq)
            for i, label in enumerate((ok_label, "キャンセル")):
                rx = bx + 14 + i * 92
                ry = by + 64
                is_s = (i == sel)
                if is_s:
                    bg = (s.RED if (i == 0 and danger) else s.GREEN)
                    fg = s.BLACK
                else:
                    bg = s.rgb(36, 40, 50)
                    fg = s.WHITE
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


def _delete_app_dialog(ctx, label):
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


def _select_folder_target(ctx, cfg, exclude_idx=None, allow_new=True):
    s = ctx.screen
    items = []
    if allow_new:
        items.append(("new", "+ 新規フォルダ作成"))
    for idx, entry in enumerate(cfg["home"]):
        if isinstance(entry, dict) and idx != exclude_idx:
            items.append((idx, "%s (%d)" % (entry["name"], len(entry["apps"]))))

    if not items:
        return None

    cursor = 0
    top = 0
    visible = 5
    mq = Marquee()
    dirty = True

    while True:
        if cursor < top:
            top = cursor
        elif cursor >= top + visible:
            top = cursor - visible + 1

        if dirty and ctx.power.screen_on():
            mq.begin(("fld", cursor))
            s.clear()
            s.text("移動先フォルダを選択", 10, 6, s.GREEN, 1)
            s.rect(0, 26, 240, 1, s.rgb(50, 56, 68), True)
            for i in range(top, min(top + visible, len(items))):
                y = 34 + (i - top) * 30
                sel = (i == cursor)
                bg = s.rgb(26, 42, 34) if sel else s.rgb(22, 26, 32)
                bd = s.GREEN if sel else s.rgb(52, 58, 68)
                s.rect(10, y, 220, 25, bg, True)
                s.rect(10, y, 220, 25, bd, False)
                col = s.GREEN if sel else s.WHITE
                disp = mq.text(s, items[i][1], 204) if sel else _fit_text(s, items[i][1], 204)
                s.text(disp, 18, y + 4, col, 1)
            hint = "上下:選択 A:決定 B:戻る"
            s.text(hint, (240 - s.text_width(hint, 1)) // 2, 214, s.rgb(150, 154, 164), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e in ("b", "back"):
            return None
        elif e == "up":
            cursor = (cursor - 1) % len(items)
            dirty = True
        elif e == "down":
            cursor = (cursor + 1) % len(items)
            dirty = True
        elif e in ("a", "press"):
            return items[cursor][0]

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)


def _input_folder_name(ctx, initial=""):
    from launcher.keyboard import input_text
    ctx.input.clear()
    val = input_text(ctx, title="フォルダ名", initial=initial, max_len=12, allow_jp=True)
    ctx.input.clear()
    if val is None:
        return None
    name = val.strip()
    return name if name else "フォルダ"


def _open_album(ctx):
    try:
        from launcher import album
        album.run(ctx)
        return
    except ImportError:
        pass

    s = ctx.screen
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            s.clear()
            s.bitmap(32, 32, unhexlify(ICON_ALBUM_HEX), (s.width - 64) // 2, 54, s.GREEN, 2)
            t1 = "アルバム"
            t2 = "準備中です"
            t3 = "ボタンを押して戻る"
            s.text(t1, (s.width - s.text_width(t1, 2)) // 2, 128, s.WHITE, 2)
            s.text(t2, (s.width - s.text_width(t2, 1)) // 2, 170, s.rgb(175, 175, 175), 1)
            s.text(t3, (s.width - s.text_width(t3, 1)) // 2, 212, s.rgb(140, 140, 140), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            dirty = True
        elif e is not None:
            return
        time.sleep_ms(20)


def _format_idle(sec):
    if sec <= 0:
        return "なし"
    if sec < 60:
        return "%d秒" % sec
    if sec % 60 == 0:
        return "%d分" % (sec // 60)
    return "%d秒" % sec


def _step_idle(cur, delta):
    if cur in IDLE_OPTIONS:
        idx = IDLE_OPTIONS.index(cur)
        idx = max(0, min(len(IDLE_OPTIONS) - 1, idx + delta))
        return IDLE_OPTIONS[idx]
    for v in IDLE_OPTIONS:
        if delta > 0 and v > cur:
            return v
    if delta < 0:
        for v in reversed(IDLE_OPTIONS):
            if v < cur:
                return v
    return IDLE_OPTIONS[0] if delta < 0 else IDLE_OPTIONS[-1]


def _draw_cc_panel(ctx, sel, ntp_msg, wifi_msg, oy=0):
    s = ctx.screen
    if oy < s.height:
        ph = s.height + oy if oy < 0 else s.height
        py = 0 if oy < 0 else oy
        if ph > 0:
            s.rect(0, py, s.width, ph, s.rgb(16, 20, 26), True)

    hm = _clock_text(ctx)
    dt = _date_text(ctx)
    ty1 = 10 + oy
    if -48 < ty1 < s.height:
        s.text(hm, (s.width - s.text_width(hm, 3)) // 2, ty1, s.WHITE, 3)
    ty2 = 60 + oy
    if -16 < ty2 < s.height:
        s.text(dt, (s.width - s.text_width(dt, 1)) // 2, ty2, s.rgb(180, 185, 195), 1)

    ly = 81 + oy
    if 0 <= ly < s.height:
        s.rect(10, ly, 220, 1, s.rgb(55, 62, 74), True)

    br = ctx.power.get_brightness()
    idle_s = ctx.power.get_idle_seconds()
    if wifi_msg:
        wifi_val = wifi_msg
    elif ctx.net.connected():
        ssid = ctx.net.current_ssid() or "接続中"
        wifi_val = ssid[:10]
    else:
        wifi_val = "未接続(A再接続)"

    ntp_val = ntp_msg if ntp_msg else "Aで同期"

    rows = (
        ("明るさ", "%d%%" % br),
        ("Wi-Fi", wifi_val),
        ("NTP", ntp_val),
        ("自動スリープ", _format_idle(idle_s)),
    )

    for i, (label, val) in enumerate(rows):
        ry = 88 + i * 33 + oy
        rh = 29
        if ry + rh <= 0 or ry >= s.height:
            continue
        is_sel = (i == sel)
        bg = s.GREEN if is_sel else s.rgb(28, 33, 42)
        fg = s.BLACK if is_sel else s.WHITE
        s.rect(8, ry, 224, rh, bg, True)
        if not is_sel:
            s.rect(8, ry, 224, rh, s.rgb(52, 58, 70), False)

        s.text(label, 14, ry + 6, fg, 1)

        if i == 0:
            bx, by, bw, bh = 88, ry + 9, 84, 10
            bar_bg = s.rgb(20, 50, 26) if is_sel else s.rgb(14, 16, 22)
            bar_fg = s.BLACK if is_sel else s.GREEN
            s.rect(bx, by, bw, bh, bar_bg, True)
            fw = max(2, (bw * br) // 100)
            s.rect(bx, by, fw, bh, bar_fg, True)
            s.text(val, 226 - s.text_width(val, 1), ry + 6, fg, 1)
        elif i == 3:
            disp = "< " + val + " >" if is_sel else val
            s.text(disp, 226 - s.text_width(disp, 1), ry + 6, fg, 1)
        else:
            s.text(val, 226 - s.text_width(val, 1), ry + 6, fg, 1)

    hy = 222 + oy
    if -16 < hy < s.height:
        hint = "左右:調整 A:実行 B/下:閉じる"
        s.text(hint, (s.width - s.text_width(hint, 1)) // 2, hy, s.rgb(150, 155, 165), 1)

    ey = s.height - 2 + oy
    if 0 <= ey < s.height:
        s.rect(0, ey, s.width, 2, s.GREEN, True)


def _animate_cc(ctx, entries, index, grid, bars, clock_str, bg_lines, sel, ntp_msg, wifi_msg, opening):
    if not ctx.power.screen_on():
        return
    s = ctx.screen
    top_st = _top_status_for(s, grid, bg_lines)
    steps = CC_STEPS if opening else tuple(reversed(CC_STEPS))
    for oy in steps:
        s.clear()
        _draw_home_content(s, entries, index, grid, bg_lines, 0)
        _draw_status_bar(s, bars, clock_str, top_status=top_st)
        _draw_cc_panel(ctx, sel, ntp_msg, wifi_msg, oy=oy)
        s.show()


def _run_control_center(ctx, entries, index, grid, bars, clock_str, bg_lines, anim):
    sel = 0
    ntp_msg = ""
    wifi_msg = ""
    store = Storage("settings")

    if anim:
        _animate_cc(ctx, entries, index, grid, bars, clock_str, bg_lines, sel, ntp_msg, wifi_msg, True)

    dirty = True
    last_clk = _clock_text(ctx)
    last_tick = time.ticks_ms()

    while True:
        if dirty and ctx.power.screen_on():
            _draw_cc_panel(ctx, sel, ntp_msg, wifi_msg, oy=0)
            ctx.screen.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            last_clk = _clock_text(ctx)
            dirty = True
            continue

        if e is not None and ctx.timer.alarm_at is not None:
            ctx.timer.reset()
            dirty = True

        if e in ("b", "back"):
            break
        elif e == "up":
            if sel > 0:
                sel -= 1
                dirty = True
        elif e == "down":
            if sel < 3:
                sel += 1
                dirty = True
            else:
                break
        elif e == "left":
            if sel == 0:
                br = max(10, ctx.power.get_brightness() - 10)
                ctx.power.set_brightness(br)
                store.save("brightness", br)
                dirty = True
            elif sel == 3:
                sec = _step_idle(ctx.power.get_idle_seconds(), -1)
                ctx.power.set_idle_seconds(sec)
                store.save("idle_seconds", sec)
                dirty = True
        elif e == "right":
            if sel == 0:
                br = min(100, ctx.power.get_brightness() + 10)
                ctx.power.set_brightness(br)
                store.save("brightness", br)
                dirty = True
            elif sel == 3:
                sec = _step_idle(ctx.power.get_idle_seconds(), 1)
                ctx.power.set_idle_seconds(sec)
                store.save("idle_seconds", sec)
                dirty = True
        elif e in ("a", "press"):
            if sel == 0:
                br = ctx.power.get_brightness() + 10
                if br > 100:
                    br = 10
                ctx.power.set_brightness(br)
                store.save("brightness", br)
                dirty = True
            elif sel == 1:
                ssid = store.load("wifi_ssid", None) or getattr(config, "WIFI_SSID", "")
                pw = store.load("wifi_password", None)
                if pw is None:
                    pw = getattr(config, "WIFI_PASSWORD", "")
                if not ssid:
                    wifi_msg = "SSID未設定"
                else:
                    ctx.loading("Wi-Fi接続中...", sync=True)
                    ok = ctx.net.connect_now(ssid, pw, timeout_ms=10000)
                    wifi_msg = "接続OK" if ok else "接続失敗"
                ctx.input.clear()
                dirty = True
            elif sel == 2:
                if not ctx.net.connected():
                    ntp_msg = "Wi-Fi未接続"
                else:
                    ctx.loading("時刻同期中...", sync=True)
                    ok = ctx.net.sync_time()
                    ntp_msg = "同期OK" if ok else "同期失敗"
                ctx.input.clear()
                dirty = True
            elif sel == 3:
                cur = ctx.power.get_idle_seconds()
                if cur == IDLE_OPTIONS[-1]:
                    sec = IDLE_OPTIONS[0]
                else:
                    sec = _step_idle(cur, 1)
                ctx.power.set_idle_seconds(sec)
                store.save("idle_seconds", sec)
                dirty = True

        now = time.ticks_ms()
        if time.ticks_diff(now, last_tick) >= 1000:
            last_tick = now
            cur_clk = _clock_text(ctx)
            if cur_clk != last_clk:
                last_clk = cur_clk
                dirty = True

        time.sleep_ms(20)

    if anim:
        _animate_cc(ctx, entries, index, grid, ctx.net.wifi_bars(), _clock_text(ctx), _bg_lines(ctx), sel, ntp_msg, wifi_msg, False)
    ctx.input.clear()


def show_error(ctx, e):
    s = ctx.screen
    s.clear()
    s.text("Error", 4, 4, s.RED, 2)
    msg = str(e)[:60]
    for i in range(0, len(msg), 29):
        s.text(msg[i:i + 29], 4, 50 + (i // 29) * 18, s.WHITE, 1)
    s.text("press any button", 4, 210, s.WHITE, 1)
    s.show()
    ctx.input.clear()
    while ctx.input.poll() is None:
        time.sleep_ms(20)


def launch(mod, ctx):
    gc.collect()
    try:
        m = __import__("apps." + mod, None, None, ("run",))
        ctx.for_app(mod)
        m.run(ctx)
    except Exception as e:
        show_error(ctx, e)
    finally:
        sys.modules.pop("apps." + mod, None)
        ctx.power.keep_awake(False)
        ctx.storage = None
        gc.collect()


def loop(ctx):
    apps = scan()
    cfg, existed = _load_home_cfg()
    app_map = _sync_home_cfg(cfg, apps, existed=existed)
    home_entries = _build_home_entries(cfg, app_map)
    dock_items = _build_dock_items(cfg, app_map)

    index = 0
    folder_idx = 0
    open_folder = None
    dock_idx = 0
    in_dock = False
    swap_src = None
    dock_msg = ""
    mq = Marquee()

    anim = _anim_enabled()
    grid = _home_grid()
    bars = ctx.net.wifi_bars()
    clock_str = _clock_text(ctx)
    bg_lines = _bg_lines(ctx)
    lock.consume_unlocked()

    if anim:
        _animate_enter(ctx, home_entries, index, grid, bars, clock_str, bg_lines)
    dirty = True
    last_status_at = time.ticks_ms()

    def reload_all():
        nonlocal apps, cfg, app_map, home_entries, dock_items, index, folder_idx, open_folder, dock_idx, anim, grid
        apps = scan()
        cfg, ex = _load_home_cfg()
        app_map = _sync_home_cfg(cfg, apps, existed=ex)
        home_entries = _build_home_entries(cfg, app_map)
        dock_items = _build_dock_items(cfg, app_map)
        index = min(index, max(len(home_entries) - 1, 0))
        dock_idx = min(dock_idx, max(len(dock_items) - 1, 0))
        if open_folder is not None:
            if open_folder >= len(cfg["home"]) or not isinstance(cfg["home"][open_folder], dict):
                open_folder = None
                folder_idx = 0
            else:
                folder_idx = min(folder_idx, max(len(cfg["home"][open_folder]["apps"]) - 1, 0))
        anim = _anim_enabled()
        grid = _home_grid()
        mq.reset()

    def rebuild_views():
        nonlocal home_entries, dock_items, index, folder_idx, open_folder, dock_idx
        home_entries = _build_home_entries(cfg, app_map)
        dock_items = _build_dock_items(cfg, app_map)
        index = min(index, max(len(home_entries) - 1, 0))
        dock_idx = min(dock_idx, max(len(dock_items) - 1, 0))
        if open_folder is not None:
            if open_folder >= len(cfg["home"]) or not isinstance(cfg["home"][open_folder], dict):
                open_folder = None
                folder_idx = 0
            else:
                folder_idx = min(folder_idx, max(len(cfg["home"][open_folder]["apps"]) - 1, 0))
        mq.reset()

    while True:
        cur_folder = None
        if open_folder is not None:
            if open_folder < len(cfg["home"]) and isinstance(cfg["home"][open_folder], dict):
                cur_folder = cfg["home"][open_folder]
                cur_entries = _build_folder_entries(cur_folder, app_map)
                cur_idx = min(folder_idx, max(len(cur_entries) - 1, 0))
                folder_idx = cur_idx
                cur_folder_name = cur_folder["name"]
            else:
                open_folder = None
                folder_idx = 0
                cur_entries = home_entries
                cur_idx = index
                cur_folder_name = None
        else:
            cur_entries = home_entries
            cur_idx = index
            cur_folder_name = None

        e = ctx.input.poll()
        if e == "wake":
            bars = ctx.net.wifi_bars()
            clock_str = _clock_text(ctx)
            bg_lines = _bg_lines(ctx)
            mq.reset()
            if lock.consume_unlocked() and anim and ctx.power.screen_on():
                if not in_dock:
                    _animate_enter(ctx, cur_entries, cur_idx, grid, bars, clock_str, bg_lines, folder_name=cur_folder_name)
            dirty = True
            continue

        if e is not None and ctx.timer.alarm_at is not None:
            ctx.timer.reset()
            bg_lines = _bg_lines(ctx)
            dirty = True

        if e == "x":
            lock.notify_manual_sleep()
            ctx.power.backlight(False)
            ctx.input.clear()
            mq.reset()
            dirty = True
            time.sleep_ms(120)
            continue

        if in_dock:
            if swap_src is not None:
                if e in ("b", "back", "press"):
                    swap_src = None
                    dock_msg = ""
                    dirty = True
                elif e == "right" and dock_items:
                    dock_idx = (dock_idx + 1) % len(dock_items)
                    dirty = True
                elif e == "left" and dock_items:
                    dock_idx = (dock_idx - 1) % len(dock_items)
                    dirty = True
                elif e == "a" and dock_items:
                    if swap_src != dock_idx:
                        cfg["dock"][swap_src], cfg["dock"][dock_idx] = cfg["dock"][dock_idx], cfg["dock"][swap_src]
                        _save_home_cfg(cfg)
                        rebuild_views()
                    swap_src = None
                    dock_msg = ""
                    dirty = True
            else:
                if e in ("up", "b"):
                    in_dock = False
                    dock_msg = ""
                    mq.reset()
                    if anim and ctx.power.screen_on():
                        _animate_from_dock(ctx, home_entries, index, grid, bg_lines, dock_items, dock_idx, bars, clock_str)
                    ctx.input.clear()
                    dirty = True
                elif e == "right" and dock_items:
                    dock_idx = (dock_idx + 1) % len(dock_items)
                    dock_msg = ""
                    dirty = True
                elif e == "left" and dock_items:
                    dock_idx = (dock_idx - 1) % len(dock_items)
                    dock_msg = ""
                    dirty = True
                elif e == "a" and dock_items:
                    act = dock_items[dock_idx][0]
                    dock_msg = ""
                    mq.reset()
                    ctx.input.clear()
                    if act == "album":
                        _open_album(ctx)
                        bars = ctx.net.wifi_bars()
                        clock_str = _clock_text(ctx)
                        bg_lines = _bg_lines(ctx)
                        dirty = True
                    elif act == "sleep":
                        lock.notify_manual_sleep()
                        ctx.power.backlight(False)
                        ctx.input.clear()
                        dirty = True
                        time.sleep_ms(120)
                        continue
                    else:
                        launch(act, ctx)
                        reload_all()
                        bars = ctx.net.wifi_bars()
                        clock_str = _clock_text(ctx)
                        bg_lines = _bg_lines(ctx)
                        lock.consume_unlocked()
                        dirty = True
                elif e == "press" and dock_items:
                    act_key, act_label, _ = dock_items[dock_idx]
                    is_locked = act_key in cfg["dock_locked"]
                    opts = []
                    if len(dock_items) >= 2:
                        opts.append(("位置を入れ替え", "swap", "normal"))
                    if is_locked:
                        opts.append(("削除保護中", "locked", "disabled"))
                    else:
                        opts.append(("ドックから削除", "remove", "danger"))
                    opts.append(("閉じる", "close", "normal"))
                    ctx.input.clear()
                    res = _popup_menu(ctx, act_label, opts)
                    ctx.input.clear()
                    if res == "swap":
                        swap_src = dock_idx
                        dock_msg = ""
                    elif res == "remove":
                        if _confirm_dialog(ctx, "ドックから削除?", act_label, ok_label="削除", danger=True):
                            cfg["dock"].pop(dock_idx)
                            _save_home_cfg(cfg)
                            rebuild_views()
                            dock_msg = "削除しました"
                        ctx.input.clear()
                    mq.reset()
                    dirty = True
        else:
            total = len(cur_entries)
            if swap_src is not None:
                if e in ("b", "back", "press"):
                    swap_src = None
                    dirty = True
                elif e == "a" and total > 0:
                    if swap_src != cur_idx:
                        if open_folder is not None:
                            fapps = cfg["home"][open_folder]["apps"]
                            fapps[swap_src], fapps[cur_idx] = fapps[cur_idx], fapps[swap_src]
                            folder_idx = cur_idx
                        else:
                            cfg["home"][swap_src], cfg["home"][cur_idx] = cfg["home"][cur_idx], cfg["home"][swap_src]
                            index = cur_idx
                        _save_home_cfg(cfg)
                        rebuild_views()
                    swap_src = None
                    dirty = True
                elif total > 1:
                    if grid == 1:
                        if e == "right":
                            old = cur_idx
                            nxt = (cur_idx + 1) % total
                            if open_folder is not None:
                                folder_idx = nxt
                            else:
                                index = nxt
                            if ctx.power.screen_on():
                                if anim:
                                    _animate(ctx, cur_entries, old, nxt, 1, bars, clock_str, bg_lines, folder_name=cur_folder_name, swap_src=swap_src)
                                _draw(ctx, cur_entries, nxt, grid, bars, clock_str, bg_lines, folder_name=cur_folder_name, swap_src=swap_src, mq=mq)
                                ctx.input.clear()
                                dirty = False
                            else:
                                dirty = True
                        elif e == "left":
                            old = cur_idx
                            nxt = (cur_idx - 1) % total
                            if open_folder is not None:
                                folder_idx = nxt
                            else:
                                index = nxt
                            if ctx.power.screen_on():
                                if anim:
                                    _animate(ctx, cur_entries, old, nxt, -1, bars, clock_str, bg_lines, folder_name=cur_folder_name, swap_src=swap_src)
                                _draw(ctx, cur_entries, nxt, grid, bars, clock_str, bg_lines, folder_name=cur_folder_name, swap_src=swap_src, mq=mq)
                                ctx.input.clear()
                                dirty = False
                            else:
                                dirty = True
                    else:
                        per_page = grid * grid
                        page = cur_idx // per_page
                        local = cur_idx % per_page
                        row = local // grid
                        col = local % grid
                        total_pages = (total + per_page - 1) // per_page
                        if e == "up" and row > 0:
                            nxt = cur_idx - grid
                            if open_folder is not None:
                                folder_idx = nxt
                            else:
                                index = nxt
                            dirty = True
                        elif e == "down" and row < grid - 1 and cur_idx + grid < total:
                            nxt = cur_idx + grid
                            if open_folder is not None:
                                folder_idx = nxt
                            else:
                                index = nxt
                            dirty = True
                        elif e == "right":
                            if col < grid - 1 and cur_idx + 1 < total:
                                nxt = cur_idx + 1
                                if open_folder is not None:
                                    folder_idx = nxt
                                else:
                                    index = nxt
                                dirty = True
                            elif total_pages > 1:
                                old_page = page
                                new_page = (page + 1) % total_pages
                                target = new_page * per_page + row * grid
                                if target >= total:
                                    target = total - 1
                                if open_folder is not None:
                                    folder_idx = target
                                else:
                                    index = target
                                if ctx.power.screen_on():
                                    if anim:
                                        _animate_grid_page(ctx, cur_entries, grid, old_page, new_page, target, 1, bars, clock_str, bg_lines, folder_name=cur_folder_name, swap_src=swap_src)
                                    _draw(ctx, cur_entries, target, grid, bars, clock_str, bg_lines, folder_name=cur_folder_name, swap_src=swap_src, mq=mq)
                                    ctx.input.clear()
                                    dirty = False
                                else:
                                    dirty = True
                            else:
                                nxt = (cur_idx + 1) % total
                                if open_folder is not None:
                                    folder_idx = nxt
                                else:
                                    index = nxt
                                dirty = True
                        elif e == "left":
                            if col > 0:
                                nxt = cur_idx - 1
                                if open_folder is not None:
                                    folder_idx = nxt
                                else:
                                    index = nxt
                                dirty = True
                            elif total_pages > 1:
                                old_page = page
                                new_page = (page - 1) % total_pages
                                target = new_page * per_page + row * grid + (grid - 1)
                                if target >= total:
                                    target = total - 1
                                if open_folder is not None:
                                    folder_idx = target
                                else:
                                    index = target
                                if ctx.power.screen_on():
                                    if anim:
                                        _animate_grid_page(ctx, cur_entries, grid, old_page, new_page, target, -1, bars, clock_str, bg_lines, folder_name=cur_folder_name, swap_src=swap_src)
                                    _draw(ctx, cur_entries, target, grid, bars, clock_str, bg_lines, folder_name=cur_folder_name, swap_src=swap_src, mq=mq)
                                    ctx.input.clear()
                                    dirty = False
                                else:
                                    dirty = True
                            else:
                                nxt = (cur_idx - 1) % total
                                if open_folder is not None:
                                    folder_idx = nxt
                                else:
                                    index = nxt
                                dirty = True
            else:
                if e in ("b", "back") and open_folder is not None:
                    open_folder = None
                    folder_idx = 0
                    mq.reset()
                    dirty = True
                elif e == "press" and total > 0:
                    sel_entry = cur_entries[cur_idx]
                    kind, ref, label, _, _ = sel_entry
                    ctx.input.clear()
                    if open_folder is not None:
                        mod = ref
                        in_d = mod in cfg["dock"]
                        d_locked = mod in cfg["dock_locked"]
                        a_locked = mod in cfg["app_locked"]
                        other_folders = sum(1 for i, it in enumerate(cfg["home"]) if isinstance(it, dict) and i != open_folder)
                        opts = [("ホームへ出す", "to_home", "normal")]
                        if other_folders > 0:
                            opts.append(("別フォルダへ移動", "move_folder", "normal"))
                        if total >= 2:
                            opts.append(("位置を入れ替え", "swap", "normal"))
                        if not in_d:
                            opts.append(("ドックに追加", "dock_add", "normal"))
                        elif d_locked:
                            opts.append(("ドック保護中", "locked", "disabled"))
                        else:
                            opts.append(("ドックから削除", "dock_del", "danger"))
                        if a_locked:
                            opts.append(("アプリ削除保護中", "app_locked", "disabled"))
                        else:
                            opts.append(("アプリを削除", "app_del", "danger"))
                        opts.append(("閉じる", "close", "normal"))

                        res = _popup_menu(ctx, label, opts)
                        ctx.input.clear()
                        if res == "to_home":
                            fapps = cfg["home"][open_folder]["apps"]
                            fapps.pop(cur_idx)
                            cfg["home"].append(mod)
                            if not fapps:
                                cfg["home"].pop(open_folder)
                                open_folder = None
                                folder_idx = 0
                                index = len(cfg["home"]) - 1
                            _save_home_cfg(cfg)
                            rebuild_views()
                        elif res == "move_folder":
                            target = _select_folder_target(ctx, cfg, exclude_idx=open_folder, allow_new=False)
                            ctx.input.clear()
                            if isinstance(target, int):
                                fapps = cfg["home"][open_folder]["apps"]
                                fapps.pop(cur_idx)
                                cfg["home"][target]["apps"].append(mod)
                                if not fapps:
                                    cfg["home"].pop(open_folder)
                                    open_folder = None
                                    folder_idx = 0
                                _save_home_cfg(cfg)
                                rebuild_views()
                        elif res == "swap":
                            swap_src = cur_idx
                        elif res == "dock_add":
                            if mod not in cfg["dock"]:
                                cfg["dock"].append(mod)
                                _save_home_cfg(cfg)
                                rebuild_views()
                        elif res == "dock_del":
                            if mod in cfg["dock"] and mod not in cfg["dock_locked"]:
                                cfg["dock"].remove(mod)
                                _save_home_cfg(cfg)
                                rebuild_views()
                        elif res == "app_del":
                            choice = _delete_app_dialog(ctx, label)
                            ctx.input.clear()
                            if choice in ("app", "all"):
                                _delete_app_files(mod, choice == "all")
                                reload_all()
                    elif kind == "folder":
                        opts = [("フォルダ名を変更", "rename", "normal")]
                        if total >= 2:
                            opts.append(("位置を入れ替え", "swap", "normal"))
                        opts.append(("フォルダを解散", "dissolve", "danger"))
                        opts.append(("閉じる", "close", "normal"))

                        res = _popup_menu(ctx, label, opts)
                        ctx.input.clear()
                        if res == "rename":
                            new_name = _input_folder_name(ctx, initial=label)
                            if new_name is not None:
                                cfg["home"][ref]["name"] = new_name
                                _save_home_cfg(cfg)
                                rebuild_views()
                        elif res == "swap":
                            swap_src = cur_idx
                        elif res == "dissolve":
                            if _confirm_dialog(ctx, "フォルダを解散?", label, ok_label="解散", danger=True):
                                fapps = list(cfg["home"][ref]["apps"])
                                cfg["home"] = cfg["home"][:ref] + fapps + cfg["home"][ref + 1:]
                                _save_home_cfg(cfg)
                                rebuild_views()
                            ctx.input.clear()
                    else:
                        mod = ref
                        in_d = mod in cfg["dock"]
                        d_locked = mod in cfg["dock_locked"]
                        a_locked = mod in cfg["app_locked"]
                        opts = [("フォルダへ移動", "move_folder", "normal")]
                        if total >= 2:
                            opts.append(("位置を入れ替え", "swap", "normal"))
                        if not in_d:
                            opts.append(("ドックに追加", "dock_add", "normal"))
                        elif d_locked:
                            opts.append(("ドック保護中", "locked", "disabled"))
                        else:
                            opts.append(("ドックから削除", "dock_del", "danger"))
                        if a_locked:
                            opts.append(("アプリ削除保護中", "app_locked", "disabled"))
                        else:
                            opts.append(("アプリを削除", "app_del", "danger"))
                        opts.append(("閉じる", "close", "normal"))

                        res = _popup_menu(ctx, label, opts)
                        ctx.input.clear()
                        if res == "move_folder":
                            target = _select_folder_target(ctx, cfg, exclude_idx=None, allow_new=True)
                            ctx.input.clear()
                            if target == "new":
                                fname = _input_folder_name(ctx, initial="")
                                if fname is not None:
                                    cfg["home"][cur_idx] = {"name": fname, "apps": [mod]}
                                    _save_home_cfg(cfg)
                                    rebuild_views()
                            elif isinstance(target, int):
                                cfg["home"][target]["apps"].append(mod)
                                cfg["home"].pop(cur_idx)
                                if target > cur_idx:
                                    target -= 1
                                index = target
                                _save_home_cfg(cfg)
                                rebuild_views()
                        elif res == "swap":
                            swap_src = cur_idx
                        elif res == "dock_add":
                            if mod not in cfg["dock"]:
                                cfg["dock"].append(mod)
                                _save_home_cfg(cfg)
                                rebuild_views()
                        elif res == "dock_del":
                            if mod in cfg["dock"] and mod not in cfg["dock_locked"]:
                                cfg["dock"].remove(mod)
                                _save_home_cfg(cfg)
                                rebuild_views()
                        elif res == "app_del":
                            choice = _delete_app_dialog(ctx, label)
                            ctx.input.clear()
                            if choice in ("app", "all"):
                                _delete_app_files(mod, choice == "all")
                                reload_all()
                    mq.reset()
                    dirty = True
                elif e == "a" and total > 0:
                    sel_entry = cur_entries[cur_idx]
                    if sel_entry[0] == "folder":
                        open_folder = sel_entry[1]
                        folder_idx = 0
                        mq.reset()
                        ctx.input.clear()
                        f_entries = _build_folder_entries(cfg["home"][open_folder], app_map)
                        f_name = cfg["home"][open_folder]["name"]
                        if anim:
                            _animate_enter(ctx, f_entries, 0, grid, bars, clock_str, bg_lines, folder_name=f_name)
                        dirty = True
                    else:
                        if anim:
                            _animate_launch(ctx, cur_entries, cur_idx, grid, bars, clock_str, bg_lines, folder_name=cur_folder_name)
                        ctx.input.clear()
                        launch(sel_entry[1], ctx)
                        reload_all()
                        bars = ctx.net.wifi_bars()
                        clock_str = _clock_text(ctx)
                        bg_lines = _bg_lines(ctx)
                        lock.consume_unlocked()
                        if open_folder is not None and open_folder < len(cfg["home"]) and isinstance(cfg["home"][open_folder], dict):
                            post_entries = _build_folder_entries(cfg["home"][open_folder], app_map)
                            post_idx = folder_idx
                            post_fname = cfg["home"][open_folder]["name"]
                        else:
                            open_folder = None
                            post_entries = home_entries
                            post_idx = index
                            post_fname = None
                        if anim:
                            _animate_enter(ctx, post_entries, post_idx, grid, bars, clock_str, bg_lines, folder_name=post_fname)
                        _draw(ctx, post_entries, post_idx, grid, bars, clock_str, bg_lines, folder_name=post_fname, mq=mq)
                        ctx.input.clear()
                        dirty = False
                elif grid == 1:
                    if e == "up" and open_folder is None:
                        _run_control_center(ctx, home_entries, index, grid, bars, clock_str, bg_lines, anim)
                        bars = ctx.net.wifi_bars()
                        clock_str = _clock_text(ctx)
                        bg_lines = _bg_lines(ctx)
                        mq.reset()
                        dirty = True
                    elif e == "down" and open_folder is None:
                        in_dock = True
                        dock_msg = ""
                        mq.reset()
                        if anim and ctx.power.screen_on():
                            _animate_to_dock(ctx, home_entries, index, grid, bg_lines, dock_items, dock_idx, bars, clock_str)
                        ctx.input.clear()
                        dirty = True
                    elif e == "right" and total > 1:
                        old = cur_idx
                        nxt = (cur_idx + 1) % total
                        if open_folder is not None:
                            folder_idx = nxt
                        else:
                            index = nxt
                        if ctx.power.screen_on():
                            if anim:
                                _animate(ctx, cur_entries, old, nxt, 1, bars, clock_str, bg_lines, folder_name=cur_folder_name)
                            _draw(ctx, cur_entries, nxt, grid, bars, clock_str, bg_lines, folder_name=cur_folder_name, mq=mq)
                            ctx.input.clear()
                            dirty = False
                        else:
                            dirty = True
                    elif e == "left" and total > 1:
                        old = cur_idx
                        nxt = (cur_idx - 1) % total
                        if open_folder is not None:
                            folder_idx = nxt
                        else:
                            index = nxt
                        if ctx.power.screen_on():
                            if anim:
                                _animate(ctx, cur_entries, old, nxt, -1, bars, clock_str, bg_lines, folder_name=cur_folder_name)
                            _draw(ctx, cur_entries, nxt, grid, bars, clock_str, bg_lines, folder_name=cur_folder_name, mq=mq)
                            ctx.input.clear()
                            dirty = False
                        else:
                            dirty = True
                    elif e is not None:
                        dirty = True
                else:
                    per_page = grid * grid
                    if not total:
                        if e == "up" and open_folder is None:
                            _run_control_center(ctx, home_entries, index, grid, bars, clock_str, bg_lines, anim)
                            bars = ctx.net.wifi_bars()
                            clock_str = _clock_text(ctx)
                            bg_lines = _bg_lines(ctx)
                            mq.reset()
                            dirty = True
                        elif e == "down" and open_folder is None:
                            in_dock = True
                            dock_msg = ""
                            mq.reset()
                            if anim and ctx.power.screen_on():
                                _animate_to_dock(ctx, home_entries, index, grid, bg_lines, dock_items, dock_idx, bars, clock_str)
                            ctx.input.clear()
                            dirty = True
                    else:
                        page = cur_idx // per_page
                        local = cur_idx % per_page
                        row = local // grid
                        col = local % grid
                        total_pages = (total + per_page - 1) // per_page

                        if e == "up":
                            if row == 0:
                                if open_folder is None:
                                    _run_control_center(ctx, home_entries, index, grid, bars, clock_str, bg_lines, anim)
                                    bars = ctx.net.wifi_bars()
                                    clock_str = _clock_text(ctx)
                                    bg_lines = _bg_lines(ctx)
                                    mq.reset()
                                    dirty = True
                            else:
                                nxt = cur_idx - grid
                                if open_folder is not None:
                                    folder_idx = nxt
                                else:
                                    index = nxt
                                dirty = True
                        elif e == "down":
                            if row == grid - 1 or cur_idx + grid >= total:
                                if open_folder is None:
                                    in_dock = True
                                    dock_msg = ""
                                    mq.reset()
                                    if anim and ctx.power.screen_on():
                                        _animate_to_dock(ctx, home_entries, index, grid, bg_lines, dock_items, dock_idx, bars, clock_str)
                                    ctx.input.clear()
                                    dirty = True
                            else:
                                nxt = cur_idx + grid
                                if open_folder is not None:
                                    folder_idx = nxt
                                else:
                                    index = nxt
                                dirty = True
                        elif e == "right":
                            if col < grid - 1 and cur_idx + 1 < total:
                                nxt = cur_idx + 1
                                if open_folder is not None:
                                    folder_idx = nxt
                                else:
                                    index = nxt
                                dirty = True
                            elif total_pages > 1:
                                old_page = page
                                new_page = (page + 1) % total_pages
                                target = new_page * per_page + row * grid
                                if target >= total:
                                    target = total - 1
                                if open_folder is not None:
                                    folder_idx = target
                                else:
                                    index = target
                                if ctx.power.screen_on():
                                    if anim:
                                        _animate_grid_page(ctx, cur_entries, grid, old_page, new_page, target, 1, bars, clock_str, bg_lines, folder_name=cur_folder_name)
                                    _draw(ctx, cur_entries, target, grid, bars, clock_str, bg_lines, folder_name=cur_folder_name, mq=mq)
                                    ctx.input.clear()
                                    dirty = False
                                else:
                                    dirty = True
                            elif total > 1:
                                nxt = (cur_idx + 1) % total
                                if open_folder is not None:
                                    folder_idx = nxt
                                else:
                                    index = nxt
                                dirty = True
                        elif e == "left":
                            if col > 0:
                                nxt = cur_idx - 1
                                if open_folder is not None:
                                    folder_idx = nxt
                                else:
                                    index = nxt
                                dirty = True
                            elif total_pages > 1:
                                old_page = page
                                new_page = (page - 1) % total_pages
                                target = new_page * per_page + row * grid + (grid - 1)
                                if target >= total:
                                    target = total - 1
                                if open_folder is not None:
                                    folder_idx = target
                                else:
                                    index = target
                                if ctx.power.screen_on():
                                    if anim:
                                        _animate_grid_page(ctx, cur_entries, grid, old_page, new_page, target, -1, bars, clock_str, bg_lines, folder_name=cur_folder_name)
                                    _draw(ctx, cur_entries, target, grid, bars, clock_str, bg_lines, folder_name=cur_folder_name, mq=mq)
                                    ctx.input.clear()
                                    dirty = False
                                else:
                                    dirty = True
                            elif total > 1:
                                nxt = (cur_idx - 1) % total
                                if open_folder is not None:
                                    folder_idx = nxt
                                else:
                                    index = nxt
                                dirty = True
                        elif e is not None:
                            dirty = True

        now = time.ticks_ms()
        interval = 250 if ctx.sw.running else (500 if ctx.timer.running else 1000)
        if time.ticks_diff(now, last_status_at) >= interval:
            last_status_at = now
            new_bars = ctx.net.wifi_bars()
            new_clock = _clock_text(ctx)
            new_bg = _bg_lines(ctx)
            if new_bars != bars or new_clock != clock_str or new_bg != bg_lines:
                bars = new_bars
                clock_str = new_clock
                bg_lines = new_bg
                dirty = True

        if ctx.power.screen_on() and mq.tick():
            dirty = True

        if dirty and ctx.power.screen_on():
            if in_dock:
                _draw_dock(ctx, dock_items, dock_idx, bars, clock_str, swap_src=swap_src, msg=dock_msg, mq=mq)
            else:
                if open_folder is not None and open_folder < len(cfg["home"]) and isinstance(cfg["home"][open_folder], dict):
                    draw_entries = _build_folder_entries(cfg["home"][open_folder], app_map)
                    draw_idx = min(folder_idx, max(len(draw_entries) - 1, 0))
                    draw_fname = cfg["home"][open_folder]["name"]
                else:
                    draw_entries = home_entries
                    draw_idx = index
                    draw_fname = None
                _draw(ctx, draw_entries, draw_idx, grid, bars, clock_str, bg_lines, folder_name=draw_fname, swap_src=swap_src, mq=mq)
            dirty = False

        time.sleep_ms(20)