import gc
import time

try:
    import urequests as requests
except ImportError:
    import requests

from launcher.keyboard import input_text
from launcher.marquee import Marquee, fit_text
from launcher.storage import Storage

NAME = "天気"
ICON = "32x32:000000000001800000018000000180000001800002018040070180e0038001c001c7e380009ff900003ffc00007c3e0000700e0000e0070000e007007ee0077e7ee0077e00e0070000e0070000700e0000381c00003ffc00009ff90001c7e380038001c0070180e0020180400001800000018000000180000001800000000000"

ICO_SUN = (
    "00000000000000000001800000018000"
    "00018000030180c00180018000c00300"
    "0003c000000ff000001ff800003ffc00"
    "003ffc00007ffe00007ffe007c7ffe3e"
    "7c7ffe3e007ffe00007ffe00003ffc00"
    "003ffc00001ff800000ff0000003c000"
    "00c0030001800180030180c000018000"
    "00018000000180000000000000000000"
)

ICO_MOON = (
    "0000000000000000000000000003f000"
    "000ff800001ffc00003ff000007fc000"
    "007f801000ff003800ff001001fe0000"
    "01fe000001fc000001fc000001fc0000"
    "01fc000001fe000001fe000000ff0000"
    "00ff0008007f801c007fc07c003ffff8"
    "001ffff0000fffe00007ffc00001ff00"
    "00003800000000000000000000000000"
)

ICO_PARTLY = (
    "00000000000000000018000000180000"
    "0218400001008000007e000000ff0000"
    "0dffb00000ff0000007e3c000100ff00"
    "0203ff800007ffc0000fffe0003ffff0"
    "007ffff800fffffc01fffffe01ffffff"
    "01ffffff01ffffff00fffffe007ffffc"
    "00000000000000000000000000000000"
    "00000000000000000000000000000000"
)

ICO_CLOUD = (
    "00000000000000000000000000000000"
    "0000000000000000000000000001f000"
    "0007fc00000ffe00001fff00003fff80"
    "00ffffc003ffffe007fffff00ffffff8"
    "1ffffffc3ffffffc3ffffffe3ffffffe"
    "3ffffffe3ffffffe1ffffffc0ffffff8"
    "07fffff0000000000000000000000000"
    "00000000000000000000000000000000"
)

ICO_RAIN = (
    "0000000000000000000000000001f000"
    "0007fc00000ffe00001fff00003fff80"
    "00ffffc003ffffe007fffff00ffffff8"
    "1ffffffc1ffffffc1ffffffc0ffffff8"
    "07fffff0000000000000000000c0c0c0"
    "00c0c0c0018181800181818003030300"
    "00000000006060600060606000c0c0c0"
    "00c0c0c0018181800000000000000000"
)

ICO_SNOW = (
    "00000000000000000001800000018000"
    "0007e0000003c00001018080038181c0"
    "01c1838000e18700007fffe0003fffc0"
    "001fff800007e0003c1fff807e3fffc0"
    "7e3fffc03c1fff800007e000001fff80"
    "003fffc0007fffe000e1870001c18380"
    "038181c0010180800003c0000007e000"
    "00018000000180000000000000000000"
)

ICO_THUNDER = (
    "0000000000000000000000000001f000"
    "0007fc00000ffe00001fff00003fff80"
    "00ffffc003ffffe007fffff00ffffff8"
    "1ffffffc1ffffffc0ffffff807fffff0"
    "000000000003c00000078000000f0000"
    "001e0000003ff000007ff0000003c000"
    "00078000000f0000001e0000003c0000"
    "00300000000000000000000000000000"
)

ICO_FOG = (
    "00000000000000000000000000000000"
    "000000000000000000fffff000fffff0"
    "00000000000000000fffffe00fffffe0"
    "0000000000000000007ffff8007ffff8"
    "00000000000000001fffffc01fffffc0"
    "000000000000000000fffff000fffff0"
    "000000000000000007ffff0007ffff00"
    "00000000000000000000000000000000"
)

