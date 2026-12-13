import sys, struct, zlib, json, math

sys.stdout.reconfigure(encoding='utf-8')


def crc(b):
    return zlib.crc32(b) & 0xFFFFFFFF

assert crc(b'123456789') == 0xCBF43926


class Bad(Exception):
    pass


class Num(str):
    pass


def to_f64(tok):
    if not isinstance(tok, Num):
        raise Bad('to_f64: not Num')
    v = float(tok)
    if not math.isfinite(v):
        raise Bad('to_f64: not finite')
    return v + 0.0


def calib(lst):
    if not isinstance(lst, list):
        raise Bad('calib: not a list')
    if not (1 <= len(lst) <= 33):
        raise Bad('calib: length out of range')
    return [to_f64(x) for x in lst]


def dec_u(s):
    if not isinstance(s, str) or not s:
        return False
    if not all(c in '0123456789' for c in s):
        return False
    if s == '0' or not s.startswith('0'):
        return True
    return False


def _check_str(s):
    for cp in s:
        if 0xD800 <= ord(cp) <= 0xDFFF:
            raise Bad('surrogate code point in string')


def _check_depth(obj, level):
    if level > 16:
        raise Bad('nesting depth exceeds 16')
    if isinstance(obj, dict):
        for v in obj.values():
            _check_depth(v, level + (1 if isinstance(v, (dict, list)) else 0))
    elif isinstance(obj, list):
        for v in obj:
            _check_depth(v, level + (1 if isinstance(v, (dict, list)) else 0))
    elif isinstance(obj, str):
        _check_str(obj)


def strict_json(raw_bytes):
    if raw_bytes[:3] == b'\xef\xbb\xbf':
        raise Bad('UTF-8 BOM detected')
    text = raw_bytes.decode('utf-8', errors='strict')

    def H(pairs):
        d = {}
        for k, v in pairs:
            if k in d:
                raise Bad('duplicate key: %s' % k)
            d[k] = v
        return d

    def C(val):
        raise Bad('JSON constant: %s' % val)

    result = json.loads(text, object_pairs_hook=H, parse_constant=C, parse_float=Num, parse_int=Num)
    if not isinstance(result, dict):
        raise Bad('root must be dict')
    _check_depth(result, 1)
    return result


def g64_decode(data, N, notes):
    counts = [0] * N
    p = 0
    ch = 0
    group = 0
    while ch < N:
        m = min(64, N - ch)
        if p >= len(data):
            raise Bad('g64: unexpected end of data')
        desc = data[p]
        p += 1
        if desc == 0:
            pass
        elif desc in (1, 2, 4, 8, 16, 32):
            w = desc
            nb = (m * w + 7) // 8
            if p + nb > len(data):
                raise Bad('g64: not enough bytes for group')
            raw = data[p:p + nb]
            p += nb
            v = int.from_bytes(raw, 'little')
            if (v >> (m * w)) != 0:
                notes.append('nonzero padding group %d' % group)
            for j in range(m):
                counts[ch + j] = (v >> (j * w)) & ((1 << w) - 1)
        elif 129 <= desc <= 192:
            k = desc - 128
            if k > m:
                raise Bad('g64: k exceeds m')
            last_idx = -1
            for _ in range(k):
                if p >= len(data):
                    raise Bad('g64: not enough bytes for sparse entry')
                b = data[p]
                p += 1
                idx = b & 63
                hi = b >> 6
                if idx <= last_idx or idx >= m:
                    raise Bad('g64: idx not strictly increasing or out of range')
                last_idx = idx
                if hi in (0, 1, 2):
                    val = hi + 1
                elif hi == 3:
                    if p + 4 > len(data):
                        raise Bad('g64: not enough bytes for u32 value')
                    val = struct.unpack_from('<I', data, p)[0]
                    p += 4
                    if val < 4:
                        raise Bad('g64: u32 value < 4')
                else:
                    raise Bad('g64: bad hi bits')
                counts[ch + idx] = val
        else:
            raise Bad('g64: unknown desc %d' % desc)
        ch += m
        group += 1
    if p != len(data):
        raise Bad('g64 did not exhaust P')
    return counts


