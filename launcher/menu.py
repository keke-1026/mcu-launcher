# App list screen and app launching.  UNVERIFIED on real hardware.
import gc
import os
import sys
import time

APPS_DIR = "/apps"


def _read_meta(path):
    """Read NAME and ICON from the first lines of a file without importing it."""
    name = None
    icon = None
    try:
        with open(path) as f:
            for _ in range(40):
                line = f.readline()
                if not line:
                    break
                if line.startswith("NAME") and "=" in line:
                    name = _literal(line)
                elif line.startswith("ICON") and "=" in line:
                    icon = _literal(line)
    except OSError:
        pass
    return name, icon


def _literal(line):
    rest = line.split("=", 1)[1].split("#", 1)[0].strip()
    if len(rest) >= 2 and rest[0] in "\"'" and rest[-1] == rest[0]:
        return rest[1:-1]
    return None


def scan():
    apps = []
    try:
        files = sorted(os.listdir(APPS_DIR))
    except OSError:
        files = []
    for fn in files:
        if not fn.endswith(".py") or fn.startswith("_"):
            continue
        mod = fn[:-3]
        name, icon = _read_meta(APPS_DIR + "/" + fn)
        apps.append((mod, name or mod, icon))
    return apps


def _draw(ctx, apps, index, status):
    s = ctx.screen
    s.clear()
    if not apps:
        msg = "No apps"
        s.text(msg, (s.width - s.text_width(msg, 2)) // 2, 110, s.WHITE, 2)
    else:
        mod, name, icon = apps[index]
        # placeholder icon: a framed box with the first character (icons come later)
        s.rect(80, 50, 80, 80, s.WHITE)
        first = name[0]
        s.text(first, 120 - s.text_width(first, 3) // 2, 70, s.WHITE, 3)
        s.text(name, (s.width - s.text_width(name, 2)) // 2, 150, s.GREEN, 2)
        counter = "%d/%d" % (index + 1, len(apps))
        s.text(counter, (s.width - s.text_width(counter)) // 2, 200, s.WHITE, 1)
    s.text(status, 4, 4, s.WHITE, 1)
    s.show()


def show_error(ctx, e):
    s = ctx.screen
    s.clear()
    s.text("Error", 4, 4, s.RED, 2)
    msg = str(e)[:60]
    for i in range(0, len(msg), 29):
        s.text(msg[i:i + 29], 4, 50 + (i // 29) * 18, s.WHITE, 1)
    s.text("press any button", 4, 210, s.WHITE, 1)
    s.show()
    ctx.input.clear()
    while ctx.input.poll() is None:
        time.sleep_ms(20)


def launch(mod, ctx):
    gc.collect()
    try:
        m = __import__("apps." + mod, None, None, ("run",))
        ctx.for_app(mod)
        m.run(ctx)
    except Exception as e:
        show_error(ctx, e)
    finally:
        sys.modules.pop("apps." + mod, None)
        ctx.power.keep_awake(False)
        ctx.storage = None
        gc.collect()


def loop(ctx):
    apps = scan()
    index = 0
    status = ""
    dirty = True
    last_status_at = time.ticks_ms()
    while True:
        now = time.ticks_ms()
        if time.ticks_diff(now, last_status_at) >= 1000:
            last_status_at = now
            new_status = "WiFi " + ctx.net.wifi_state()
            if new_status != status:
                status = new_status
                dirty = True
        if dirty and ctx.power.screen_on():
            _draw(ctx, apps, index, status)
            dirty = False
        e = ctx.input.poll()
        if e == "right" and apps:
            index = (index + 1) % len(apps)
            dirty = True
        elif e == "left" and apps:
            index = (index - 1) % len(apps)
            dirty = True
        elif e in ("press", "a") and apps:
            ctx.input.clear()
            launch(apps[index][0], ctx)
            apps = scan()
            index = min(index, max(len(apps) - 1, 0))
            ctx.input.clear()
            dirty = True
        elif e is not None:
            dirty = True        # e.g. the screen just woke up
        time.sleep_ms(20)
