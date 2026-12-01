import time
from machine import Pin, PWM

PIN_BL = 13


class Power:
    def __init__(self, idle_seconds):
        self._pwm = PWM(Pin(PIN_BL))
        self._pwm.freq(1000)
        self._idle_ms = max(0, int(idle_seconds)) * 1000
        self._awake_app = False
        self._on = False
        self._brightness = 100
        self._last = time.ticks_ms()

    def _apply_pwm(self):
        duty = int(65535 * self._brightness // 100) if self._on else 0
        self._pwm.duty_u16(duty)

    def backlight(self, on):
        self._on = bool(on)
        self._apply_pwm()

    def set_brightness(self, pct):
        self._brightness = max(10, min(100, int(pct)))
        self._apply_pwm()

    def get_brightness(self):
        return self._brightness

    def set_idle_seconds(self, seconds):
        self._idle_ms = max(0, int(seconds)) * 1000
        self._last = time.ticks_ms()

    def get_idle_seconds(self):
        return self._idle_ms // 1000

    def touch(self):
        self._last = time.ticks_ms()
        if not self._on:
            self.backlight(True)
            return True
        return False

    def tick(self):
        if self._on and not self._awake_app and self._idle_ms > 0:
            if time.ticks_diff(time.ticks_ms(), self._last) >= self._idle_ms:
                self.backlight(False)

    def keep_awake(self, on):
        self._awake_app = bool(on)
        if on:
            self._last = time.ticks_ms()

    def screen_on(self):
        return self._on