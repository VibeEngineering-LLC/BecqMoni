import struct


def enc_group(vals: list) -> bytes:
    m = len(vals)
    top = max(vals)
    if top == 0:
        return b'\x00'
    w = 32
    for cand in (1, 2, 4, 8, 16, 32):
        if top < (1 << cand):
            w = cand
            break
    bit_len = (m * w + 7) // 8
    nz = [(j, v) for j, v in enumerate(vals) if v != 0]
    sp_len = len(nz) + 4 * sum(1 for (_, v) in nz if v >= 4)
    if sp_len <= bit_len:
        ba = bytearray()
        ba.append(128 + len(nz))
        for (j, v) in nz:
            ba.append(j | ((min(v, 4) - 1) << 6))
            if v >= 4:
                ba.extend(struct.pack('<I', v))
        return bytes(ba)
    else:
        acc = 0
        for j, v in enumerate(vals):
            acc |= (v << (j * w))
        return bytes([w]) + acc.to_bytes(bit_len, 'little')


def g64(vals: list) -> bytes:
    out = b''
    for s in range(0, len(vals), 64):
        out += enc_group(vals[s:s + 64])
    return out


def encode(vals: list) -> tuple:
    for v in vals:
        if type(v) is not int:
            raise ValueError("value must be int")
        if v < 0 or v > 0xFFFFFFFF:
            raise ValueError("value out of range")
    if len(vals) == 0:
        raise ValueError("empty")
    top = max(vals)
    if top == 0:
        return (0, b'')
    raw = 1 if top < 256 else 2 if top < 65536 else 4
    p = g64(vals)
    if len(p) < raw * len(vals):
        return (64, p)
    else:
        fmt = {1: 'B', 2: 'H', 4: 'I'}[raw]
        return (raw, struct.pack('<%d%s' % (len(vals), fmt), *vals))


def decode(code: int, data: bytes, n: int) -> list:
    if not (1 <= n <= 65536):
        raise ValueError("invalid n")
    if len(data) > 4 * n:
        raise ValueError("data too long")
    if code == 0:
        if data != b'':
            raise ValueError("data must be empty")
        return [0] * n
    if code in (1, 2, 4):
        if len(data) != n * code:
            raise ValueError("bad length")
        fmt = {1: 'B', 2: 'H', 4: 'I'}[code]
        return list(struct.unpack('<%d%s' % (n, fmt), data))
    if code != 64:
        raise ValueError("invalid code")
    out = [0] * n
    pos = 0
    for s in range(0, n, 64):
        m = min(64, n - s)
        if pos >= len(data):
            raise ValueError("truncated")
        d = data[pos]
        pos += 1
        if d == 0:
            continue
        if d in (1, 2, 4, 8, 16, 32):
            ln = (m * d + 7) // 8
            if pos + ln > len(data):
                raise ValueError("truncated")
            acc = int.from_bytes(data[pos:pos + ln], 'little')
            pos += ln
            for j in range(m):
                out[s + j] = (acc >> (j * d)) & ((1 << d) - 1)
            if (acc >> (m * d)) != 0:
                raise ValueError("padding")
        elif 129 <= d <= 128 + m:
            last = -1
            for _ in range(d - 128):
                if pos >= len(data):
                    raise ValueError("truncated")
                e = data[pos]
                pos += 1
                j = e & 63
                t = e >> 6
                if not (last < j < m):
                    raise ValueError("bad index")
                last = j
                if t == 3:
                    if pos + 4 > len(data):
                        raise ValueError("truncated")
                    v = struct.unpack_from('<I', data, pos)[0]
                    pos += 4
                    if v < 4:
                        raise ValueError("bad value")
                else:
                    v = t + 1
                out[s + j] = v
        else:
            raise ValueError("descriptor")
    if pos != len(data):
        raise ValueError("trailing data")
    return out
