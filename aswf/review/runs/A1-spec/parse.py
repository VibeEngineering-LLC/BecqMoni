import sys, struct, zlib, json, hashlib
sys.stdout.reconfigure(encoding='utf-8')

def crc(b):
    return zlib.crc32(b) & 0xFFFFFFFF

def g64_decode(p, N, notes):
    out = [0] * N
    pos = 0
    ch = 0
    while ch < N:
        m = min(64, N - ch)
        desc = p[pos]
        pos += 1
        if desc == 0:
            pass
        elif desc in (1, 2, 4, 8, 16, 32):
            w = desc
            ln = (m * w + 7) // 8
            data = p[pos:pos + ln]
            assert len(data) == ln, f"g64: short data at pos {pos}, got {len(data)} need {ln}"
            pos += ln
            v = int.from_bytes(data, 'little')
            for j in range(m):
                out[ch + j] = (v >> (j * w)) & ((1 << w) - 1)
            if v >> (m * w) != 0:
                notes.append("pad bits nonzero")
        elif 129 <= desc <= 192:
            k = desc - 128
            assert k <= m, f"g64: k={k} > m={m}"
            last = -1
            for _ in range(k):
                b = p[pos]
                pos += 1
                idx = b & 63
                hi = b >> 6
                assert last < idx < m, f"g64: bad idx {idx} (last={last}, m={m})"
                last = idx
                if hi < 3:
                    val = hi + 1
                else:
                    val = struct.unpack_from('<I', p, pos)[0]
                    pos += 4
                    if val < 4:
                        notes.append("sparse u32<4")
                out[ch + idx] = val
        else:
            raise ValueError(f"g64: bad desc {desc}")
        ch += m
    assert pos == len(p), f"g64: pos {pos} != len(p) {len(p)}"
    return out

