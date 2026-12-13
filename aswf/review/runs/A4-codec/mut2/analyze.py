import sys, os, json, struct, zlib
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mycodec


def _u16(d, o):
    return struct.unpack_from('<H', d, o)[0]

def _u32(d, o):
    return struct.unpack_from('<I', d, o)[0]

def _u64(d, o):
    return struct.unpack_from('<Q', d, o)[0]


def analyze_file(path):
    data = open(path, 'rb').read()
    F = len(data)

    # --- Header ---
    if data[0:4] != b'ASW7':
        raise ValueError(f"bad magic {data[0:4]!r}")
    major = _u16(data, 4)
    minor = _u16(data, 6)
    J = _u32(data, 8)
    N0 = _u16(data, 12)
    if N0 == 0:
        N0 = 65536
    B = data[14]
    mask = _u32(data, 16)
    meta = json.loads(data[32:32 + J].decode('utf-8'))
    L = 4 * N0 * B
    A = 32 + J + L

    # --- Grids ---
    grids = {0: N0}
    if minor >= 1 and (mask & 1) and 'grids' in meta:
        for k, v in meta['grids'].items():
            grids[int(k)] = int(v['channels'])

    # --- Footer & index ---
    footer = data[F - 40:F]
    if footer[0:4] != b'END7':
        raise ValueError(f"bad footer magic {footer[0:4]!r}")
    R = _u64(footer, 8)
    I = _u64(footer, 16)
    index = [_u64(data, I + i * 8) for i in range(R)]

    # --- Accumulators ---
    sum_P = 0
    sum_X = 0
    codes = {}
    groups = {}
    max_value = 0
    total_counts = 0
    channel_values = 0
    dense_u16 = 0
    dense_u32 = 0
    minraw = 0
    noncanonical = 0
    crc_fail = 0
    decode_errors = []
    distinct_N = set()
    rows_N_not_mult64 = 0
    per_grid_vals = {}
    decoded_sum_P = 0

    for i in range(R):
        off = index[i]
        end = index[i + 1] if i + 1 < R else I
        S = _u32(data, off + 4)
        if S != end - off:
            raise ValueError(f"row {i}: S={S} != end-off={end - off}")

        crc_ok = zlib.crc32(data[off:off + S - 4]) == _u32(data, off + S - 4)
        if not crc_ok:
            crc_fail += 1

        code = data[off + 40]
        grid = data[off + 41]
        X = _u16(data, off + 42)
        P = S - 48 - X
        payload = data[off + 44: off + 44 + P]
        tlv = data[off + 44 + P: off + 44 + P + X]

        # Determine N
        if grid != 255:
            N = grids[grid]
        else:
            N = None
            tp = 0
            while tp + 4 <= len(tlv):
                tag = _u16(tlv, tp)
                tlen = _u16(tlv, tp + 2)
                if tag == 0x8009:
                    N = _u32(tlv, tp + 4)
                    break
                tp += 4 + tlen
            if N is None:
                raise ValueError(f"row {i}: grid=255, no TLV 0x8009")

        distinct_N.add(N)
        if N % 64 != 0:
            rows_N_not_mult64 += 1

        sum_P += P
        sum_X += X
        codes[str(code)] = codes.get(str(code), 0) + 1

        # Decode
        try:
            vals = mycodec.decode(code, payload, N)
        except Exception as e:
            if len(decode_errors) < 5:
                decode_errors.append(str(e))
            continue

        # Canonical check
        code2, pay2 = mycodec.encode(vals)
        if not (code2 == code and pay2 == payload):
            noncanonical += 1

        # Code 64 group descriptors
        if code == 64:
            pos = 0
            for _ in range(N // 64):
                if pos >= len(payload):
                    break
                d = payload[pos]
                if d == 0:
                    groups['zero'] = groups.get('zero', 0) + 1
                    pos += 1
                elif d in (1, 2, 4, 8, 16, 32):
                    key = f'w{d}'
                    groups[key] = groups.get(key, 0) + 1
                    pos += 1 + (64 * d + 7) // 8
                elif 129 <= d <= 192:
                    groups['sparse'] = groups.get('sparse', 0) + 1
                    pos += 1
                    for _e in range(d - 128):
                        if pos >= len(payload):
                            break
                        b = payload[pos]
                        pos += 1
                        if b >> 6 == 3:
                            pos += 4
                else:
                    pos += 1

        # Accumulate value stats
        if vals:
            rv = max(vals)
            if rv > max_value:
                max_value = rv
            total_counts += sum(vals)

        channel_values += N
        dense_u16 += 2 * N
        dense_u32 += 4 * N

        rv = max(vals) if vals else 0
        if rv == 0:
            w = 0
        elif rv < 256:
            w = 1
        elif rv < 65536:
            w = 2
        else:
            w = 4
        minraw += N * w

        # Per-grid tracking
        per_grid_vals.setdefault((grid, N), []).append(vals)
        decoded_sum_P += P

    # --- Cumulative experiment ---
    cum_P = 0
    cum_overflow_rows = 0
    for grid_id, vals_list in per_grid_vals.items():
        nc = len(vals_list[0]) if vals_list else 0
        cum = [0] * nc
        for v in vals_list:
            for ch in range(nc):
                cum[ch] += v[ch]
            if any(c > 0xFFFFFFFF for c in cum):
                cum_overflow_rows += 1
                continue
            _, ep = mycodec.encode(cum)
            cum_P += len(ep)

    cum_ratio = cum_P / decoded_sum_P if decoded_sum_P > 0 else None

    # --- Baseline ---
    baseline_sum = 0
    base_off = 32 + J
    if B == 1:
        for i in range(N0):
            baseline_sum += _u32(data, base_off + i * 4)
    elif B == 2:
        for i in range(N0):
            baseline_sum += struct.unpack_from('<d', data, base_off + i * 8)[0]

    # --- Result ---
    result = {
        'file': path,
        'F': F,
        'A': A,
        'J': J,
        'N0': N0,
        'B': B,
        'mask': mask,
        'minor': minor,
        'kind': meta.get('kind'),
        'source': meta.get('source'),
        'R': R,
        'distinct_N': sorted(distinct_N),
        'rows_N_not_mult64': rows_N_not_mult64,
        'sum_P': sum_P,
        'sum_X': sum_X,
        'codes': codes,
        'groups': groups,
        'max_value': max_value,
        'total_counts': total_counts,
        'channel_values': channel_values,
        'dense_u16': dense_u16,
        'dense_u32': dense_u32,
        'minraw': minraw,
        'ratio_u16_over_P': dense_u16 / sum_P if sum_P > 0 else None,
        'ratio_u32_over_P': dense_u32 / sum_P if sum_P > 0 else None,
        'ratio_minraw_over_P': minraw / sum_P if sum_P > 0 else None,
        'ratio_u32_over_F': dense_u32 / F if F > 0 else None,
        'overhead_bytes': F - sum_P,
        'noncanonical': noncanonical,
        'crc_fail': crc_fail,
        'decode_errors': decode_errors[:5],
        'cum_P': cum_P,
        'cum_ratio': cum_ratio,
        'cum_overflow_rows': cum_overflow_rows,
        'baseline_sum': baseline_sum,
    }
    return result


def main():
    for path in sys.argv[1:]:
        try:
            result = analyze_file(path)
            print(json.dumps(result, ensure_ascii=False, indent=1))
        except Exception as e:
            print(json.dumps({'file': path, 'error': repr(e)}, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
