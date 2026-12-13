import sys, struct, zlib
c = lambda b: zlib.crc32(b) & 0xffffffff
js = b"{'kind':'export',source:native}"
pre = struct.pack('<4sHHIHBBIII', b'ASW7', 7, 1, len(js), 2, 0, 0, 0, 0, c(b''))
h = c(pre + js); body = pre + struct.pack('<I', h) + js
end = struct.pack('<4sIQQIII', b'END7', 0, 0, len(body), c(b''), h, 0)
open('files/h6b_lenient_noOctal.aswf', 'wb').write(body + end + struct.pack('<I', c(end)))
