import sys, struct, tracemalloc, time
sys.stdout.reconfigure(encoding='utf-8')
# C# SDK Json.Word: s.Substring(p) per literal -> chars copied = sum(len(s)-p)
b = open('files/h3_literals_header.aswf', 'rb').read(); j = struct.unpack_from('<I', b, 8)[0]
s = b[32:32+j].decode(); L = len(s)
ps = [i for i in range(L) if s.startswith('true', i) and s[i-1] in '[,']
chars = sum(L - p for p in ps)
print('literals', len(ps), 'chars_copied', chars, 'bytes_utf16', 2*chars, 'GiB', round(2*chars/2**30, 1))
t = b[32+j:]; # telemetry worst case inside one row: X<=65535
tl = 65535 - 4; tlit = (tl - 7) // 5; tch = sum(tl - (6 + 5*i) for i in range(tlit))
print('tlv8 literals/row', tlit, 'GiB copied per parse', round(2*tch/2**30, 2))
# Python reader.py:140-143 'seen' dict model: (session, seq) -> index
for n in (10**6,):
    tracemalloc.start(); seen = {}
    for i in range(n): seen.setdefault((1, i + 100000), i + 100000)
    cur = tracemalloc.get_traced_memory()[0]; tracemalloc.stop()
    print('python seen entries', n, 'bytes/entry', round(cur / n, 1))
print('rows per GiB at 56 B/row', 2**30 // 56, 'rows per year at 1/s', 365*86400)
