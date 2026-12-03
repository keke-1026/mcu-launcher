import gc
import time

import config
from launcher.ctx import Ctx
from launcher.display import Screen
from launcher.inputs import Input
from launcher.net import Clock, DEFAULT_DEVICE_NAME, Net
from launcher.power import Power
from launcher.storage import Storage
from launcher import lock, menu, screenshot


def _apply_theme(screen, hex_code):
    if not isinstance(hex_code, str):
        return
    t = hex_code.strip()
    if t.startswith("#"):
        t = t[1:]
    if len(t) != 6:
        return
    for ch in t:
        if ch not in "0123456789abcdefABCDEF":
            return
    screen.GREEN = screen.rgb(int(t[0:2], 16), int(t[2:4], 16), int(t[4:6], 16))


def main():
    power = Power(getattr(config, "IDLE_SECONDS", 60))
    cfg_store = Storage("settings")
    saved_br = cfg_store.load("brightness", None)
    if isinstance(saved_br, int):
        power.set_brightness(saved_br)
    saved_idle = cfg_store.load("idle_seconds", None)
    if isinstance(saved_idle, int):
        power.set_idle_seconds(saved_idle)
    saved_ssid = cfg_store.load("wifi_ssid", None)
    saved_pass = cfg_store.load("wifi_password", None)
    saved_theme = cfg_store.load("theme_color", "#00FF00")
    saved_device_name = cfg_store.load("device_name", DEFAULT_DEVICE_NAME)
    lock.set_auto_sleep_lock(cfg_store.load("auto_sleep_lock", True))

    screen = Screen()
    _apply_theme(screen, saved_theme)
    screen.clear()
    screen.show()
    power.backlight(True)

    net = Net(config, saved_ssid, saved_pass)
    net.set_hostname(saved_device_name)
    ctx = Ctx(screen, None, net, Clock(net), power)
    screen.overlay = ctx.draw_overlay

    def tick():
        power.tick()
        net.tick()
        lock.sync_screen_state(ctx)
        if not power.screen_on() and lock.is_locked() and ctx.timer.running:
            if time.ticks_diff(ctx.timer.end_at, time.ticks_ms()) <= 0:
                lock.prepare_wake(ctx)
        if ctx.tick():
            screen.show()
            lock.sync_screen_state(ctx)

    def on_activity():
        lock.sync_screen_state(ctx)
        was_locked = lock.is_locked()
        lock.prepare_wake(ctx)
        woke = power.touch()
        lock.sync_screen_state(ctx)
        if ctx.timer.dismiss_alarm():
            if lock.is_locked():
                lock.draw_login_screen(ctx)
            elif len(inp._queue) < 8:
                inp._queue.append("wake")
            return True
        if (was_locked and not lock.is_unlocking()) or woke:
            if len(inp._queue) < 8:
                inp._queue.append("wake")
            return True
        return False

    def on_screenshot():
        if not power.screen_on():
            return
        power.touch()
        screenshot.capture(ctx)

    inp = Input(tick)
    inp.on_activity = on_activity
    inp.on_screenshot = on_screenshot
    orig_poll = inp.poll
    lock.set_raw_poll(orig_poll)

    def safe_poll():
        ev = orig_poll()
        lock.sync_screen_state(ctx)
        if lock.is_locked() and power.screen_on() and not lock.is_unlocking():
            lock.require_unlock(ctx, already_drawn=True)
            return "wake"
        return ev

    inp.poll = safe_poll
    ctx.input = inp

    if getattr(config, "WDT_ENABLED", False):
        from machine import WDT
        wdt = WDT(timeout=8000)
        inner = tick

        def tick():
            inner()
            wdt.feed()
        inp._tick = tick

    gc.collect()
    lock.require_unlock(ctx)
    menu.loop(ctx)


main()