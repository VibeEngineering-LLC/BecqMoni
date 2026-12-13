import sys
import os
import struct
import zlib

sys.stdout.reconfigure(encoding='utf-8')

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'files')
os.makedirs(OUT, exist_ok=True)


def crc(b):
    return zlib.crc32(b) & 0xffffffff


def row(i, tlv=b'', code=0, payload=b'', grid=0, sess=1, seq=None, t=-(1 << 63), d=1000000):
    if seq is None:
        seq = i
    size = 48 + len(payload) + len(tlv)
    head = struct.pack('<4sIQqQIIBBH', b'ROW7', size, i, t, d, sess, seq, code, grid, len(tlv))
    body = head + payload + tlv
    return body + struct.pack('<I', crc(body))


def build(name, js, n=2, minor=1, mask=0, rows=()):
    if isinstance(js, str):
        js = js.encode('utf-8')
    pre = struct.pack('<4sHHIHBBIII', b'ASW7', 7, minor, len(js), n & 0xffff, 0, 0, mask, 0, crc(b''))
    h = crc(pre + js)
    data = bytearray(pre + struct.pack('<I', h) + js)
    offsets = []
    for r in rows:
        offsets.append(len(data))
        data.extend(r)
    ix = len(data)
    index = b''.join(struct.pack('<Q', o) for o in offsets)
    data.extend(index)
    end = struct.pack('<4sIQQIII', b'END7', 0, len(rows), ix, crc(index), h, 0)
    data.extend(end)
    data.extend(struct.pack('<I', crc(end)))
    path = os.path.join(OUT, name)
    with open(path, 'wb') as f:
        f.write(data)
    total_size = len(data)
    print(name, total_size, 'json', len(js), 'rows', len(rows))
    return path


# --- main ---

HDR = '{"kind":"export","source":"native"'

# 1
d = (1048576 - len(HDR) - 6) // 2
build('h1_deep_header.aswf', HDR + ',"x":' + '[' * d + ']' * d + '}')

# 2
k = (65535 - 6) // 2
tele = ('{"a":' + '[' * (k - 3) + ']' * (k - 3) + '}').encode()
build('h2_deep_tlv8.aswf', HDR + '}', rows=[row(0, struct.pack('<HH', 8, len(tele)) + tele)])

# 3
lit = (1048576 - len(HDR) - 8) // 5
build('h3_literals_header.aswf', HDR + ',"x":[' + 'true,' * (lit - 1) + 'true]}')

# 4
build('h4_grid_key_nfe.aswf', HDR + ',"grids":{"x":{"channels":2}}}', mask=1)

# 5
build('h5_dupkey_calibration.aswf', HDR + ',"calibration":[0,1],"calibration":[0,2]}')

# 6
build('h6_lenient_json.aswf', "{'kind':'export',source:native,calibration:[0,010]}")

# 7
build('h7_1e400_original.aswf', HDR + ',"original":{"x":1e400}}')

# 8
nan = struct.pack('<HH', 3, 4) + struct.pack('<I', 0x7fc00000)
build('h8_tlv3_nan.aswf', HDR + '}', rows=[row(0, nan)])

# 9
R = int(sys.argv[1]) if len(sys.argv) > 1 else 100000
build('h9_many_rows.aswf', HDR + '}', rows=[row(i) for i in range(R)])
