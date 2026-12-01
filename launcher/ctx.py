# Builds the ctx object handed to apps (see docs/APP_SPEC.md).
from launcher.storage import Storage


class Ctx:
    def __init__(self, screen, inp, net, clock, power):
        self.screen = screen
        self.input = inp
        self.net = net
        self.time = clock
        self.power = power
        self.storage = None

    def for_app(self, name):
        """Same ctx, with storage bound to one app."""
        self.storage = Storage(name)
        return self
