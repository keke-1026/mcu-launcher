import time
from machine import Pin

DEBOUNCE_MS = 20
BACK_HOLD_MS = 600
BACK_BUTTON = "y"
QUEUE_MAX = 8
REPEAT_KEYS = ("up", "down", "left", "right")
REPEAT_DELAY_MS = 550
REPEAT_INTERVAL_MS = 130

PINS = {
    "up": 2, "down": 18, "left": 16, "right": 20, "press": 3,
    "a": 15, "b": 17, "x": 19, "y": 21,
}


class Input:
    def __init__(self, tick):
        self._tick = tick
        self._pins = {n: Pin(p, Pin.IN, Pin.PULL_UP) for n, p in PINS.items()}
        self._down = {n: False for n in PINS}
        self._raw = {n: False for n in PINS}
        self._since = {n: 0 for n in PINS}
        self._pressed_at = {n: 0 for n in PINS}
        self._next_repeat = {n: 0 for n in REPEAT_KEYS}
        self._back_sent = False
        self._queue = []
        self.on_activity = None
        self.on_screenshot = None

    def _push(self, name):
        if self.on_activity is not None and self.on_activity():
            return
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
                    elif n == "a" and self._down[BACK_BUTTON] and not self._back_sent:
                        self._back_sent = True
                        if self.on_screenshot is not None:
                            self.on_screenshot()
                            return None
                    else:
                        if n in REPEAT_KEYS:
                            self._next_repeat[n] = time.ticks_add(now, REPEAT_DELAY_MS)
                        self._push(n)
                else:
                    if n in REPEAT_KEYS and self._queue:
                        self._queue = [k for k in self._queue if k != n]
                    elif n == BACK_BUTTON and not self._back_sent:
                        self._push(n)
            if n == BACK_BUTTON and self._down[n] and not self._back_sent:
                if time.ticks_diff(now, self._pressed_at[n]) >= BACK_HOLD_MS:
                    self._back_sent = True
                    self._push("back")
            elif n in REPEAT_KEYS and self._down[n]:
                if time.ticks_diff(now, self._next_repeat[n]) >= 0:
                    self._next_repeat[n] = time.ticks_add(now, REPEAT_INTERVAL_MS)
                    if n not in self._queue:
                        self._push(n)
        if self._queue:
            return self._queue.pop(0)
        return None

    def clear(self):
        self._queue = []
        now = time.ticks_ms()
        for n in REPEAT_KEYS:
            if self._down[n]:
                self._next_repeat[n] = time.ticks_add(now, REPEAT_DELAY_MS)