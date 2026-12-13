#!/usr/bin/env python3
import sys, struct, json, zlib

sys.stdout.reconfigure(encoding='utf-8')


def crc(b: bytes) -> int:
    return zlib.crc32(b) & 0xFFFFFFFF


def decode(code: int, p: bytes, n: int) -> list[int]:
    if code == 0:
        assert len(p) == 0
        return [0] * n
    elif code == 1:
        assert len(p) == n
        return list(struct.unpack(f'<{n}B', p))
    elif code == 2:
        assert len(p) == 2 * n
        return list(struct.unpack(f'<{n}H', p))
    elif code == 4:
        assert len(p) == 4 * n
        return list(struct.unpack(f'<{n}I', p))
    elif code == 64:
        result = []
        pos = 0
        i = 0
        while i < n:
            m = min(64, n - i)
            d = p[pos]; pos += 1
            if d == 0:
                result.extend([0] * m)
            elif d in (1, 2, 4, 8, 16, 32):
                L = (m * d + 7) // 8
                blk = int.from_bytes(p[pos:pos + L], 'little')
                pos += L
                for j in range(m):
                    result.append((blk >> (j * d)) & ((1 << d) - 1))
            elif 129 <= d <= 128 + m:
                g = [0] * m
                k = d - 128
                last = -1
                for _ in range(k):
                    e = p[pos]; pos += 1
                    j = e & 63
                    v = (e >> 6) + 1
                    assert j > last and j < m, f"G64: j={j} last={last} m={m}"
                    last = j
                    if v == 4:
                        v = struct.unpack_from('<I', p, pos)[0]
                        pos += 4
                        assert v >= 4, f"G64: v={v} < 4"
                    g[j] = v
                result.extend(g)
            else:
                raise ValueError(f"invalid G64 descriptor d={d}")
            i += m
        assert pos == len(p), f"G64: pos={pos} != len(p)={len(p)}"
        return result
    else:
        raise ValueError(f"unknown code {code}")


def parse(path: str) -> dict:
    with open(path, 'rb') as f:
        b = f.read()
    F = len(b)
    assert b[:4] == b'ASW7', f"bad magic: {b[:4]!r}"

    major, minor, J, N0, B, z, mask, z2, crcL, H = struct.unpack_from('<HHIHBBIIII', b, 4)

    js = b[32:32 + J]
    assert crc(b[:28] + js) == H, f"header CRC mismatch: {crc(b[:28]+js)} != {H}"
    meta = json.loads(js.decode('utf-8'))

    N0e = 65536 if (N0 == 0 and (mask & 1)) else N0
    L = 4 * N0e * B
    A = 32 + J + L

    assert crc(b[32 + J:A]) == crcL or (B == 0 and crcL == 0), \
        f"data CRC mismatch: {crc(b[32+J:A])} != {crcL}"

    end = b[F - 40:]
    assert end[:4] == b'END7', f"bad trailer magic: {end[:4]!r}"
    end_crc = struct.unpack_from('<I', end, 36)[0]
    assert crc(end[:36]) == end_crc, f"trailer CRC mismatch"

    R, I = struct.unpack_from('<QQ', end, 8)
    icrc, Hc = struct.unpack_from('<II', end, 24)
    assert Hc == H, f"Hc mismatch: {Hc} != {H}"
    assert crc(b[I:F - 40]) == icrc, f"index CRC mismatch"
    assert F - 40 - I == 8 * R, f"index size mismatch: {F-40-I} != {8*R}"

    offs = struct.unpack_from(f'<{R}Q', b, I)

    grids = meta.get('grids', {})
    rows = {}

    for k in range(R):
        o = offs[k]
        assert b[o:o + 4] == b'ROW7', f"row {k}: bad magic {b[o:o+4]!r}"
        S, i, t, d, sess, seq, code, grid, X = struct.unpack_from('<IQqQIIBBH', b, o + 4)
        nxt = offs[k + 1] if k + 1 < R else I
        assert o + S == nxt, f"row {k}: o+S={o+S} != nxt={nxt}"
        assert i == k, f"row {k}: i={i} != k={k}"
        row_crc = struct.unpack_from('<I', b, o + S - 4)[0]
        assert crc(b[o:o + S - 4]) == row_crc, f"row {k}: CRC mismatch"

        P = S - 48 - X
        pay = b[o + 44:o + 44 + P]
        tlv = b[o + 44 + P:o + 44 + P + X]

        tl = {}
        q = 0
        while q < X:
            tag, ln = struct.unpack_from('<HH', tlv, q)
            tl[tag] = tlv[q + 4:q + 4 + ln]
            q += 4 + ln

        if grid == 0:
            n = N0e
        elif grid == 255:
            n = struct.unpack_from('<I', tl[0x8009], 0)[0]
        else:
            n = grids[str(grid)]['channels']

        c = decode(code, pay, n)
        rows[k] = dict(
            off=o, S=S, P=P, X=X, code=code, grid=grid, n=n,
            sum=sum(c), counts=c, t=t, d=d, sess=sess, seq=seq,
            tags=sorted(tl),
        )

    return dict(F=F, major=major, minor=minor, J=J, N0=N0e, B=B,
                mask=mask, A=A, R=R, I=I, meta=meta, rows=rows)


if __name__ == '__main__':
    for p in sys.argv[1:]:
        r = parse(p)
        name = p.rsplit('/', 1)[-1].rsplit('\\', 1)[-1]
        print(f"== {name} F={r['F']} minor={r['minor']} mask={r['mask']} "
              f"N0={r['N0']} B={r['B']} A={r['A']} R={r['R']} I={r['I']}")
        total_sum = 0
        total_P = 0
        for k in sorted(r['rows']):
            row = r['rows'][k]
            total_sum += row['sum']
            total_P += row['P']
            tags_str = ','.join(f'{t:04x}' for t in row['tags'])
            mx = max(row['counts']) if row['counts'] else 0
            print(f"  row {k} off={row['off']} S={row['S']} code={row['code']} "
                  f"grid={row['grid']} N={row['n']} P={row['P']} X={row['X']} "
                  f"sum={row['sum']} max={mx} tags=[{tags_str}] "
                  f"sess={row['sess']}/seq={row['seq']} d={row['d']}")
        print(f"  TOTAL sum={total_sum} overhead_bytes={r['F'] - total_P}")
