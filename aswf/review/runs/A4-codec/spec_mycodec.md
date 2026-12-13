# Task: write Python 3 module `mycodec.py` (stdlib only, no third-party imports)

Output ONLY the Python source, no prose. Implement exactly the following specification of the "G64" count codec.

## Functions

`enc_group(vals: list[int]) -> bytes` — vals has length m, 1 <= m <= 64.
- top = max(vals). If top == 0 return b'\x00'.
- w = smallest of (1,2,4,8,16,32) with top < (1 << w).
- bit_len = (m*w + 7)//8.
- nz = list of (j, v) for nonzero v (j = local index 0..m-1).
- sp_len = len(nz) + 4 * (number of v in nz with v >= 4).
- If sp_len < bit_len: sparse form: bytearray starting with byte (128 + len(nz)); then for each (j, v) in order: append byte `j | ((min(v,4)-1) << 6)`; if v >= 4 also append struct.pack('<I', v).
- Else bit form: acc = OR of (v << (j*w)) over all j; return bytes([w]) + acc.to_bytes(bit_len, 'little').

`g64(vals) -> bytes` — concatenation of enc_group(vals[s:s+64]) for s in range(0, len(vals), 64).

`encode(vals) -> (code:int, payload:bytes)`:
- every v must be a Python int (bool NOT allowed: check `type(v) is int`) with 0 <= v <= 0xFFFFFFFF, else raise ValueError.
- top = max(vals); if top == 0 return (0, b'').
- raw = 1 if top < 256 else 2 if top < 65536 else 4.
- p = g64(vals). If len(p) < raw*len(vals) return (64, p).
- else return (raw, struct.pack('<%d%s' % (len(vals), {1:'B',2:'H',4:'I'}[raw]), *vals)).

`decode(code:int, data:bytes, n:int) -> list[int]` (raise ValueError with a short message on every violation):
- require 1 <= n <= 65536 and len(data) <= 4*n.
- code 0: data must be empty; return [0]*n.
- code 1/2/4: len(data) must equal n*code; return list of struct.unpack('<%d%s' % (n, {1:'B',2:'H',4:'I'}[code]), data).
- other code than 64: error.
- code 64: out=[0]*n, pos=0. For s in range(0, n, 64): m=min(64, n-s); require pos < len(data); d=data[pos]; pos+=1.
  - d == 0: continue.
  - d in (1,2,4,8,16,32): ln=(m*d+7)//8; require pos+ln <= len(data); acc=int.from_bytes(data[pos:pos+ln],'little'); pos+=ln; out[s+j]=(acc >> (j*d)) & ((1<<d)-1) for j in range(m); require (acc >> (m*d)) == 0 (padding).
  - 129 <= d <= 128+m: last=-1; repeat d-128 times: require pos < len(data); e=data[pos]; pos+=1; j=e & 63; t=e >> 6; require last < j < m; last=j; if t==3: require pos+4 <= len(data); v=struct.unpack_from('<I',data,pos)[0]; pos+=4; require v >= 4; else v=t+1; out[s+j]=v.
  - otherwise error 'descriptor'.
- finally require pos == len(data). Return out.

No main block, no printing.
