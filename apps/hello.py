import time

NAME = "Hello"
ICON = "hello"


def run(ctx):
    s = ctx.screen
    s.clear()
    msg = "Hello"
    s.text(msg, (s.width - s.text_width(msg, 2)) // 2, 110, s.WHITE, 2)
    s.show()
    while True:
        if ctx.input.poll() == "back":
            return
        time.sleep_ms(20)
