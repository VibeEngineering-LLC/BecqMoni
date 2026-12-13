# Spec: parse.py — standalone ASWF7 binary dumper (Python 3.9+, stdlib only)

Usage: `python -I parse.py FILE [FILE...]`. First line of script: `import sys, struct, zlib, json, hashlib`, then `sys.stdout.reconfigure(encoding='utf-8')`.
For each FILE: read all bytes; on any exception print `FAIL <path> <ExcType> <msg>` and continue to the next file. Use `assert` for checks with a message.

All integers little-endian. crc(b) = zlib.crc32(b) & 0xFFFFFFFF.

## Header (offset 0)
- [0:4] must be b"ASW7".
- struct '<HHIHBBIIII' at offset 4 -> major, minor, J, N0raw, B, z15, mask, z20, crcL, H.
- N0 = 65536 if N0raw == 0 and (mask & 1) else N0raw.
- js = raw[32:32+J]. Assert crc(raw[0:28] + js) == H.
- meta = json.loads(js.decode('utf-8'), object_pairs_hook=f) where f raises ValueError("dup key") if keys repeat, else returns dict.
- Print `F`, sha256 hex of file, all header fields, and the JSON text (first 2000 chars).
- L = 4*N0*B; A = 32+J+L; base = raw[32+J:A]; assert crc(base) == crcL.
- B==1: baseline = u32[N0]; B==2: f64[N0]; else None. Print first 5 values and sum.

## Terminator (last 40 bytes)
- t = raw[F-40:]; assert t[0:4]==b"END7"; struct '<IQQIIII' at offset 4 of t -> z4, R, I, crcI, Hc, z32, crcT.
- assert crc(t[0:36]) == crcT and Hc == H. Print z4, R, I, z32.
- assert A <= I <= F-40, (F-40-I) % 8 == 0, (F-40-I)//8 == R, crc(raw[I:F-40]) == crcI.
- idx = R u64 values at I.

## Rows, for r in range(R)
- st = idx[r]; en = idx[r+1] if r+1<R else I; row = raw[st:en]; assert row[0:4]==b"ROW7".
- struct '<IQqQIIBBH' at offset 4 of row -> S, i, t, d, sess, seq, code, grid, X. Assert S == len(row) and i == r.
- assert crc(row[:S-4]) == u32 at row[S-4:S].
- P = S-48-X. TLV bytes = row[44+P:S-4]. Parse TLV list: repeated (u16 tag, u16 len, value bytes). Assert consumed exactly X. Assert ids (tag & 0x7FFF) strictly increasing.
- Channel count N and calibration cal:
  - grid==0: N=N0, cal=meta.get('calibration').
  - grid==255: value v of the TLV with tag 0x8009: N,K = struct '<IB' at 0; cal = K f64 at offset 5.
  - else: g = meta['grids'][str(grid)]; N = g['channels']; cal = g.get('calibration').
- sp = row[44:44+P]. Decode counts c (list of N ints) by code:
  - 0: assert P==0, all zeros.
  - 1,2,4: assert P == code*N, unpack N values '<B'/'<H'/'<I'.
  - 64: c = g64_decode(sp, N, notes).
  - else raise ValueError.
- e300 = sum(a*300**k for k,a in enumerate(cal)) if cal and N>300 else None.
- Print one line: r, code, grid, N, P, X, t, d, sess, seq, sum(c), list of (hex(tag), len), e300, cal.
- For each TLV: id 8 -> print value decoded utf-8; id 4 -> print struct '<HHI'; id 3 -> print '<f'; id 16384 -> print hex; id 1 -> '<dd'; id 2 -> '<f'; id 5 -> '<q'; id 7 -> '<Q'.
- If r==4 and N>300 print c[295:306].
- Accumulate total += sum(c). After loop print `TOTAL`, total, and notes list.

## g64_decode(p, N, notes)
out=[0]*N; pos=0; ch=0. While ch < N: m=min(64, N-ch); desc=p[pos]; pos+=1.
- desc 0: nothing.
- desc in (1,2,4,8,16,32): w=desc; ln=(m*w+7)//8; data=p[pos:pos+ln] (assert full length); pos+=ln; v=int.from_bytes(data,'little'); out[ch+j]=(v>>(j*w)) & ((1<<w)-1) for j in range(m); if v>>(m*w) != 0: notes.append("pad bits nonzero").
- 129<=desc<=192: k=desc-128; assert k<=m; last=-1; repeat k times: b=p[pos]; pos+=1; idx=b&63; hi=b>>6; assert last<idx<m; last=idx; if hi<3: val=hi+1 else: val=u32 at pos, pos+=4, if val<4 notes.append("sparse u32<4"); out[ch+idx]=val.
- else raise ValueError("bad desc").
- ch += m.
After loop assert pos == len(p). Return out.