def process_file(path):
    with open(path, 'rb') as f:
        buf = f.read()
    F = len(buf)
    rep = {'file': path, 'errors': [], 'notes': []}

    if F < 32:
        raise Bad('file too small for header')
    if buf[0:4] != b'ASW7':
        raise Bad('bad magic ASW7')

    major, minor, J, n0raw, B, r15, mask, r20, crc_base, H = struct.unpack_from('<HHIHBBIIII', buf, 4)

    if major != 7:
        raise Bad('major != 7')
    if r15 != 0:
        raise Bad('r15 nonzero')
    if r20 != 0:
        raise Bad('r20 nonzero')
    if mask & ~1:
        raise Bad('mask invalid')
    bit0 = mask & 1
    if bit0 and minor == 0:
        rep['errors'].append('bit0 in minor=0')
    if not (2 <= J <= 1048576):
        raise Bad('J out of range')
    if F - 32 < J:
        raise Bad('F-32 < J')
    if crc(buf[0:28] + buf[32:32 + J]) != H:
        raise Bad('H crc')

    if bit0:
        N0 = 65536 if n0raw == 0 else n0raw
    else:
        N0 = n0raw
        if not (2 <= N0 <= 8192):
            raise Bad('N0 out of range')

    raw_json = buf[32:32 + J]
    meta = strict_json(raw_json)
    rep['json'] = json.loads(raw_json.decode('utf-8', errors='strict'))

    if B not in (0, 1, 2):
        raise Bad('B out of range')
    L = 4 * N0 * B
    A = 32 + J + L

    if B:
        if F - (32 + J) < L:
            raise Bad('baseline region too short')
        raw = buf[32 + J:A]
        if crc(raw) != crc_base:
            rep['errors'].append('baseline crc')
        if B == 1:
            vals = struct.unpack_from('<%dI' % N0, raw, 0)
            rep['baseline_sum'] = sum(vals)
            rep['baseline_head'] = list(vals[:3])
        else:
            vals = struct.unpack_from('<%dd' % N0, raw, 0)
            s = 0.0
            ok = True
            for v in vals:
                if not math.isfinite(v):
                    rep['notes'].append('baseline non-finite value')
                    ok = False
                    break
                if v < 0:
                    rep['errors'].append('baseline negative value')
                    ok = False
                    break
                if v == 0 and math.copysign(1.0, v) < 0:
                    rep['notes'].append('baseline negative zero')
                s += v
            if ok:
                rep['baseline_sum'] = s
                rep['baseline_head'] = list(vals[:3])
    else:
        if crc_base != 0:
            rep['errors'].append('B==0 but crc_base!=0')

    rep['hdr'] = {
        'major': major, 'minor': minor, 'J': J, 'n0raw': n0raw,
        'B': B, 'r15': r15, 'mask': mask, 'r20': r20,
        'crc_base': '%08X' % crc_base, 'H': '%08X' % H
    }
    rep['N0'] = N0
    rep['A'] = A
    rep['L'] = L

    kind = meta.get('kind')
    if not isinstance(kind, str) or kind not in ('segment', 'stitched', 'export'):
        rep['errors'].append('bad kind')
    source = meta.get('source')
    if not isinstance(source, str) or source not in ('aswf6', 'atom3', 'rc-android', 'rc-ios', 'native'):
        rep['errors'].append('bad source')

    cal0 = None
    if 'calibration' in meta:
        cal0 = calib(meta['calibration'])

    grids = {}
    if 'grids' in meta and minor >= 1:
        if not bit0:
            rep['errors'].append('grids present but bit0 not set')
        g = meta['grids']
        if not isinstance(g, dict):
            rep['errors'].append('grids not a dict')
        else:
            for k, v in g.items():
                if not dec_u(k) or not (1 <= int(k) <= 254):
                    rep['errors'].append('bad grid key')
                    continue
                if not isinstance(v, dict):
                    rep['errors'].append('grid value not dict')
                    continue
                ch_val = v.get('channels')
                if not isinstance(ch_val, Num) or not all(c in '0123456789' for c in ch_val):
                    rep['errors'].append('grid channels invalid')
                    continue
                n = int(ch_val)
                if not (1 <= n <= 65536):
                    rep['errors'].append('grid n out of range')
                    continue
                gcal = calib(v['calibration']) if 'calibration' in v else None
                grids[int(k)] = (n, gcal)
            rep['grids'] = {str(kk): [vv[0], vv[1]] for kk, vv in grids.items()}

    fields = {}
    if 'fields' in meta:
        fl = meta['fields']
        if not isinstance(fl, dict):
            rep['errors'].append('fields not a dict')
        else:
            for k, name in fl.items():
                if not dec_u(k) or not (16384 <= int(k) <= 32767):
                    rep['errors'].append('bad field key')
                    continue
                fields[int(k)] = name

    if F < A + 40:
        raise Bad('unfinished')
    t = buf[F - 40:]
    if t[0:4] != b'END7':
        raise Bad('trailer magic')
    z4, R, I, crc_idx, Hcopy, z32, crc_t = struct.unpack_from('<IQQIIII', t, 4)
    if crc(t[0:36]) != crc_t:
        raise Bad('trailer crc')
    if z4 != 0 or z32 != 0:
        rep['errors'].append('trailer reserved nonzero')
    if Hcopy != H:
        raise Bad('Hcopy != H')
    if not (A <= I <= F - 40):
        raise Bad('I out of range')
    if (F - 40 - I) % 8 != 0 or (F - 40 - I) // 8 != R:
        raise Bad('R mismatch with index size')
    if R > (I - A) // 48:
        raise Bad('R too large')
    if R == 0 and I != A:
        raise Bad('R==0 but I!=A')
    if crc(buf[I:F - 40]) != crc_idx:
        rep['errors'].append('index crc')

    if R > 0:
        offs = list(struct.unpack_from('<%dQ' % R, buf, I))
        if offs[0] != A:
            rep['errors'].append('offs[0] != A')
    else:
        offs = []

    rep['trailer'] = {'R': R, 'I': I, 'crc_idx': '%08X' % crc_idx}

    total = 0
    total_d = 0
    pairs = {}
    rows = []

    for r in range(R):
        st = offs[r]
        en = offs[r + 1] if r + 1 < R else I
        if not (A <= st < en <= I):
            rep['errors'].append('row %d: bounds violation' % r)
            break

        row = {'r': r}
        try:
            rb = buf[st:en]
            if len(rb) < 48:
                raise Bad('row too short')
            if rb[0:4] != b'ROW7':
                raise Bad('row magic')

            S, i, t_val, d, sess, seq, code, grid, X = struct.unpack_from('<IQqQIIBBH', rb, 4)
            if S != len(rb):
                raise Bad('S != len(rb)')

            nmax = 65536 if bit0 else 8192
            if not (48 + X <= S <= 48 + X + 4 * nmax):
                raise Bad('S out of range for X')

            row_crc = struct.unpack_from('<I', rb, S - 4)[0]
            if crc(rb[0:S - 4]) != row_crc:
                raise Bad('row crc mismatch')

            if i != r:
                raise Bad('i != r')

            P = S - 48 - X
            row['off'] = st
            row['S'] = S
            row['t'] = t_val
            row['d'] = d
            row['sess'] = sess
            row['seq'] = seq
            row['code'] = code
            row['grid'] = grid
            row['X'] = X
            row['P'] = P

            # TLV parsing
            tl_region = rb[44 + P:S - 4]
            tlvs = []
            tp = 0
            last_tid = 0
            while tp < len(tl_region):
                if tp + 4 > len(tl_region):
                    raise Bad('TLV header truncated')
                tag, tl_len = struct.unpack_from('<HH', tl_region, tp)
                tp += 4
                if tp + tl_len > len(tl_region):
                    raise Bad('TLV value truncated')
                tid = tag & 0x7FFF
                if tid == 0 or tid <= last_tid:
                    raise Bad('TLV tid not strictly increasing')
                last_tid = tid
                val = tl_region[tp:tp + tl_len]
                tp += tl_len
                tlvs.append((tag, val))

            has_8009 = any(tag == 0x8009 for tag, _ in tlvs)

            # Channel count and calibration
            if grid == 0:
                N = N0
                gcal = cal0
            elif grid != 0 and not bit0:
                raise Bad('grid!=0 but bit0 not set')
            elif grid == 255:
                if not has_8009:
                    raise Bad('grid 255 requires TLV 0x8009')
                eight009s = [(tag, val) for tag, val in tlvs if tag == 0x8009]
                if len(eight009s) != 1:
                    raise Bad('grid 255: expected exactly one 0x8009')
                _, val8 = eight009s[0]
                if len(val8) < 5:
                    raise Bad('grid 255: TLV value too short')
                N = struct.unpack_from('<I', val8, 0)[0]
                K = val8[4]
                if len(val8) != 5 + 8 * K:
                    raise Bad('grid 255: length mismatch')
                if K > 33:
                    raise Bad('grid 255: K > 33')
                if K == 0:
                    gcal = None
                else:
                    gcal = list(struct.unpack_from('<%dd' % K, val8, 5))
                if not (1 <= N <= 65536):
                    raise Bad('grid 255: N out of range')
            else:
                if has_8009:
                    raise Bad('0x8009 present with grid!=255')
                if grid not in grids:
                    raise Bad('grid %d not in metadata grids' % grid)
                N, gcal = grids[grid]

            if P > 4 * N:
                raise Bad('P > 4*N')

            # Spectrum decode
            spec_data = rb[44:44 + P]
            if code == 0:
                if P != 0:
                    raise Bad('code 0 but P != 0')
                counts = [0] * N
            elif code in (1, 2, 4):
                if P != code * N:
                    raise Bad('code %d: P != code*N' % code)
                fmt_map = {1: 'B', 2: 'H', 4: 'I'}
                counts = list(struct.unpack_from('<%d%s' % (N, fmt_map[code]), spec_data, 0))
            elif code == 64:
                counts = g64_decode(spec_data, N, rep['notes'])
            else:
                raise Bad('unknown spectrum code %d' % code)

            # TLV interpretation
            dec = {}
            for tag, val in tlvs:
                tid = tag & 0x7FFF
                if tag == 0x8009:
                    continue
                if tag == 0x800A:
                    if len(val) != 10:
                        raise Bad('TLV 0x800A bad length')
                    a, b, c = struct.unpack_from('<HII', val, 0)
                    dec['0x800A'] = [a, b, c]
                    continue
                if tid in fields:
                    dec[fields[tid]] = val.hex()
                    continue
                if tid in (1, 2, 3, 4, 5, 7):
                    if tid == 1:
                        if len(val) != 16:
                            raise Bad('TLV 1 bad length')
                        x, y = struct.unpack_from('<dd', val, 0)
                        dec['geo'] = [x, y]
                    elif tid == 2:
                        if len(val) != 4:
                            raise Bad('TLV 2 bad length')
                        dec['dose'] = struct.unpack_from('<f', val, 0)[0]
                    elif tid == 3:
                        if len(val) != 4:
                            raise Bad('TLV 3 bad length')
                        dec['temp'] = struct.unpack_from('<f', val, 0)[0]
                    elif tid == 4:
                        if len(val) != 8:
                            raise Bad('TLV 4 bad length')
                        fl2, sat_ch, sat_lost = struct.unpack_from('<HHI', val, 0)
                        if sat_ch > N:
                            raise Bad('sat_ch > N')
                        dec['sat'] = [fl2, sat_ch, sat_lost]
                    elif tid == 5:
                        if len(val) != 8:
                            raise Bad('TLV 5 bad length')
                        dec['t_start'] = struct.unpack_from('<q', val, 0)[0]
                    elif tid == 7:
                        if len(val) != 8:
                            raise Bad('TLV 7 bad length')
                        dec['elapsed'] = struct.unpack_from('<Q', val, 0)[0]
                    continue
                if tid == 8:
                    if minor >= 1:
                        sv = strict_json(val)
                        if not isinstance(sv, dict) or len(sv) == 0:
                            raise Bad('TLV 8: not a non-empty dict')
                        dec['tlv8'] = json.loads(val.decode('utf-8', errors='strict'))
                    continue
                if tag & 0x8000:
                    raise Bad('unknown mandatory')
                dec['unknown_%d' % tid] = val.hex()
                if tid >= 16384:
                    rep['errors'].append('row %d: private id not in fields' % r)

            # Accounting
            s = sum(counts)
            total += s
            if d:
                total_d += s

            pair_key = (sess, seq)
            if pair_key in pairs:
                rep['notes'].append('row %d: repeated pair (%d,%d) first at row %d' % (r, sess, seq, pairs[pair_key]))
            else:
                pairs[pair_key] = r

            nz = sum(1 for c in counts if c != 0)
            mx = max(counts) if counts else 0

            row['N'] = N
            row['cal'] = gcal
            row['sum'] = s
            row['tlv'] = dec
            row['nz'] = nz
            row['mx'] = mx
            if r == 4 and N > 300:
                row['ch300'] = counts[300]
            row['counts_head'] = counts[:6]

        except Bad as e:
            row['error'] = str(e)
            rep['errors'].append('row %d: %s' % (r, str(e)))
            rows.append(row)
            continue

        rows.append(row)

    rep['total'] = total
    rep['total_d_gt0'] = total_d
    rep['rows'] = rows

    # Sequential scan
    p = A
    n = 0
    while p + 48 <= I and buf[p:p + 4] == b'ROW7':
        S2 = struct.unpack_from('<I', buf, p + 4)[0]
        if S2 < 48 or p + S2 > I:
            break
        p += S2
        n += 1
    rep['seq_scan'] = {'rows': n, 'stop': p, 'I': I}

    return rep


def main():
    paths = sys.argv[1:]
    if not paths:
        print('usage: cleanroom.py FILE [FILE ...]')
        sys.exit(1)
    reports = []
    for path in paths:
        try:
            reports.append(process_file(path))
        except Bad as e:
            reports.append({'file': path, 'fatal': str(e)})
        except Exception as e:
            reports.append({'file': path, 'fatal': '%s: %s' % (type(e).__name__, e)})
    print(json.dumps(reports, ensure_ascii=False, indent=1, default=str))


if __name__ == '__main__':
    main()
