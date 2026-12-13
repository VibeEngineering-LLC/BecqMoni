import sys, struct, json, collections
sys.stdout.reconfigure(encoding='utf-8')
for path in sys.argv[1:]:
    b = open(path, 'rb').read()
    _, maj, mnr, J, n0, B, _, mask = struct.unpack_from('<4sHHIHBBI', b)
    n0 = n0 or 65536; A = 32 + J + 4*n0*B; meta = json.loads(b[32:32+J])
    base = b[32+J:A]; R, I = struct.unpack_from('<QQ', b, len(b)-32)
    offs = struct.unpack_from('<%dQ' % R, b, I) + (I,)
    desc, tlv, codes, d0, tnone = collections.Counter(), collections.Counter(), collections.Counter(), 0, 0
    for k in range(R):
        s, e = offs[k], offs[k+1]
        _, S, i, t, d, ses, seq, code, grid, X = struct.unpack_from('<4sIQqQIIBBH', b, s)
        codes[code] += 1; d0 += d == 0; tnone += t == -(1 << 63)
        p, q = s+44, e-4-X
        if code == 64:
            for g in range(0, n0 if grid == 0 else 0, 64):
                w = b[p]; desc[w] += 1; m = min(64, n0-g); p += 1
                p += (m*w+7)//8 if w <= 32 else sum(5 if b[p+z] >> 6 == 3 else 1 for z in range(0)) or 0
        while q < e-4:
            tag, L = struct.unpack_from('<HH', b, q); tlv[tag] += 1; q += 4+L
    print(path.split('/')[-1], 'minor', mnr, 'mask', mask, 'N0', n0, 'B', B, 'R', R, 'A', A,
          'kind', meta.get('kind'), 'src', meta.get('source'), 'base_nonzero', sum(x != 0 for x in base),
          'len', len(base), 'codes', dict(codes), 'tlv', dict(tlv), 'd0', d0, 'tnone', tnone)
