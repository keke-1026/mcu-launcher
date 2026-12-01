import time

NAME = "Clock"
ICON = "clock"


def draw(ctx, t):
    s = ctx.screen
    s.clear()
    if t is None:
        msg = "No time yet"
        s.text(msg, (s.width - s.text_width(msg, 2)) // 2, 110, s.WHITE, 2)
    else:
        date = "%04d-%02d-%02d" % (t[0], t[1], t[2])
        hm = "%02d:%02d" % (t[3], t[4])
        sec = "%02d" % t[5]
        s.text(date, (s.width - s.text_width(date, 2)) // 2, 50, s.WHITE, 2)
        s.text(hm, (s.width - s.text_width(hm, 3)) // 2, 100, s.GREEN, 3)
        s.text(sec, (s.width - s.text_width(sec, 2)) // 2, 160, s.WHITE, 2)
    s.show()


def run(ctx):
    ctx.power.keep_awake(True)
    last = None
    while True:
        if ctx.input.poll() == "back":
            return
        t = ctx.time.now()
        if t != last:                      # redraw only when something changed
            last = t
            draw(ctx, t)
        time.sleep_ms(20)