DEFAULT_LOCATIONS = [
    {"name": "御殿場", "lat": 35.3088, "lon": 138.9347},
    {"name": "東京", "lat": 35.6895, "lon": 139.6917},
    {"name": "大阪", "lat": 34.6937, "lon": 135.5023},
    {"name": "札幌", "lat": 43.0618, "lon": 141.3545},
    {"name": "那覇", "lat": 26.2124, "lon": 127.6809},
]


def _sel_bg(s):
    raw = Storage("settings").load("theme_color", "#00FF00")
    if isinstance(raw, str):
        t = raw.strip()
        if t.startswith("#"):
            t = t[1:]
        if len(t) == 6:
            try:
                r = int(t[0:2], 16)
                g = int(t[2:4], 16)
                b = int(t[4:6], 16)
                return s.rgb(max(18, r // 5), max(18, g // 5), max(18, b // 5))
            except ValueError:
                pass
    return s.rgb(18, 51, 18)


def _url_encode(text):
    out = []
    for b in text.encode("utf-8"):
        if (48 <= b <= 57) or (65 <= b <= 90) or (97 <= b <= 122) or b in (45, 46, 95, 126):
            out.append(chr(b))
        elif b == 32:
            out.append("%20")
        else:
            out.append("%%%02X" % b)
    return "".join(out)


def _http_get_json(url):
    gc.collect()
    resp = None
    try:
        try:
            resp = requests.get(url, timeout=10)
        except TypeError:
            resp = requests.get(url)
        if resp.status_code != 200:
            return None, "HTTP %d" % resp.status_code
        data = resp.json()
        return data, ""
    except Exception:
        return None, "通信エラー"
    finally:
        if resp is not None:
            try:
                resp.close()
            except Exception:
                pass
        gc.collect()


def _wmo_info(code, is_day=1):
    if code == 0:
        return ("快晴", ICO_SUN if is_day else ICO_MOON, "sun" if is_day else "moon")
    if code in (1, 2):
        return ("晴れ", ICO_PARTLY if is_day else ICO_MOON, "sun" if is_day else "moon")
    if code == 3:
        return ("曇り", ICO_CLOUD, "cloud")
    if code in (45, 48):
        return ("霧", ICO_FOG, "fog")
    if code in (51, 53, 55, 56, 57):
        return ("霧雨", ICO_RAIN, "rain")
    if code in (61, 63, 65, 66, 67):
        return ("雨", ICO_RAIN, "rain")
    if code in (71, 73, 75, 77):
        return ("雪", ICO_SNOW, "snow")
    if code in (80, 81, 82):
        return ("にわか雨", ICO_RAIN, "rain")
    if code in (85, 86):
        return ("にわか雪", ICO_SNOW, "snow")
    if code in (95, 96, 99):
        return ("雷雨", ICO_THUNDER, "thunder")
    return ("不明", ICO_CLOUD, "cloud")


def _icon_color(s, kind):
    if kind == "sun":
        return s.rgb(255, 200, 60)
    if kind == "moon":
        return s.rgb(240, 225, 130)
    if kind == "rain":
        return s.rgb(80, 175, 255)
    if kind == "snow":
        return s.rgb(210, 240, 255)
    if kind == "thunder":
        return s.rgb(255, 180, 50)
    if kind == "fog":
        return s.rgb(170, 180, 190)
    return s.rgb(210, 215, 225)


def _loc_key(loc):
    return "%.3f,%.3f" % (loc["lat"], loc["lon"])


def _load_data(ctx):
    locs = [dict(x) for x in DEFAULT_LOCATIONS]
    idx = 0
    cache = {}
    if ctx.storage is None:
        return locs, idx, cache

    saved_locs = ctx.storage.load("locations", None)
    if isinstance(saved_locs, list) and len(saved_locs) > 0:
        valid = []
        for item in saved_locs:
            if (
                isinstance(item, dict)
                and isinstance(item.get("name"), str)
                and isinstance(item.get("lat"), (int, float))
                and isinstance(item.get("lon"), (int, float))
            ):
                valid.append({
                    "name": item["name"][:14],
                    "lat": float(item["lat"]),
                    "lon": float(item["lon"]),
                })
        if valid:
            locs = valid

    saved_idx = ctx.storage.load("selected", 0)
    if isinstance(saved_idx, int) and 0 <= saved_idx < len(locs):
        idx = saved_idx

    saved_cache = ctx.storage.load("cache", None)
    if isinstance(saved_cache, dict):
        cache = saved_cache

    return locs, idx, cache


def _save_data(ctx, locs, idx, cache):
    if ctx.storage is None:
        return
    valid_keys = set(_loc_key(x) for x in locs)
    trimmed = {}
    for k, v in cache.items():
        if k in valid_keys:
            trimmed[k] = v
    ctx.storage.save("locations", locs)
    ctx.storage.save("selected", idx)
    ctx.storage.save("cache", trimmed)


def _fetch_weather(ctx, loc):
    if not ctx.net._wlan.isconnected():
        return None, "WiFi未接続です"

    url = (
        "https://api.open-meteo.com/v1/forecast"
        "?latitude=%.4f&longitude=%.4f"
        "&current=temperature_2m,apparent_temperature,relative_humidity_2m,is_day,weather_code,wind_speed_10m"
        "&hourly=temperature_2m,precipitation_probability,weather_code"
        "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
        "&wind_speed_unit=ms&timezone=auto&forecast_days=3&forecast_hours=24"
        % (loc["lat"], loc["lon"])
    )
    data, err = _http_get_json(url)
    if data is None:
        return None, err

    cur = data.get("current") or {}
    daily = data.get("daily") or {}
    hourly = data.get("hourly") or {}

    cur_time = cur.get("time", "")
    updated = cur_time[11:16] if len(cur_time) >= 16 else "--:--"

    d_times = daily.get("time") or []
    d_codes = daily.get("weather_code") or []
    d_max = daily.get("temperature_2m_max") or []
    d_min = daily.get("temperature_2m_min") or []
    d_pop = daily.get("precipitation_probability_max") or []
    days = []
    for i in range(min(3, len(d_times))):
        days.append({
            "date": d_times[i][5:10] if len(d_times[i]) >= 10 else "--/--",
            "code": int(d_codes[i]) if i < len(d_codes) and d_codes[i] is not None else 0,
            "tmax": d_max[i] if i < len(d_max) else None,
            "tmin": d_min[i] if i < len(d_min) else None,
            "pop": int(d_pop[i]) if i < len(d_pop) and d_pop[i] is not None else 0,
        })

    h_times = hourly.get("time") or []
    h_temps = hourly.get("temperature_2m") or []
    h_pops = hourly.get("precipitation_probability") or []
    h_codes = hourly.get("weather_code") or []

    start_i = 0
    if cur_time:
        cur_hour = cur_time[:13]
        for i, ht in enumerate(h_times):
            if ht[:13] >= cur_hour:
                start_i = i
                break

    hours = []
    i = start_i
    while i < len(h_times) and len(hours) < 6:
        hours.append({
            "hm": h_times[i][11:16] if len(h_times[i]) >= 16 else "--:--",
            "temp": h_temps[i] if i < len(h_temps) else None,
            "pop": int(h_pops[i]) if i < len(h_pops) and h_pops[i] is not None else 0,
            "code": int(h_codes[i]) if i < len(h_codes) and h_codes[i] is not None else 0,
        })
        i += 3

    parsed = {
        "updated": updated,
        "temp": cur.get("temperature_2m"),
        "feels": cur.get("apparent_temperature"),
        "hum": cur.get("relative_humidity_2m"),
        "wind": cur.get("wind_speed_10m"),
        "code": int(cur.get("weather_code", 0)),
        "is_day": int(cur.get("is_day", 1)),
        "days": days,
        "hours": hours,
    }
    return parsed, ""


def _search_places(ctx, query):
    if not ctx.net._wlan.isconnected():
        return None, "WiFi未接続です"
    q = query.strip()
    if len(q) < 2:
        return None, "2文字以上入力してください"
    url = (
        "https://geocoding-api.open-meteo.com/v1/search"
        "?name=%s&count=6&language=ja&format=json"
        % _url_encode(q)
    )
    data, err = _http_get_json(url)
    if data is None:
        return None, err
    res = data.get("results")
    if not isinstance(res, list) or len(res) == 0:
        return [], "候補が見つかりません"
    out = []
    for item in res:
        lat = item.get("latitude")
        lon = item.get("longitude")
        name = item.get("name")
        if not isinstance(name, str) or lat is None or lon is None:
            continue
        admin = item.get("admin1") or ""
        cc = item.get("country_code") or ""
        sub = admin if admin else cc
        if admin and cc and cc != "JP":
            sub = "%s, %s" % (admin, cc)
        out.append({
            "name": name[:14],
            "sub": sub[:24],
            "lat": float(lat),
            "lon": float(lon),
        })
    return out, ""


def _fetch_ip_location(ctx):
    if not ctx.net._wlan.isconnected():
        return None, "WiFi未接続です"
    data, err = _http_get_json("http://ip-api.com/json/?fields=status,lat,lon,city")
    if data is None:
        return None, err
    if data.get("status") != "success":
        return None, "IP測位に失敗しました"
    lat = data.get("lat")
    lon = data.get("lon")
    if lat is None or lon is None:
        return None, "座標取得失敗"
    city = data.get("city") or "現在地"
    return {"name": str(city)[:14], "lat": float(lat), "lon": float(lon)}, ""


def _fmt_temp(v, dec=1):
    if v is None:
        return "--"
    if dec == 0:
        return "%d" % int(round(v))
    return "%.1f" % v


def _draw_header(s, loc_name, idx, total, right_txt, mq=None):
    rw = s.text_width(right_txt, 1) if right_txt else 0
    cnt_s = " (%d/%d)" % (idx + 1, total)
    cw = s.text_width(cnt_s, 1)
    avail = 232 - 8 - (rw + 6 if rw else 0) - cw
    name_max_w = max(32, avail)
    disp_name = mq.text(s, loc_name, name_max_w) if mq is not None else fit_text(s, loc_name, name_max_w)
    s.text(disp_name + cnt_s, 8, 5, s.GREEN, 1)
    if right_txt:
        s.text(right_txt, 232 - rw, 5, s.rgb(160, 160, 160), 1)
    s.rect(0, 24, 240, 1, s.rgb(50, 50, 50), True)


def _draw_main(s, loc, idx, total, wdata, msg, mq=None):
    s.clear()
    if mq is not None:
        mq.begin(("w_main", 0, idx, loc["name"]))
    updated = wdata.get("updated", "--:--") if wdata else "--:--"
    _draw_header(s, loc["name"], idx, total, updated, mq=mq)

    if not wdata:
        t1 = "データ未取得"
        t2 = "Xボタンで最新天気を取得"
        s.text(t1, (240 - s.text_width(t1, 1)) // 2, 86, s.WHITE, 1)
        s.text(t2, (240 - s.text_width(t2, 1)) // 2, 112, s.rgb(160, 160, 160), 1)
    else:
        label, ico_hex, kind = _wmo_info(wdata.get("code", 0), wdata.get("is_day", 1))
        ico_col = _icon_color(s, kind)
        s.bitmap(32, 32, ico_hex, 14, 34, ico_col, 2)

        temp_str = _fmt_temp(wdata.get("temp"), 1)
        tx = 90
        s.text(temp_str, tx, 32, s.WHITE, 2)
        tw = s.text_width(temp_str, 2)
        s.text("℃", tx + tw + 2, 46, s.rgb(190, 190, 190), 1)

        s.text(label, 92, 68, ico_col, 1)

        hum = wdata.get("hum")
        wind = wdata.get("wind")
        sub = "湿%s%% 風%sm" % (
            ("%d" % int(hum)) if hum is not None else "--",
            ("%.1f" % wind) if wind is not None else "--",
        )
        s.text(sub, 92, 88, s.rgb(170, 175, 185), 1)

        s.rect(8, 108, 224, 1, s.rgb(45, 50, 58), True)

        day_labels = ("今日", "明日", "明後日")
        days = wdata.get("days") or []
        for i in range(min(3, len(days))):
            d = days[i]
            y = 115 + i * 24
            dl = day_labels[i] if i < 2 else d.get("date", "--/--")
            w_name, _, d_kind = _wmo_info(d.get("code", 0), 1)
            s.text(dl, 10, y, s.WHITE, 1)
            s.text(w_name[:4], 60, y, _icon_color(s, d_kind), 1)

            hi = _fmt_temp(d.get("tmax"), 0)
            lo = _fmt_temp(d.get("tmin"), 0)
            x_t = 128
            s.text(hi, x_t, y, s.rgb(255, 130, 100), 1)
            x_t += s.text_width(hi, 1)
            s.text("/", x_t, y, s.rgb(130, 130, 140), 1)
            x_t += s.text_width("/", 1)
            s.text(lo, x_t, y, s.rgb(110, 185, 255), 1)

            pop_str = "%d%%" % int(d.get("pop", 0))
            s.text(pop_str, 230 - s.text_width(pop_str, 1), y, s.rgb(100, 190, 255), 1)

    if msg:
        s.text(msg, (240 - s.text_width(msg, 1)) // 2, 186, s.GREEN, 1)

    h1 = "左右:地点 A:時間別 X:更新"
    h2 = "B:地点メニュー Y長押:終了"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 203, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 220, s.rgb(150, 150, 150), 1)
    s.show()


def _draw_hourly(s, loc, idx, total, wdata, msg, mq=None):
    s.clear()
    if mq is not None:
        mq.begin(("w_main", 1, idx, loc["name"]))
    _draw_header(s, loc["name"], idx, total, "時間別", mq=mq)

    if not wdata:
        t1 = "データ未取得"
        s.text(t1, (240 - s.text_width(t1, 1)) // 2, 100, s.WHITE, 1)
    else:
        feels = _fmt_temp(wdata.get("feels"), 1)
        hum = wdata.get("hum")
        wind = wdata.get("wind")
        info = "体感%s℃ 湿%s%% 風%sm" % (
            feels,
            ("%d" % int(hum)) if hum is not None else "--",
            ("%.1f" % wind) if wind is not None else "--",
        )
        s.rect(8, 29, 224, 21, s.rgb(26, 30, 38), True)
        s.text(info, (240 - s.text_width(info, 1)) // 2, 31, s.rgb(200, 205, 215), 1)

        hours = wdata.get("hours") or []
        for i in range(min(6, len(hours))):
            h = hours[i]
            y = 56 + i * 21
            w_name, _, h_kind = _wmo_info(h.get("code", 0), 1)
            s.text(h.get("hm", "--:--"), 10, y, s.WHITE, 1)
            s.text(w_name[:4], 66, y, _icon_color(s, h_kind), 1)
            t_str = _fmt_temp(h.get("temp"), 1) + "℃"
            s.text(t_str, 134, y, s.WHITE, 1)
            p_str = "%d%%" % int(h.get("pop", 0))
            s.text(p_str, 230 - s.text_width(p_str, 1), y, s.rgb(100, 190, 255), 1)

    if msg:
        s.text(msg, (240 - s.text_width(msg, 1)) // 2, 186, s.GREEN, 1)

    h1 = "左右:地点 A:3日予報 X:更新"
    h2 = "B:地点メニュー Y長押:終了"
    s.text(h1, (240 - s.text_width(h1, 1)) // 2, 203, s.rgb(150, 150, 150), 1)
    s.text(h2, (240 - s.text_width(h2, 1)) // 2, 220, s.rgb(150, 150, 150), 1)
    s.show()


def _pick_search_result(ctx, results, hl_bg):
    s = ctx.screen
    cursor = 0
    mq = Marquee()
    dirty = True
    while True:
        if dirty and ctx.power.screen_on():
            mq.begin(("w_pick", cursor))
            s.clear()
            s.text("検索結果を選択", 10, 6, s.GREEN, 1)
            cnt = "%d件" % len(results)
            s.text(cnt, 230 - s.text_width(cnt, 1), 6, s.rgb(160, 160, 160), 1)
            s.rect(0, 25, 240, 1, s.rgb(50, 50, 50), True)

            per_page = 4
            top = (cursor // per_page) * per_page
            for i in range(top, min(top + per_page, len(results))):
                item = results[i]
                y = 32 + (i - top) * 40
                sel = (i == cursor)
                if sel:
                    s.rect(6, y - 2, 228, 36, hl_bg, True)
                n_disp = mq.text(s, item["name"], 216) if sel else fit_text(s, item["name"], 216)
                s.text(n_disp, 12, y, s.GREEN if sel else s.WHITE, 1)
                if item["sub"]:
                    s_disp = mq.text(s, item["sub"], 216) if sel else fit_text(s, item["sub"], 216)
                    s.text(s_disp, 12, y + 17, s.rgb(170, 175, 185), 1)

            h1 = "上下:選択 A:追加"
            h2 = "B / Y長押:戻る"
            s.text(h1, (240 - s.text_width(h1, 1)) // 2, 202, s.rgb(150, 150, 150), 1)
            s.text(h2, (240 - s.text_width(h2, 1)) // 2, 219, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e in ("back", "b"):
            return None
        elif e == "up":
            cursor = (cursor - 1) % len(results)
            dirty = True
        elif e == "down":
            cursor = (cursor + 1) % len(results)
            dirty = True
        elif e in ("a", "press"):
            r = results[cursor]
            return {"name": r["name"], "lat": r["lat"], "lon": r["lon"]}

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)


def _manual_add_location(ctx):
    ctx.input.clear()
    name = input_text(ctx, title="地点名", initial="", max_len=14, allow_jp=True)
    ctx.input.clear()
    if name is None or not name.strip():
        return None, ""
    lat_s = input_text(ctx, title="緯度", initial="", max_len=12, allow_jp=False)
    ctx.input.clear()
    if lat_s is None:
        return None, ""
    lon_s = input_text(ctx, title="経度", initial="", max_len=12, allow_jp=False)
    ctx.input.clear()
    if lon_s is None:
        return None, ""
    try:
        lat = float(lat_s.strip())
        lon = float(lon_s.strip())
        if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
            return None, "座標が範囲外です"
    except ValueError:
        return None, "数値が正しくありません"
    return {"name": name.strip()[:14], "lat": lat, "lon": lon}, ""


def _add_or_select_loc(locs, new_loc):
    nk = _loc_key(new_loc)
    for i, item in enumerate(locs):
        if _loc_key(item) == nk:
            locs[i] = new_loc
            return i
    locs.append(new_loc)
    return len(locs) - 1


def _location_menu(ctx, locs, idx, hl_bg):
    s = ctx.screen
    opts = (
        "場所を検索して追加",
        "IPから現在地を追加",
        "緯度・経度を手入力",
        "現在の地点を削除",
    )
    cursor = 0
    msg = ""
    mq = Marquee()
    dirty = True

    while True:
        if dirty and ctx.power.screen_on():
            cur_name = locs[idx]["name"]
            mq.begin(("w_menu", idx, cur_name))
            s.clear()
            s.text("地点メニュー", 10, 6, s.GREEN, 1)
            max_w = 114
            if s.text_width(cur_name, 1) <= max_w:
                s.text(cur_name, 230 - s.text_width(cur_name, 1), 6, s.rgb(160, 160, 160), 1)
            else:
                s.text(mq.text(s, cur_name, max_w), 230 - max_w, 6, s.rgb(160, 160, 160), 1)
            s.rect(0, 25, 240, 1, s.rgb(50, 50, 50), True)

            for i, label in enumerate(opts):
                y = 40 + i * 32
                sel = (i == cursor)
                if sel:
                    s.rect(8, y - 4, 224, 24, hl_bg, True)
                col = s.RED if i == 3 else (s.GREEN if sel else s.WHITE)
                s.text(label, 14, y, col, 1)

            if msg:
                s.text(msg, (240 - s.text_width(msg, 1)) // 2, 178, s.GREEN, 1)

            h1 = "上下:選択 A:実行"
            h2 = "B / Y長押:戻る"
            s.text(h1, (240 - s.text_width(h1, 1)) // 2, 202, s.rgb(150, 150, 150), 1)
            s.text(h2, (240 - s.text_width(h2, 1)) // 2, 219, s.rgb(150, 150, 150), 1)
            s.show()
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e in ("back", "b"):
            return idx, False, ""
        elif e == "up":
            cursor = (cursor - 1) % len(opts)
            msg = ""
            dirty = True
        elif e == "down":
            cursor = (cursor + 1) % len(opts)
            msg = ""
            dirty = True
        elif e in ("a", "press"):
            if cursor == 0:
                ctx.input.clear()
                q = input_text(ctx, title="場所検索", initial="", max_len=32, allow_jp=False)
                ctx.input.clear()
                if q is not None and q.strip():
                    ctx.loading("searching...", sync=False)
                    results, err = _search_places(ctx, q)
                    ctx.input.clear()
                    if err:
                        msg = err
                    elif results:
                        picked = _pick_search_result(ctx, results, hl_bg)
                        ctx.input.clear()
                        if picked is not None:
                            new_idx = _add_or_select_loc(locs, picked)
                            return new_idx, True, "地点を追加しました"
            elif cursor == 1:
                ctx.loading("locating...", sync=False)
                loc, err = _fetch_ip_location(ctx)
                ctx.input.clear()
                if err:
                    msg = err
                elif loc is not None:
                    new_idx = _add_or_select_loc(locs, loc)
                    return new_idx, True, "IP現在地を追加"
            elif cursor == 2:
                loc, err = _manual_add_location(ctx)
                if err:
                    msg = err
                elif loc is not None:
                    new_idx = _add_or_select_loc(locs, loc)
                    return new_idx, True, "座標を追加しました"
            elif cursor == 3:
                if len(locs) <= 1:
                    msg = "最後の1件は削除不可"
                else:
                    locs.pop(idx)
                    if idx >= len(locs):
                        idx = len(locs) - 1
                    return idx, False, "地点を削除しました"
            mq.reset()
            dirty = True

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)


def run(ctx):
    s = ctx.screen
    hl_bg = _sel_bg(s)
    locs, idx, cache = _load_data(ctx)
    page = 0
    msg = ""
    mq = Marquee()
    dirty = True

    key = _loc_key(locs[idx])
    if key not in cache and ctx.net._wlan.isconnected():
        ctx.loading("loading...", sync=False)
        wdata, err = _fetch_weather(ctx, locs[idx])
        ctx.input.clear()
        if wdata is not None:
            cache[key] = wdata
            _save_data(ctx, locs, idx, cache)
        else:
            msg = err

    while True:
        loc = locs[idx]
        wdata = cache.get(_loc_key(loc))

        if dirty and ctx.power.screen_on():
            if page == 0:
                _draw_main(s, loc, idx, len(locs), wdata, msg, mq=mq)
            else:
                _draw_hourly(s, loc, idx, len(locs), wdata, msg, mq=mq)
            dirty = False

        e = ctx.input.poll()
        if e == "wake":
            mq.reset()
            dirty = True
        elif e == "back":
            _save_data(ctx, locs, idx, cache)
            return
        elif e == "left":
            idx = (idx - 1) % len(locs)
            msg = ""
            _save_data(ctx, locs, idx, cache)
            dirty = True
        elif e == "right":
            idx = (idx + 1) % len(locs)
            msg = ""
            _save_data(ctx, locs, idx, cache)
            dirty = True
        elif e in ("a", "press"):
            page = 1 - page
            msg = ""
            dirty = True
        elif e == "x":
            ctx.loading("loading...", sync=False)
            new_w, err = _fetch_weather(ctx, locs[idx])
            ctx.input.clear()
            if new_w is not None:
                cache[_loc_key(locs[idx])] = new_w
                _save_data(ctx, locs, idx, cache)
                msg = "更新しました"
            else:
                msg = err
            mq.reset()
            dirty = True
        elif e == "b":
            ctx.input.clear()
            new_idx, should_fetch, m = _location_menu(ctx, locs, idx, hl_bg)
            ctx.input.clear()
            idx = new_idx
            msg = m
            if should_fetch:
                ctx.loading("loading...", sync=False)
                new_w, err = _fetch_weather(ctx, locs[idx])
                ctx.input.clear()
                if new_w is not None:
                    cache[_loc_key(locs[idx])] = new_w
                elif err:
                    msg = err
            _save_data(ctx, locs, idx, cache)
            mq.reset()
            dirty = True

        if ctx.power.screen_on() and mq.tick():
            dirty = True
        time.sleep_ms(15)