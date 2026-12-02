import time
from launcher.storage import Storage

ICON_LOADING_HEX = "00000000000000000000000007ffffe007ffffe000e0070000e0070000e0070000e0070000e0070000e0070000e0070000700e0000781e00003e7c00001ff800001ff800003e7c0000781e0000700e0000e0070000e0070000e0070000e0070000e0070000e0070000e0070007ffffe007ffffe0000000000000000000000000"
ICON_SYNC_HEX = "000000000000000000000000000000000000000000001fc000081fe000381fe000781e0000f01f0001c01f8003c01bc0038019c0030000c0070000e0070000e0070000e0070000c0030001c0039801c0039803c001f8038000f80f0000f81e0007f81c0007f8180003f800000000000000000000000000000000000000000000"
ICON_BACKSPACE_HEX = "0000000000000000000000000000000000000000001ffff0003ffff8007ffff800f0001800e0001801c000180383061807838f180703de180e01fc181c00f8181c00f8180e01fc180703de1807838f180383061801c0001800e0001800f00018007ffff8003ffff8001ffff00000000000000000000000000000000000000000"
ICON_CLOCK_HEX = "000000000000000000000000000ff000007ffe0000fc3f0001e0078003c003c0078001e00f0180f00e0180701c0180381c0180381c01803818018018180180181801c0181800e0381c0070381c0038381c001c380e0008700f0000f0070001e003c003c001e0078000fc3f00007ffe00000ff000000000000000000000000000"


class TimerState:
    def __init__(self):
        self.duration_ms = 180_000
        self.remain_ms = self.duration_ms
        self.running = False
        self.end_at = 0
        self.alarm_at = None

    def set_duration(self, ms):
        self.duration_ms = max(1000, int(ms))
        self.remain_ms = self.duration_ms
        self.running = False
        self.alarm_at = None

    def start(self):
        if self.running:
            return
        if self.remain_ms <= 0:
            self.remain_ms = self.duration_ms
        if self.remain_ms <= 0:
            return
        self.alarm_at = None
        self.running = True
        self.end_at = time.ticks_add(time.ticks_ms(), self.remain_ms)

    def pause(self):
        if not self.running:
            return
        rem = time.ticks_diff(self.end_at, time.ticks_ms())
        self.remain_ms = rem if rem > 0 else 0
        self.running = False

    def toggle(self):
        if self.running:
            self.pause()
        else:
            self.start()

    def reset(self):
        self.running = False
        self.remain_ms = self.duration_ms
        self.alarm_at = None

    def dismiss_alarm(self):
        if self.alarm_at is not None:
            self.alarm_at = None
            self.remain_ms = self.duration_ms
            return True
        return False

    def remaining_ms(self):
        if self.running:
            rem = time.ticks_diff(self.end_at, time.ticks_ms())
            return rem if rem > 0 else 0
        return self.remain_ms

    def tick(self, power):
        now = time.ticks_ms()
        if self.running:
            if time.ticks_diff(self.end_at, now) <= 0:
                self.running = False
                self.remain_ms = 0
                self.alarm_at = now
                if power is not None:
                    power.touch()
                return True
        elif self.alarm_at is not None:
            if time.ticks_diff(now, self.alarm_at) >= 30000:
                self.alarm_at = None
                self.remain_ms = self.duration_ms
        return False

    def status_text(self):
        if self.alarm_at is not None:
            return "タイマー 終了!"
        if self.running:
            sec = (self.remaining_ms() + 999) // 1000
            return "タイマー %02d:%02d" % (sec // 60, sec % 60)
        if 0 < self.remain_ms < self.duration_ms:
            sec = (self.remain_ms + 999) // 1000
            return "タイマー 停止 %02d:%02d" % (sec // 60, sec % 60)
        return None


class StopwatchState:
    def __init__(self):
        self.running = False
        self.started_at = 0
        self.elapsed_ms = 0

    def start(self):
        if self.running:
            return
        self.running = True
        self.started_at = time.ticks_ms()

    def pause(self):
        if not self.running:
            return
        self.elapsed_ms += time.ticks_diff(time.ticks_ms(), self.started_at)
        self.running = False

    def toggle(self):
        if self.running:
            self.pause()
        else:
            self.start()

    def reset(self):
        self.running = False
        self.elapsed_ms = 0

    def current_ms(self):
        if self.running:
            return self.elapsed_ms + time.ticks_diff(time.ticks_ms(), self.started_at)
        return self.elapsed_ms

    def status_text(self):
        ms = self.current_ms()
        if not self.running and ms == 0:
            return None
        total_s = ms // 1000
        m = total_s // 60
        s = total_s % 60
        d = (ms % 1000) // 100
        if self.running:
            return "SW %02d:%02d.%d" % (m, s, d)
        return "SW 停止 %02d:%02d.%d" % (m, s, d)


class Ctx:
    def __init__(self, screen, inp, net, clock, power):
        self.screen = screen
        self.input = inp
        self.net = net
        self.time = clock
        self.power = power
        self.storage = None
        self.timer = TimerState()
        self.sw = StopwatchState()
        self.boot_ms = time.ticks_ms()

    def tick(self):
        return self.timer.tick(self.power)

    def draw_overlay(self, s):
        if self.timer.alarm_at is None:
            return
        bx, by, bw, bh = 16, 48, 208, 144
        s.rect(bx, by, bw, bh, s.rgb(22, 26, 32), True)
        s.rect(bx, by, bw, bh, s.RED, False)
        s.rect(bx + 2, by + 2, bw - 4, bh - 4, s.WHITE, False)

        s.bitmap(32, 32, ICON_CLOCK_HEX, (240 - 32) // 2, by + 12, s.RED, 1)
        t1 = "タイマー終了"
        s.text(t1, (240 - s.text_width(t1, 1)) // 2, by + 52, s.WHITE, 1)

        sec = self.timer.duration_ms // 1000
        dur = "%02d:%02d" % (sec // 60, sec % 60)
        s.text(dur, (240 - s.text_width(dur, 2)) // 2, by + 76, s.GREEN, 2)

        t2 = "ボタンを押して閉じる"
        s.text(t2, (240 - s.text_width(t2, 1)) // 2, by + 116, s.rgb(170, 170, 170), 1)

    def loading(self, msg="loading...", sync=False):
        if self.power is not None:
            self.power.touch()
        s = self.screen
        s.clear()
        hex_data = ICON_SYNC_HEX if sync else ICON_LOADING_HEX
        s.bitmap(32, 32, hex_data, (s.width - 64) // 2, 68, s.WHITE, 2)
        if msg:
            s.text(msg, (s.width - s.text_width(msg, 1)) // 2, 148, s.WHITE, 1)
        s.show()

    def for_app(self, name):
        self.storage = Storage(name)
        return self