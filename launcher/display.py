# ST7789 display + frame buffer + text.  UNVERIFIED on real hardware.
# Pins and init sequence follow the Waveshare Pico-LCD-1.3 demo (check the wiki).
import framebuf
import time
from machine import Pin, SPI

W = 240
H = 240

PIN_DC = 8
PIN_CS = 9
PIN_SCK = 10
PIN_MOSI = 11
PIN_RST = 12


def _swap(c):
    # framebuf RGB565 is little-endian in RAM; the ST7789 wants big-endian on the wire.
    # rgb() returns an already byte-swapped value so show() can send the buffer as is.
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
        self.BLACK = self.rgb(0, 0, 0)
        self.WHITE = self.rgb(255, 255, 255)
        self.RED = self.rgb(255, 0, 0)
        self.GREEN = self.rgb(0, 255, 0)
        self.BLUE = self.rgb(0, 0, 255)
        self._init_panel()

    # --- low level ---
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

    # --- app-facing API (see docs/APP_SPEC.md) ---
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
        # Provisional font: the built-in 8x8 font stretched to 8x16 (half-width).
        # Non-ASCII characters are drawn as an empty box until a Japanese font is chosen.
        if color is None:
            color = self.WHITE
        for ch in s:
            if ord(ch) < 128:
                self._glyph.fill(0)
                self._glyph.text(ch, 0, 0, 1)
                for gy in range(8):
                    for gx in range(8):
                        if self._glyph.pixel(gx, gy):
                            self._fb.fill_rect(x + gx * size, y + gy * 2 * size, size, 2 * size, color)
                x += 8 * size
            else:
                self._fb.rect(x + 2 * size, y + 2 * size, 12 * size, 12 * size, color)
                x += 16 * size

    def show(self):
        self._cmd(0x2A, b"\x00\x00\x00\xEF")
        self._cmd(0x2B, b"\x00\x00\x00\xEF")
        self._cs(0)
        self._dc(0)
        self._spi.write(b"\x2C")
        self._dc(1)
        self._spi.write(self._buf)
        self._cs(1)
