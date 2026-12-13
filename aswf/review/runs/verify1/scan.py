import sys, struct, zlib
sys.stdout.reconfigure(encoding='utf-8')
d = bytearray(open(sys.argv[1], 'rb').read()); flip = int(sys.argv[2]) if len(sys.argv) > 2 else -1
J = struct.unpack_from('<I', d, 8)[0]; N0 = struct.unpack_from('<H', d, 12)[0] or 65536; B = d[14]
A = 32 + J + 4 * N0 * B
magic, _, R, I, icrc, h, _, fcrc = struct.unpack_from('<4sIQQIIII', d, len(d) - 40)
idx = struct.unpack_from('<%dQ' % R, d, I); offs = list(idx) + [I]
if flip >= 0: d[flip] ^= 1
ok = [zlib.crc32(d[offs[k]:offs[k+1]-4]) == struct.unpack_from('<I', d, offs[k+1]-4)[0] for k in range(R)]
print('F', len(d), 'J', J, 'N0', N0, 'B', B, 'A', A, 'R', R, 'I', I, 'first==A', offs[0] == A)
print('chain S ok', all(offs[k] + struct.unpack_from('<I', d, offs[k]+4)[0] == offs[k+1] for k in range(R)))
pre = next((k for k in range(R) if not ok[k]), R)
print('flip', flip, 'in row', next((k for k in range(R) if offs[k] <= flip < offs[k+1]), None), 'prefix rows', pre, 'valid after', sum(ok[pre+1:]))
