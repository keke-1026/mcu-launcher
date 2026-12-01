# Wi-Fi, HTTP, NTP.  UNVERIFIED on real hardware.
import json
import time

import network

try:
    import requests
except ImportError:
    import urequests as requests

JST_OFFSET = 9 * 3600
NTP_HOST = "ntp.nict.jp"
RETRY_MS = 15000
SYNC_RETRY_MS = 30000
RESYNC_MS = 24 * 3600 * 1000


class Net:
    def __init__(self, cfg):
        self._cfg = cfg
        self._wlan = network.WLAN(network.STA_IF)
        self._wlan.active(True)
        self._last_connect = None
        self._synced_at = None          # ticks_ms of last successful sync
        self._last_sync_try = None
        self._timeout_s = getattr(cfg, "NET_TIMEOUT_MS", 5000) / 1000

    # --- background work, called from poll() ---
    def tick(self):
        now = time.ticks_ms()
        if not self._wlan.isconnected():
            if self._last_connect is None or time.ticks_diff(now, self._last_connect) >= RETRY_MS:
                self._last_connect = now
                try:
                    self._wlan.connect(self._cfg.WIFI_SSID, self._cfg.WIFI_PASSWORD)
                except Exception:
                    pass
            return
        due = self._synced_at is None or time.ticks_diff(now, self._synced_at) >= RESYNC_MS
        if due and (self._last_sync_try is None or time.ticks_diff(now, self._last_sync_try) >= SYNC_RETRY_MS):
            self._last_sync_try = now
            self._sync_time()

    def _sync_time(self):
        # ntptime.settime() blocks for up to its socket timeout (about 1 s).
        try:
            import ntptime
            ntptime.host = NTP_HOST
            ntptime.settime()               # sets the RTC to UTC
            self._synced_at = time.ticks_ms()
        except Exception:
            pass

    def wifi_state(self):
        return "ok" if self._wlan.isconnected() else "off"

    # --- app-facing API (ctx.net) ---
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
            except TypeError:               # this requests build has no timeout argument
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
    """ctx.time"""

    def __init__(self, net):
        self._net = net

    def now(self):
        if self._net._synced_at is None:
            return None
        t = time.localtime(time.time() + JST_OFFSET)
        return (t[0], t[1], t[2], t[3], t[4], t[5])