def main():
    files = sys.argv[1:]
    if not files:
        print("Usage: python -I parse.py FILE [FILE...]", file=sys.stderr)
        sys.exit(1)

    for path in files:
        try:
            with open(path, 'rb') as fh:
                raw = fh.read()
            F = len(raw)

            # --- Header ---
            assert raw[0:4] == b"ASW7", "bad magic"
            major, minor, J, N0raw, B, z15, mask, z20, crcL, H = struct.unpack_from('<HHIHBBIIII', raw, 4)
            N0 = 65536 if N0raw == 0 and (mask & 1) else N0raw
            js = raw[32:32 + J]
            assert crc(raw[0:28] + js) == H, "header CRC mismatch"

            def f(pairs):
                d = {}
                for k, v in pairs:
                    if k in d:
                        raise ValueError("dup key")
                    d[k] = v
                return d

            meta = json.loads(js.decode('utf-8'), object_pairs_hook=f)
            js_text = js.decode('utf-8')

            sha = hashlib.sha256(raw).hexdigest()
            print(f"F {F} {sha}")
            print(f"major={major} minor={minor} J={J} N0raw={N0raw} B={B} z15={z15} mask=0x{mask:08x} z20=0x{z20:08x} crcL=0x{crcL:08x} H=0x{H:08x} N0={N0}")
            print(js_text[:2000])

            L = 4 * N0 * B
            A = 32 + J + L
            base = raw[32 + J:A]
            assert crc(base) == crcL, "baseline CRC mismatch"

            if B == 1:
                baseline = list(struct.unpack_from(f'<{N0}I', base, 0))
            elif B == 2:
                baseline = list(struct.unpack_from(f'<{N0}d', base, 0))
            else:
                baseline = None

            if baseline is not None:
                print(f"baseline first5={baseline[:5]} sum={sum(baseline)}")
            else:
                print("baseline=None")

            # --- Terminator ---
            t = raw[F - 40:]
            assert t[0:4] == b"END7", "bad terminator magic"
            z4, R, I, crcI, Hc, z32, crcT = struct.unpack_from('<IQQIIII', t, 4)
            assert crc(t[0:36]) == crcT, "terminator CRC mismatch"
            assert Hc == H, "terminator H mismatch"
            print(f"z4=0x{z4:08x} R={R} I={I} z32=0x{z32:08x}")
            assert A <= I <= F - 40, f"index range: A={A} I={I} F-40={F-40}"
            assert (F - 40 - I) % 8 == 0, "index area not 8-byte aligned"
            assert (F - 40 - I) // 8 == R, f"R mismatch: {(F-40-I)//8} != {R}"
            assert crc(raw[I:F - 40]) == crcI, "index CRC mismatch"
            idx = list(struct.unpack_from(f'<{R}Q', raw, I))

            # --- Rows ---
            total = 0
            notes = []

            for r in range(R):
                st = idx[r]
                en = idx[r + 1] if r + 1 < R else I
                row = raw[st:en]
                assert row[0:4] == b"ROW7", f"row {r}: bad magic"
                S, i, t_val, d, sess, seq, code, grid, X = struct.unpack_from('<IQqQIIBBH', row, 4)
                assert S == len(row), f"row {r}: S={S} != len={len(row)}"
                assert i == r, f"row {r}: i={i} != r={r}"
                row_crc = struct.unpack_from('<I', row, S - 4)[0]
                assert crc(row[:S - 4]) == row_crc, f"row {r}: CRC mismatch"

                P = S - 48 - X
                tlv_bytes = row[44 + P:S - 4]

                # Parse TLV list
                tlv_list = []
                pos_t = 0
                while pos_t < len(tlv_bytes):
                    assert pos_t + 4 <= len(tlv_bytes), f"row {r}: TLV header past end"
                    tag, ln = struct.unpack_from('<HH', tlv_bytes, pos_t)
                    pos_t += 4
                    assert pos_t + ln <= len(tlv_bytes), f"row {r}: TLV value past end"
                    val = tlv_bytes[pos_t:pos_t + ln]
                    pos_t += ln
                    tlv_list.append((tag, ln, val))
                assert pos_t == X, f"row {r}: TLV consumed {pos_t} != X={X}"

                ids = [tag & 0x7FFF for tag, _, _ in tlv_list]
                for a, b in zip(ids, ids[1:]):
                    assert a < b, f"row {r}: TLV ids not strictly increasing: {a} >= {b}"

                # Channel count N and calibration
                if grid == 0:
                    N = N0
                    cal = meta.get('calibration')
                elif grid == 255:
                    v = None
                    for tag, ln, val in tlv_list:
                        if tag == 0x8009:
                            v = val
                            break
                    assert v is not None, f"row {r}: missing TLV tag 0x8009"
                    N, K = struct.unpack_from('<IB', v, 0)
                    cal = list(struct.unpack_from(f'<{K}d', v, 5))
                else:
                    g = meta['grids'][str(grid)]
                    N = g['channels']
                    cal = g.get('calibration')

                # Decode counts
                sp = row[44:44 + P]
                if code == 0:
                    assert P == 0, f"row {r}: code 0 but P={P}"
                    c = [0] * N
                elif code in (1, 2, 4):
                    assert P == code * N, f"row {r}: P={P} != code*N={code * N}"
                    t = {1: 'B', 2: 'H', 4: 'I'}[code]
                    c = list(struct.unpack_from(f'<{N}{t}', sp, 0))
                elif code == 64:
                    c = g64_decode(sp, N, notes)
                else:
                    raise ValueError(f"row {r}: unknown code {code}")

                # e300
                e300 = None
                if cal and N > 300:
                    e300 = sum(a * 300**k for k, a in enumerate(cal))

                tlv_summary = [(hex(tag), ln) for tag, ln, _ in tlv_list]
                print(f"r={r} code={code} grid={grid} N={N} P={P} X={X} t={t_val} d={d} sess={sess} seq={seq} sum_c={sum(c)} tlv={tlv_summary} e300={e300} cal={cal}")

                # TLV detail prints
                for tag, ln, val in tlv_list:
                    tid = tag & 0x7FFF
                    if tid == 8:
                        print(f"  TLV[8]: {val.decode('utf-8')}")
                    elif tid == 4:
                        a, b2, cc = struct.unpack_from('<HHI', val, 0)
                        print(f"  TLV[4]: {a} {b2} {cc}")
                    elif tid == 3:
                        (fv,) = struct.unpack_from('<f', val, 0)
                        print(f"  TLV[3]: {fv}")
                    elif tid == 16384:
                        print(f"  TLV[16384]: 0x{int.from_bytes(val, 'little'):x}")
                    elif tid == 1:
                        a, b2 = struct.unpack_from('<dd', val, 0)
                        print(f"  TLV[1]: {a} {b2}")
                    elif tid == 2:
                        (fv,) = struct.unpack_from('<f', val, 0)
                        print(f"  TLV[2]: {fv}")
                    elif tid == 5:
                        (qv,) = struct.unpack_from('<q', val, 0)
                        print(f"  TLV[5]: {qv}")
                    elif tid == 7:
                        (qv,) = struct.unpack_from('<Q', val, 0)
                        print(f"  TLV[7]: {qv}")

                if r == 4 and N > 300:
                    print(f"  r4 c[295:306]={c[295:306]}")

                total += sum(c)

            print(f"TOTAL {total} {notes}")

        except Exception as e:
            print(f"FAIL {path} {type(e).__name__} {e}")

if __name__ == '__main__':
    main()
