import time


def fit_text(s, text, max_w, ell="..", scale=1):
    if not text:
        return ""
    if s.text_width(text, scale) <= max_w:
        return text
    ew = s.text_width(ell, scale)
    out = ""
    w = 0
    for ch in text:
        cw = s.text_width(ch, scale)
        if w + cw + ew > max_w:
            break
        out += ch
        w += cw
    return out + ell


def _slice_from(s, text, start, max_w, scale=1):
    out = ""
    w = 0
    for i in range(start, len(text)):
        ch = text[i]
        cw = s.text_width(ch, scale)
        if w + cw > max_w and out:
            break
        out += ch
        w += cw
    return out


def _max_start(s, text, max_w, scale=1):
    n = len(text)
    if n <= 1 or s.text_width(text, scale) <= max_w:
        return 0
    w = 0
    idx = n
    while idx > 0:
        cw = s.text_width(text[idx - 1], scale)
        if w + cw > max_w:
            break
        w += cw
        idx -= 1
    return idx if idx < n else n - 1


class Marquee:
    def __init__(self, start_ms=800, step_ms=240, end_ms=1000):
        self.start_ms = start_ms
        self.step_ms = step_ms
        self.end_ms = end_ms
        self._key = None
        self._offset = 0
        self._max_off = 0
        self._at = time.ticks_ms()
        self._active = False

    def reset(self):
        self._key = None
        self._offset = 0
        self._max_off = 0
        self._at = time.ticks_ms()
        self._active = False

    def begin(self, key):
        if key != self._key:
            self._key = key
            self._offset = 0
            self._at = time.ticks_ms()
        self._max_off = 0
        self._active = False

    def text(self, s, text, max_w, ell="..", scale=1):
        if not text:
            return ""
        if s.text_width(text, scale) <= max_w:
            return text
        m_off = _max_start(s, text, max_w, scale)
        if m_off <= 0:
            return fit_text(s, text, max_w, ell, scale)
        self._active = True
        if m_off > self._max_off:
            self._max_off = m_off
        off = self._offset
        if off <= 0:
            return fit_text(s, text, max_w, ell, scale)
        if off > m_off:
            off = m_off
        return _slice_from(s, text, off, max_w, scale)

    def tick(self):
        if not self._active or self._max_off <= 0:
            return False
        now = time.ticks_ms()
        elapsed = time.ticks_diff(now, self._at)
        if self._offset == 0:
            if elapsed >= self.start_ms:
                self._offset = 1
                self._at = now
                return True
        elif self._offset < self._max_off:
            if elapsed >= self.step_ms:
                self._offset += 1
                self._at = now
                return True
        else:
            if elapsed >= self.end_ms:
                self._offset = 0
                self._at = now
                return True
        return False