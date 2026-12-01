import gc

import config
from launcher.ctx import Ctx
from launcher.display import Screen
from launcher.inputs import Input
from launcher.net import Clock, Net
from launcher.power import Power
from launcher.storage import Storage
from launcher import menu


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

    screen = Screen()
    screen.clear()
    screen.show()
    power.backlight(True)

    net = Net(config, saved_ssid, saved_pass)
    ctx = Ctx(screen, None, net, Clock(net), power)

    def tick():
        power.tick()
        net.tick()
        ctx.tick()

    inp = Input(tick)
    inp.on_activity = power.touch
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
    menu.loop(ctx)


main()