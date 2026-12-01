import time

NAME = "Send"
ICON = "message"
PRESETS = ["Home", "On my way", "Thanks"]


def draw(ctx, index):
    s = ctx.screen
    s.clear()
    for i, p in enumerate(PRESETS):
        color = s.GREEN if i == index else s.WHITE
        s.text(p, 20, 40 + i * 40, color, 2)
    s.show()


def draw_message(ctx, msg):
    s = ctx.screen
    s.clear()
    s.text(msg, (s.width - s.text_width(msg, 2)) // 2, 110, s.WHITE, 2)
    s.show()


def run(ctx):
    index = 0
    result_until = None
    draw(ctx, index)
    while True:
        e = ctx.input.poll()
        if e == "back":
            return

        if result_until is not None:
            if time.ticks_diff(time.ticks_ms(), result_until) >= 0:
                result_until = None
                draw(ctx, index)
        elif e == "down":
            index = (index + 1) % len(PRESETS)
            draw(ctx, index)
        elif e == "up":
            index = (index - 1) % len(PRESETS)
            draw(ctx, index)
        elif e == "press":
            draw_message(ctx, "Sending...")
            res = ctx.net.post_json("/send", {"text": PRESETS[index]})
            draw_message(ctx, "OK" if res is not None else "NG")
            result_until = time.ticks_add(time.ticks_ms(), 800)

        time.sleep_ms(20)
