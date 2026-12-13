# Spec: build.py — generator of test binary files (format "ASWF7")

Python 3 standard library only (sys, os, struct, zlib). ASCII source. First lines:
`sys.stdout.reconfigure(encoding='utf-8')`. Output dir: folder `files` next to the script
(`os.path.dirname(os.path.abspath(__file__))`), created with `os.makedirs(..., exist_ok=True)`.
`crc(b) = zlib.crc32(b) & 0xffffffff`. All integers little-endian.

## Function row(i, tlv=b'', code=0, payload=b'', grid=0, sess=1, seq=None, t=-(1<<63), d=1000000) -> bytes
seq defaults to i. size = 48 + len(payload) + len(tlv).
head = struct.pack('<4sIQqQIIBBH', b'ROW7', size, i, t, d, sess, seq, code, grid, len(tlv)).
body = head + payload + tlv. Return body + struct.pack('<I', crc(body)).

## Function build(name, js, n=2, minor=1, mask=0, rows=()) -> path
js: str -> encode utf-8 (bytes kept as is).
pre = struct.pack('<4sHHIHBBIII', b'ASW7', 7, minor, len(js), n & 0xffff, 0, 0, mask, 0, crc(b''))  (28 bytes).
h = crc(pre + js). data = bytearray(pre + struct.pack('<I', h) + js).
For each r in rows: remember offset len(data), append r.
ix = len(data). index = concatenation of struct.pack('<Q', offset) for all offsets. Append index.
end = struct.pack('<4sIQQIII', b'END7', 0, number_of_rows, ix, crc(index), h, 0) (36 bytes);
append end + struct.pack('<I', crc(end)). Write file (binary) to OUT/name.
print(name, total_size, 'json', len(js), 'rows', number_of_rows). Return path.

## Main (executed at module level, in this order)
HDR = '{"kind":"export","source":"native"'
1. d = (1048576 - len(HDR) - 6) // 2; build('h1_deep_header.aswf', HDR + ',"x":' + '['*d + ']'*d + '}')
2. k = (65535 - 6) // 2; tele = ('{"a":' + '['*(k-3) + ']'*(k-3) + '}').encode();
   build('h2_deep_tlv8.aswf', HDR + '}', rows=[row(0, struct.pack('<HH', 8, len(tele)) + tele)])
3. lit = (1048576 - len(HDR) - 8) // 5;
   build('h3_literals_header.aswf', HDR + ',"x":[' + 'true,'*(lit-1) + 'true]}')
4. build('h4_grid_key_nfe.aswf', HDR + ',"grids":{"x":{"channels":2}}}', mask=1)
5. build('h5_dupkey_calibration.aswf', HDR + ',"calibration":[0,1],"calibration":[0,2]}')
6. build('h6_lenient_json.aswf', "{'kind':'export',source:native,calibration:[0,010]}")
7. build('h7_1e400_original.aswf', HDR + ',"original":{"x":1e400}}')
8. nan = struct.pack('<HH', 3, 4) + struct.pack('<I', 0x7fc00000);
   build('h8_tlv3_nan.aswf', HDR + '}', rows=[row(0, nan)])
9. R = int(sys.argv[1]) if len(sys.argv) > 1 else 100000;
   build('h9_many_rows.aswf', HDR + '}', rows=[row(i) for i in range(R)])

No other behaviour, no network, no imports beyond those listed.
