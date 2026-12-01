# MCULauncher entry point.  UNVERIFIED on real hardware.
# Boot order: screen -> config -> menu first (Wi-Fi connects in the background).
import gc

import config
from launcher.ctx import Ctx
from launcher.display import Screen
from launcher.inputs import Input
from launcher.net import Clock, Net
from launcher.power import Power
from launcher import menu


def main():
    power = Power(getattr(config, "IDLE_SECONDS", 60))
    screen = Screen()
    screen.clear()
    screen.show()
    power.backlight(True)           # only after the first frame is on the panel

    net = Net(config)

    def tick():
        power.tick()
        net.tick()

    inp = Input(tick)
    inp.on_activity = power.touch
    ctx = Ctx(screen, inp, net, Clock(net), power)

    if getattr(config, "WDT_ENABLED", False):
        # Optional and off by default. Once enabled it cannot be stopped.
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
