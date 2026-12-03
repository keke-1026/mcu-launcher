import gc
import os
import time

SHOTS_DIR = "/shots"
MAX_SHOTS = 9
FRAME_BYTES = 240 * 240 * 2
MIN_FREE_BYTES = FRAME_BYTES + 16384
BANNER_H = 24
BANNER_BYTES = 240 * BANNER_H * 2
CHUNK_SIZE = 4096


def _ensure_dir():
    try:
        os.mkdir(SHOTS_DIR)
    except OSError:
        pass


def list_shots():
    try:
        files = os.listdir(SHOTS_DIR)
    except OSError:
        return []
    shots = []
    for fn in files:
        if fn.endswith(".rgb") and not fn.startswith("_"):
            shots.append(fn)
    shots.sort()
    return shots


def delete_shot(filename):
    try:
        os.remove(SHOTS_DIR + "/" + filename)
        return True
    except OSError:
        return False


def _has_free_space():
    try:
        st = os.statvfs("/")
        return st[0] * st[3] >= MIN_FREE_BYTES
    except Exception:
        return True


def _next_filename(ctx, existing):
    existing_set = set(existing)
    t = ctx.time.now() if ctx.time is not None else None
    if t is not None:
        base = "%04d%02d%02d_%02d%02d%02d" % (t[0], t[1], t[2], t[3], t[4], t[5])
        name = base + ".rgb"
        if name not in existing_set:
            return name
        for i in range(1, 100):
            name = "%s_%d.rgb" % (base, i)
            if name not in existing_set:
                return name
    n = 1
    for fn in existing:
        if fn.startswith("shot_") and fn.endswith(".rgb"):
            try:
                v = int(fn[5:-4])
                if v >= n:
                    n = v + 1
            except ValueError:
                pass
    while True:
        name = "shot_%04d.rgb" % n
        if name not in existing_set:
            return name
        n += 1


def _draw_banner(s, msg, accent):
    s.rect(0, 0, s.width, BANNER_H, s.rgb(18, 22, 28), True)
    s.rect(0, BANNER_H - 2, s.width, 2, accent, True)
    x = (s.width - s.text_width(msg, 1)) // 2
    s.text(msg, x, 3, s.WHITE, 1)
    s.show_rows(0, BANNER_H)


def _write_frame(path, saved_top, buf):
    mv = memoryview(buf)
    with open(path, "wb") as f:
        f.write(saved_top)
        pos = BANNER_BYTES
        end = FRAME_BYTES
        while pos < end:
            nxt = pos + CHUNK_SIZE
            if nxt > end:
                nxt = end
            f.write(mv[pos:nxt])
            pos = nxt


def capture(ctx):
    s = ctx.screen
    gc.collect()
    try:
        saved_top = bytearray(s._buf[:BANNER_BYTES])
    except MemoryError:
        gc.collect()
        return False

    try:
        _ensure_dir()
        shots = list_shots()
        if len(shots) >= MAX_SHOTS:
            _draw_banner(s, "容量いっぱい (%d/%d)" % (len(shots), MAX_SHOTS), s.RED)
            time.sleep_ms(750)
            return False

        if not _has_free_space():
            _draw_banner(s, "空き容量が足りません", s.RED)
            time.sleep_ms(750)
            return False

        _draw_banner(s, "スクショ保存中...", s.WHITE)

        fn = _next_filename(ctx, shots)
        tmp_path = SHOTS_DIR + "/_tmp.rgb"
        dst_path = SHOTS_DIR + "/" + fn
        try:
            _write_frame(tmp_path, saved_top, s._buf)
            os.rename(tmp_path, dst_path)
        except Exception:
            try:
                os.remove(tmp_path)
            except OSError:
                pass
            _draw_banner(s, "スクショ保存失敗", s.RED)
            time.sleep_ms(750)
            return False

        _draw_banner(s, "スクショ保存 (%d/%d)" % (len(shots) + 1, MAX_SHOTS), s.GREEN)
        time.sleep_ms(650)
        return True
    finally:
        memoryview(s._buf)[:BANNER_BYTES] = saved_top
        s.show_rows(0, BANNER_H)
        saved_top = None
        gc.collect()