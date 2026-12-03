import framebuf
import struct
import time
from machine import Pin, SPI

try:
    from binascii import unhexlify
except ImportError:
    from ubinascii import unhexlify

W = 240
H = 240

PIN_DC = 8
PIN_CS = 9
PIN_SCK = 10
PIN_MOSI = 11
PIN_RST = 12

FONT_PATH = "/assets/font.bin"
FONT_MAGIC = b"P2F1"


def _swap(c):
    return ((c & 0xFF) << 8) | (c >> 8)


class Screen:
    width = W
    height = H

    def __init__(self):
        self._spi = SPI(1, baudrate=40_000_000, polarity=1, phase=1,
                        sck=Pin(PIN_SCK), mosi=Pin(PIN_MOSI))
        self._dc = Pin(PIN_DC, Pin.OUT, value=0)
        self._cs = Pin(PIN_CS, Pin.OUT, value=1)
        self._rst = Pin(PIN_RST, Pin.OUT, value=1)
        self._buf = bytearray(W * H * 2)
        self._fb = framebuf.FrameBuffer(self._buf, W, H, framebuf.RGB565)
        self._glyph_buf = bytearray(8)
        self._glyph = framebuf.FrameBuffer(self._glyph_buf, 8, 8, framebuf.MONO_HLSB)

        self._font_file = None
        self._font_index = None
        self._font_count = 0
        self._font_data_offset = 0
        self._load_font()

        self.overlay = None
        self._in_overlay = False

        self.BLACK = self.rgb(0, 0, 0)
        self.WHITE = self.rgb(255, 255, 255)
        self.RED = self.rgb(255, 0, 0)
        self.GREEN = self.rgb(0, 255, 0)
        self.BLUE = self.rgb(0, 0, 255)
        self._init_panel()

    def _load_font(self):
        try:
            f = open(FONT_PATH, "rb")
            hdr = f.read(8)
            if len(hdr) != 8:
                f.close()
                return
            magic, fw, fh, count = struct.unpack("<4sBBH", hdr)
            if magic != FONT_MAGIC or fw != 8 or fh != 8 or count == 0:
                f.close()
                return
            idx_bytes = f.read(count * 2)
            if len(idx_bytes) != count * 2:
                f.close()
                return
            self._font_file = f
            self._font_index = idx_bytes
            self._font_count = count
            self._font_data_offset = 8 + count * 2
        except OSError:
            pass

    def _lookup_glyph(self, code):
        if self._font_file is None or code > 0xFFFF:
            return None
        idx_buf = self._font_index
        lo = 0
        hi = self._font_count - 1
        while lo <= hi:
            mid = (lo + hi) >> 1
            pos = mid * 2
            val = idx_buf[pos] | (idx_buf[pos + 1] << 8)
            if val == code:
                self._font_file.seek(self._font_data_offset + mid * 8)
                data = self._font_file.read(8)
                return data if len(data) == 8 else None
            elif val < code:
                lo = mid + 1
            else:
                hi = mid - 1
        return None

    def _cmd(self, c, data=None):
        self._cs(0)
        self._dc(0)
        self._spi.write(bytes([c]))
        if data is not None:
            self._dc(1)
            self._spi.write(data)
        self._cs(1)

    def _init_panel(self):
        self._rst(1)
        time.sleep_ms(10)
        self._rst(0)
        time.sleep_ms(10)
        self._rst(1)
        time.sleep_ms(120)
        self._cmd(0x36, b"\x70")
        self._cmd(0x3A, b"\x05")
        self._cmd(0xB2, b"\x0C\x0C\x00\x33\x33")
        self._cmd(0xB7, b"\x35")
        self._cmd(0xBB, b"\x19")
        self._cmd(0xC0, b"\x2C")
        self._cmd(0xC2, b"\x01")
        self._cmd(0xC3, b"\x12")
        self._cmd(0xC4, b"\x20")
        self._cmd(0xC6, b"\x0F")
        self._cmd(0xD0, b"\xA4\xA1")
        self._cmd(0xE0, b"\xD0\x04\x0D\x11\x13\x2B\x3F\x54\x4C\x18\x0D\x0B\x1F\x23")
        self._cmd(0xE1, b"\xD0\x04\x0C\x11\x13\x2C\x3F\x44\x51\x2F\x1F\x1F\x20\x23")
        self._cmd(0x21)
        self._cmd(0x11)
        time.sleep_ms(120)
        self._cmd(0x29)

    def rgb(self, r, g, b):
        return _swap(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3))

    def clear(self, color=None):
        self._fb.fill(self.BLACK if color is None else color)

    def rect(self, x, y, w, h, color, fill=False):
        if fill:
            self._fb.fill_rect(x, y, w, h, color)
        else:
            self._fb.rect(x, y, w, h, color)

    def text_width(self, s, size=1):
        n = 0
        for ch in s:
            n += 8 if ord(ch) < 128 else 16
        return n * size

    def text(self, s, x, y, color=None, size=1):
        if color is None:
            color = self.WHITE
        s2 = size * 2
        for ch in s:
            code = ord(ch)
            cw = (8 if code < 128 else 16) * size
            if x + cw <= 0:
                x += cw
                continue
            if x >= W:
                break
            if code < 128:
                self._glyph.fill(0)
                self._glyph.text(ch, 0, 0, 1)
                for gy in range(8):
                    py = y + gy * s2
                    for gx in range(8):
                        if self._glyph.pixel(gx, gy):
                            px = x + gx * size
                            if px + size > 0 and px < W:
                                self._fb.fill_rect(px, py, size, s2, color)
                x += cw
            else:
                bitmap = self._lookup_glyph(code)
                if bitmap is not None:
                    for gy in range(8):
                        row = bitmap[gy]
                        if row:
                            py = y + gy * s2
                            for gx in range(8):
                                if row & (0x80 >> gx):
                                    px = x + gx * s2
                                    if px + s2 > 0 and px < W:
                                        self._fb.fill_rect(px, py, s2, s2, color)
                else:
                    self._fb.rect(x + s2, y + s2, 12 * size, 12 * size, color)
                x += cw

    def bitmap(self, w, h, data, x, y, color=None, scale=1):
        if color is None:
            color = self.WHITE
        if x + w * scale <= 0 or x >= W or y + h * scale <= 0 or y >= H:
            return
        if isinstance(data, str):
            data = unhexlify(data)
        row_bytes = (w + 7) // 8
        if len(data) < row_bytes * h:
            return
        for gy in range(h):
            py = y + gy * scale
            if py + scale <= 0 or py >= H:
                continue
            base = gy * row_bytes
            for bx in range(row_bytes):
                b = data[base + bx]
                if not b:
                    continue
                px0 = x + bx * 8 * scale
                if px0 + 8 * scale <= 0 or px0 >= W:
                    continue
                for bit in range(8):
                    if b & (0x80 >> bit):
                        gx = bx * 8 + bit
                        if gx < w:
                            px = px0 + bit * scale
                            if px + scale > 0 and px < W:
                                self._fb.fill_rect(px, py, scale, scale, color)

    def show(self):
        if self.overlay is not None and not self._in_overlay:
            self._in_overlay = True
            try:
                self.overlay(self)
            finally:
                self._in_overlay = False
        self._cmd(0x2A, b"\x00\x00\x00\xEF")
        self._cmd(0x2B, b"\x00\x00\x00\xEF")
        self._cs(0)
        self._dc(0)
        self._spi.write(b"\x2C")
        self._dc(1)
        self._spi.write(self._buf)
        self._cs(1)

    def show_rows(self, y0, h):
        if h <= 0:
            return
        y0 = max(0, min(H - 1, y0))
        y1 = max(y0, min(H - 1, y0 + h - 1))
        self._cmd(0x2A, b"\x00\x00\x00\xEF")
        self._cmd(0x2B, bytes([0, y0, 0, y1]))
        self._cs(0)
        self._dc(0)
        self._spi.write(b"\x2C")
        self._dc(1)
        mv = memoryview(self._buf)
        self._spi.write(mv[y0 * W * 2:(y1 + 1) * W * 2])
        self._cs(1)