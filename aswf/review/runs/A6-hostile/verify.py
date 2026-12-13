import sys, os, struct, zlib, json
sys.stdout.reconfigure(encoding='utf-8')
c = lambda b: zlib.crc32(b) & 0xffffffff
for name in sorted(os.listdir('files')):
    b = open(os.path.join('files', name), 'rb').read()
    j = struct.unpack_from('<I', b, 8)[0]
    ok_h = c(b[:28] + b[32:32+j]) == struct.unpack_from('<I', b, 28)[0]
    e = b[-40:]; r, ix = struct.unpack_from('<QQ', e, 8)
    ok_f = e[:4] == b'END7' and c(e[:36]) == struct.unpack_from('<I', e, 36)[0] and c(b[ix:len(b)-40]) == struct.unpack_from('<I', e, 24)[0]
    offs = struct.unpack_from('<%dQ' % r, b, ix) + (ix,)
    ok_r = all(c(b[offs[i]:offs[i+1]-4]) == struct.unpack_from('<I', b, offs[i+1]-4)[0] for i in range(r))
    try:
        def hook(p):
            assert len(dict(p)) == len(p), 'dup'; return dict(p)
        json.loads(b[32:32+j].decode(), object_pairs_hook=hook, parse_constant=lambda t: (_ for _ in ()).throw(ValueError(t))); js = 'strict-json OK'
    except (ValueError, AssertionError, RecursionError) as ex:
        js = 'strict-json REJECT ' + type(ex).__name__ + ' ' + str(ex)[:50]
    print(name, 'hdrCRC', ok_h, 'footer+indexCRC', ok_f, 'rowCRC', ok_r, 'R', r, '|', js)
