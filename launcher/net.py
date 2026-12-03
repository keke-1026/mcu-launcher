import json
import time

import network

try:
    import requests
except ImportError:
    import urequests as requests

DEFAULT_DEVICE_NAME = "MCULauncher"
JST_OFFSET = 9 * 3600
NTP_HOST = "ntp.nict.jp"
RETRY_MS = 15000
SYNC_RETRY_MS = 30000
RESYNC_MS = 24 * 3600 * 1000


def is_ascii_name(name):
    if not isinstance(name, str):
        return False
    s = name.strip()
    if not s:
        return False
    for ch in s:
        code = ord(ch)
        if code < 32 or code > 126:
            return False
    return True


def sanitize_hostname(name):
    if not is_ascii_name(name):
        return None
    out = []
    prev_dash = False
    for ch in name.strip():
        if ("a" <= ch <= "z") or ("A" <= ch <= "Z") or ("0" <= ch <= "9"):
            out.append(ch)
            prev_dash = False
        else:
            if out and not prev_dash:
                out.append("-")
                prev_dash = True
    while out and out[-1] == "-":
        out.pop()
    res = "".join(out)[:32]
    return res if res else None


class Net:
    def __init__(self, cfg, ssid=None, password=None):
        self._cfg = cfg
        self._ssid = ssid if ssid else getattr(cfg, "WIFI_SSID", "")
        self._password = password if password is not None else getattr(cfg, "WIFI_PASSWORD", "")
        self._wlan = network.WLAN(network.STA_IF)
        self._wlan.active(True)
        self._ap_paused = False
        self._last_connect = None
        self._synced_at = None
        self._last_sync_try = None
        self._timeout_s = getattr(cfg, "NET_TIMEOUT_MS", 5000) / 1000

    def set_hostname(self, name):
        host = sanitize_hostname(name)
        if not host:
            host = DEFAULT_DEVICE_NAME
        try:
            if hasattr(network, "hostname"):
                network.hostname(host)
                return host
        except Exception:
            pass
        return None

    def pause_for_ap(self):
        self._ap_paused = True
        try:
            if self._wlan.isconnected():
                self._wlan.disconnect()
                time.sleep_ms(150)
        except Exception:
            pass
        try:
            self._wlan.active(False)
        except Exception:
            pass

    def resume_from_ap(self):
        self._ap_paused = False
        try:
            self._wlan.active(True)
        except Exception:
            pass
        self._last_connect = None

    def tick(self):
        if self._ap_paused:
            return
        now = time.ticks_ms()
        if not self._wlan.isconnected():
            if not self._ssid:
                return
            if self._last_connect is None or time.ticks_diff(now, self._last_connect) >= RETRY_MS:
                self._last_connect = now
                try:
                    self._wlan.connect(self._ssid, self._password)
                except Exception:
                    pass
            return
        due = self._synced_at is None or time.ticks_diff(now, self._synced_at) >= RESYNC_MS
        if due and (self._last_sync_try is None or time.ticks_diff(now, self._last_sync_try) >= SYNC_RETRY_MS):
            self._last_sync_try = now
            self.sync_time()

    def sync_time(self):
        if not self._wlan.isconnected():
            return False
        try:
            import ntptime
            ntptime.host = NTP_HOST
            ntptime.settime()
            self._synced_at = time.ticks_ms()
            return True
        except Exception:
            return False

    def _sync_time(self):
        return self.sync_time()

    def scan_wifi(self):
        self._wlan.active(True)
        try:
            raw = self._wlan.scan()
        except Exception:
            return []
        best = {}
        for item in raw:
            try:
                ssid = item[0].decode("utf-8", "ignore").strip()
                rssi = item[3]
                auth = item[4]
                if not ssid:
                    continue
                if ssid not in best or rssi > best[ssid][0]:
                    best[ssid] = (rssi, auth)
            except Exception:
                pass
        res = [(k, v[0], v[1]) for k, v in best.items()]
        res.sort(key=lambda x: x[1], reverse=True)
        return res

    def connect_now(self, ssid, password, timeout_ms=10000):
        self._ssid = ssid
        self._password = password
        self._wlan.active(True)
        try:
            if self._wlan.isconnected():
                self._wlan.disconnect()
                time.sleep_ms(200)
            if password:
                self._wlan.connect(ssid, password)
            else:
                self._wlan.connect(ssid)
        except Exception:
            return False

        start = time.ticks_ms()
        while time.ticks_diff(time.ticks_ms(), start) < timeout_ms:
            if self._wlan.isconnected():
                self._synced_at = None
                self._last_sync_try = None
                return True
            time.sleep_ms(200)
        return False

    def current_ssid(self):
        return self._ssid

    def wifi_state(self):
        return "ok" if self._wlan.isconnected() else "off"

    def wifi_rssi(self):
        if not self._wlan.isconnected():
            return None
        try:
            rssi = self._wlan.status("rssi")
            if isinstance(rssi, int) and rssi < 0:
                return rssi
        except Exception:
            pass
        return None

    def wifi_bars(self):
        if not self._wlan.isconnected():
            return 0
        rssi = self.wifi_rssi()
        if rssi is None:
            return 1
        if rssi >= -55:
            return 4
        if rssi >= -67:
            return 3
        if rssi >= -78:
            return 2
        return 1

    def connected(self):
        return self._wlan.isconnected()

    def _call(self, method, path, data=None):
        if not self._wlan.isconnected():
            return None
        url = self._cfg.SERVER_URL + path
        headers = {"Authorization": "Bearer " + self._cfg.TOKEN,
                   "Content-Type": "application/json"}
        r = None
        try:
            body = json.dumps(data) if data is not None else None
            try:
                r = requests.request(method, url, data=body, headers=headers,
                                     timeout=self._timeout_s)
            except TypeError:
                r = requests.request(method, url, data=body, headers=headers)
            if r.status_code < 200 or r.status_code >= 300:
                return None
            return r.json()
        except Exception:
            return None
        finally:
            if r is not None:
                try:
                    r.close()
                except Exception:
                    pass

    def post_json(self, path, data):
        return self._call("POST", path, data)

    def get_json(self, path):
        return self._call("GET", path)


class Clock:
    def __init__(self, net):
        self._net = net

    def now(self):
        if self._net._synced_at is None:
            return None
        t = time.localtime(time.time() + JST_OFFSET)
        return (t[0], t[1], t[2], t[3], t[4], t[5])