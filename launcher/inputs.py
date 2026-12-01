# Buttons: read only inside poll().  UNVERIFIED on real hardware.
# Pins follow the Waveshare Pico-LCD-1.3 demo (active low). Check the wiki.
import time
from machine import Pin

DEBOUNCE_MS = 20
BACK_HOLD_MS = 600
BACK_BUTTON = "y"      # long press = "back" (provisional)
QUEUE_MAX = 8

PINS = {
    "up": 2, "down": 18, "left": 16, "right": 20, "press": 3,
    "a": 15, "b": 17, "x": 19, "y": 21,
}


class Input:
    def __init__(self, tick):
        # tick() is called on every poll(): power timer, Wi-Fi progress, etc.
        self._tick = tick
        self._pins = {n: Pin(p, Pin.IN, Pin.PULL_UP) for n, p in PINS.items()}
        self._down = {n: False for n in PINS}     # debounced state
        self._raw = {n: False for n in PINS}
        self._since = {n: 0 for n in PINS}        # when raw last changed
        self._pressed_at = {n: 0 for n in PINS}
        self._back_sent = False
        self._queue = []
        self.on_activity = None   # set by ctx: returns True if the press must be consumed

    def _push(self, name):
        if self.on_activity is not None and self.on_activity():
            return                                  # waking press: consumed
        if len(self._queue) < QUEUE_MAX:
            self._queue.append(name)

    def poll(self):
        self._tick()
        now = time.ticks_ms()
        for n, pin in self._pins.items():
            raw = pin.value() == 0
            if raw != self._raw[n]:
                self._raw[n] = raw
                self._since[n] = now
            if raw != self._down[n] and time.ticks_diff(now, self._since[n]) >= DEBOUNCE_MS:
                self._down[n] = raw
                if raw:
                    self._pressed_at[n] = now
                    if n == BACK_BUTTON:
                        self._back_sent = False
                    else:
                        self._push(n)
                elif n == BACK_BUTTON and not self._back_sent:
                    self._push(n)                   # short press fires on release
            if n == BACK_BUTTON and self._down[n] and not self._back_sent:
                if time.ticks_diff(now, self._pressed_at[n]) >= BACK_HOLD_MS:
                    self._back_sent = True
                    self._push("back")
        if self._queue:
            return self._queue.pop(0)
        return None

    def clear(self):
        self._queue = []
