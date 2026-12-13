import sys, struct, zlib, json
sys.stdout.reconfigure(encoding='utf-8')
for p in sys.argv[1:]:
    b = open(p, 'rb').read()
    mg, ma, mi, J, N0, B, z, mask = struct.unpack_from('<4sHHIHBBI', b, 0)
    js = json.loads(b[32:32+J].decode('utf-8'))
    A = 32 + J + 4*(N0 or 65536)*B
    e = b[-40:]; R, I = struct.unpack_from('<QQ', e, 8)
    print(p.split('/')[-1], mg, ma, mi, 'J', J, 'N0', N0, 'B', B, 'mask', mask, 'F', len(b), 'R', R, 'endcrc', zlib.crc32(e[:36]) == struct.unpack_from('<I', e, 36)[0])
    print('  keys', sorted(js.keys()), {k: js[k] for k in js if k not in ('original', 'grids')})
    offs = struct.unpack_from('<%dQ' % R, b, I)
    for i, o in enumerate(offs[:6]):
        S, idx, t, d, ss, sq, code, grid, X = struct.unpack_from('<IQqQIIBBH', b, o+4)
        tl = b[o+S-4-X:o+S-4]; tags = []; q = 0
        while q < len(tl):
            tg, ln = struct.unpack_from('<HH', tl, q); tags.append((hex(tg), tl[q+4:q+4+ln].hex()[:40])); q += 4+ln
        print('  row', i, 'S', S, 't', t, 'd', d, 'ss', ss, 'sq', sq, 'code', code, 'grid', grid, 'X', X, tags)
