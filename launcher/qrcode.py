# Lightweight QR Code encoder (Version 1-4, Error Correction Level L, Byte mode)

# (version, size, data_codewords, ec_codewords, align_center)
_VERSIONS = (
    (1, 21, 19, 7, 0),
    (2, 25, 34, 10, 18),
    (3, 29, 55, 15, 22),
    (4, 33, 80, 20, 26),
)

_EXP = bytearray(512)
_LOG = bytearray(256)


def _init_gf():
    x = 1
    for i in range(255):
        _EXP[i] = x
        _LOG[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        _EXP[i] = _EXP[i - 255]


_init_gf()


def _gf_mul(a, b):
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_ec(data, ec_len):
    gen = [1]
    for i in range(ec_len):
        nxt = [0] * (len(gen) + 1)
        a = _EXP[i]
        for j in range(len(gen)):
            nxt[j] ^= gen[j]
            nxt[j + 1] ^= _gf_mul(gen[j], a)
        gen = nxt

    res = bytearray(len(data) + ec_len)
    res[:len(data)] = data
    for i in range(len(data)):
        coef = res[i]
        if coef != 0:
            for j in range(1, len(gen)):
                res[i + j] ^= _gf_mul(gen[j], coef)
    return res[len(data):]


def _make_codewords(payload, data_cw, ec_cw):
    bits = []

    def push(val, nbits):
        for i in range(nbits - 1, -1, -1):
            bits.append((val >> i) & 1)

    push(0b0100, 4)
    push(len(payload), 8)
    for b in payload:
        push(b, 8)

    max_bits = data_cw * 8
    term = min(4, max_bits - len(bits))
    for _ in range(term):
        bits.append(0)
    while len(bits) & 7:
        bits.append(0)

    data = bytearray()
    for i in range(0, len(bits), 8):
        v = 0
        for j in range(8):
            v = (v << 1) | bits[i + j]
        data.append(v)

    pad_idx = 0
    pads = (0xEC, 0x11)
    while len(data) < data_cw:
        data.append(pads[pad_idx])
        pad_idx ^= 1

    ec = _rs_ec(data, ec_cw)
    return data + ec


def _format_bits(mask):
    data = (0b01 << 3) | mask
    v = data << 10
    for i in range(14, 9, -1):
        if (v >> i) & 1:
            v ^= 0x537 << (i - 10)
    return ((data << 10) | v) ^ 0x5412


def _mask_bit(mask, x, y):
    if mask == 0:
        return ((y + x) & 1) == 0
    if mask == 1:
        return (y & 1) == 0
    if mask == 2:
        return (x % 3) == 0
    if mask == 3:
        return ((y + x) % 3) == 0
    if mask == 4:
        return (((y >> 1) + (x // 3)) & 1) == 0
    if mask == 5:
        return ((y * x) & 1) + ((y * x) % 3) == 0
    if mask == 6:
        return ((((y * x) & 1) + ((y * x) % 3)) & 1) == 0
    return ((((y + x) & 1) + ((y * x) % 3)) & 1) == 0


def _place_format(mat, size, mask):
    bits = _format_bits(mask)

    def b(i):
        return (bits >> i) & 1

    for i in range(6):
        mat[i * size + 8] = b(i)
    mat[7 * size + 8] = b(6)
    mat[8 * size + 8] = b(7)
    mat[8 * size + 7] = b(8)
    for i in range(9, 15):
        mat[8 * size + (14 - i)] = b(i)

    for i in range(8):
        mat[8 * size + (size - 1 - i)] = b(i)
    for i in range(8, 15):
        mat[(size - 15 + i) * size + 8] = b(i)


def _penalty(mat, size):
    score = 0
    # Horizontal runs
    for y in range(size):
        base = y * size
        prev = mat[base]
        run = 1
        for x in range(1, size):
            v = mat[base + x]
            if v == prev:
                run += 1
                if run == 5:
                    score += 3
                elif run > 5:
                    score += 1
            else:
                prev = v
                run = 1
    # Vertical runs
    for x in range(size):
        prev = mat[x]
        run = 1
        for y in range(1, size):
            v = mat[y * size + x]
            if v == prev:
                run += 1
                if run == 5:
                    score += 3
                elif run > 5:
                    score += 1
            else:
                prev = v
                run = 1
    # 2x2 blocks
    for y in range(size - 1):
        b0 = y * size
        b1 = b0 + size
        for x in range(size - 1):
            v = mat[b0 + x]
            if v == mat[b0 + x + 1] and v == mat[b1 + x] and v == mat[b1 + x + 1]:
                score += 3
    return score


def encode(text):
    payload = text.encode("utf-8") if isinstance(text, str) else bytes(text)
    spec = None
    for item in _VERSIONS:
        if len(payload) <= item[2] - 2:
            spec = item
            break
    if spec is None:
        raise ValueError("QR text too long")

    ver, size, data_cw, ec_cw, align = spec
    codewords = _make_codewords(payload, data_cw, ec_cw)

    mat = bytearray(size * size)
    func = bytearray(size * size)

    def set_fn(x, y, val):
        if 0 <= x < size and 0 <= y < size:
            idx = y * size + x
            mat[idx] = 1 if val else 0
            func[idx] = 1

    # Finder patterns + separators
    for fx, fy in ((0, 0), (size - 7, 0), (0, size - 7)):
        for dy in range(-1, 8):
            for dx in range(-1, 8):
                inside = (0 <= dx <= 6 and 0 <= dy <= 6)
                dark = inside and (
                    dx in (0, 6) or dy in (0, 6) or (2 <= dx <= 4 and 2 <= dy <= 4)
                )
                set_fn(fx + dx, fy + dy, dark)

    # Timing patterns
    for i in range(8, size - 8):
        set_fn(i, 6, (i & 1) == 0)
        set_fn(6, i, (i & 1) == 0)

    # Alignment pattern (Version 2-4)
    if align:
        for dy in range(-2, 3):
            for dx in range(-2, 3):
                dark = (max(abs(dx), abs(dy)) != 1)
                set_fn(align + dx, align + dy, dark)

    # Reserve format info areas
    for i in range(9):
        if i != 6:
            set_fn(8, i, 0)
            set_fn(i, 8, 0)
    for i in range(size - 8, size):
        set_fn(i, 8, 0)
    for i in range(size - 7, size):
        set_fn(8, i, 0)

    # Dark module
    set_fn(8, size - 8, 1)

    # Place data bits
    total_bits = len(codewords) * 8
    bit_idx = 0
    upward = True
    right = size - 1
    while right >= 1:
        if right == 6:
            right -= 1
        for vert in range(size):
            y = (size - 1 - vert) if upward else vert
            for j in range(2):
                x = right - j
                idx = y * size + x
                if not func[idx]:
                    bit = 0
                    if bit_idx < total_bits:
                        bit = (codewords[bit_idx >> 3] >> (7 - (bit_idx & 7))) & 1
                        bit_idx += 1
                    mat[idx] = bit
        upward = not upward
        right -= 2

    # Choose best mask
    best_mask = 0
    best_score = 0x7FFFFFFF
    best_mat = None

    for mask in range(8):
        cand = bytearray(mat)
        for y in range(size):
            base = y * size
            for x in range(size):
                idx = base + x
                if not func[idx] and _mask_bit(mask, x, y):
                    cand[idx] ^= 1
        _place_format(cand, size, mask)
        sc = _penalty(cand, size)
        if sc < best_score:
            best_score = sc
            best_mask = mask
            best_mat = cand

    return size, best_mat


def draw(screen, text, center_x, center_y, max_box=172):
    size, mat = encode(text)
    quiet = 4
    scale = max(1, max_box // (size + quiet * 2))
    box = (size + quiet * 2) * scale
    x0 = center_x - box // 2
    y0 = center_y - box // 2

    screen.rect(x0, y0, box, box, screen.WHITE, True)
    ox = x0 + quiet * scale
    oy = y0 + quiet * scale
    for y in range(size):
        base = y * size
        py = oy + y * scale
        for x in range(size):
            if mat[base + x]:
                screen.rect(ox + x * scale, py, scale, scale, screen.BLACK, True)
    return x0, y0, box