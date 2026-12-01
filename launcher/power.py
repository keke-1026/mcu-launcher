# Backlight + idle timer.  UNVERIFIED on real hardware.
import time
from machine import Pin, PWM

PIN_BL = 13


class Power:
    def __init__(self, idle_seconds):
        self._pwm = PWM(Pin(PIN_BL))
        self._pwm.freq(1000)
        self._idle_ms = idle_seconds * 1000
        self._awake_app = False
        self._on = False
        self._last = time.ticks_ms()

    def backlight(self, on):
        self._on = on
        self._pwm.duty_u16(65535 if on else 0)

    def touch(self):
        """Call on any button activity. Returns True if the backlight was off
        (the press only wakes the screen and must be consumed)."""
        self._last = time.ticks_ms()
        if not self._on:
            self.backlight(True)
            return True
        return False

    def tick(self):
        if self._on and not self._awake_app:
            if time.ticks_diff(time.ticks_ms(), self._last) >= self._idle_ms:
                self.backlight(False)

    # --- app-facing API ---
    def keep_awake(self, on):
        self._awake_app = bool(on)
        if on:
            self._last = time.ticks_ms()

    def screen_on(self):
        return self._on
