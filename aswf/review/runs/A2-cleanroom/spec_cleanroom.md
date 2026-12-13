Write ONE self-contained Python 3.10+ script (stdlib only: sys, struct, zlib, json, math). Output only the Python code, no markdown fences, no prose.

Purpose: read-only decoder/validator for a binary container "ASWF 7". CLI: `python -I cleanroom.py FILE [FILE ...]`. For every file build a dict report; print `json.dumps(list_of_reports, ensure_ascii=False, indent=1, default=str)`. First line after imports: `sys.stdout.reconfigure(encoding='utf-8')`. ASCII-only source.

Helpers:
- `crc(b) = zlib.crc32(b) & 0xFFFFFFFF`; `assert crc(b'123456789') == 0xCBF43926` at import.
- `class Bad(Exception)`. Fatal problems raise Bad; per-file top-level catches Bad -> report `{'file':path,'fatal':str(e)}`.
- Per-row problems: catch Bad inside the row loop, store `row['error']`, append `'row %d: %s'` to `rep['errors']`, continue with next row.
- Non-fatal oddities go to `rep['notes']` (list of str). Recoverable violations go to `rep['errors']`.

All integers little-endian, no padding. Read whole file into `buf` (bytes), F = len(buf).

## Strict JSON `strict_json(raw_bytes) -> dict`
- reject if starts with UTF-8 BOM bytes EF BB BF; decode with 'utf-8' strict.
- `json.loads(text, object_pairs_hook=H, parse_constant=C, parse_float=Num, parse_int=Num)` where H raises Bad on duplicate key in the same object, C raises Bad (NaN/Infinity), and `class Num(str)` keeps numeric tokens verbatim.
- root must be dict; nesting depth of dict/list including root must be <= 16 (raise Bad); any str key/value containing a code point in 0xD800..0xDFFF -> Bad.
- `to_f64(tok)`: tok must be Num, `v=float(tok)`, must be finite, return `v+0.0`.
- `calib(lst)`: list of length 1..33 of to_f64 values.
- `dec_u(s)`: True if s is str, ascii digits only, and either '0' or not starting with '0'.

## Header (offsets from 0)
0: 4 bytes must be b'ASW7'. Then `struct.unpack_from('<HHIHBBIIII', buf, 4)` gives major(4), minor(6), J(8), n0raw(12), B(14), r15(15), mask(16), r20(20), crc_base(24), H(28). Need F >= 32.
Checks in order: major==7; r15==0 and r20==0; `mask & ~1 == 0` (else Bad); bit0 = mask&1; if bit0 and minor==0 -> errors 'bit0 in minor=0'; 2<=J<=1048576; F-32 >= J; `crc(buf[0:28]+buf[32:32+J]) == H` else Bad('H crc').
N0: if bit0: 65536 if n0raw==0 else n0raw. Else N0=n0raw and must be 2..8192.
meta = strict_json(buf[32:32+J]); also store `rep['json'] = json.loads(...)` plain.
B in (0,1,2) else Bad. L = 4*N0*B. A = 32+J+L. If B: need F-(32+J) >= L; raw=buf[32+J:A]; crc(raw) must equal crc_base else errors 'baseline crc'; B==1 -> N0 u32 values; B==2 -> N0 f64 values, each must be finite, >=0, and not negative zero (else note). Store `baseline_sum`, `baseline_head` (first 3). If B==0 and crc_base!=0 -> errors.
Store rep['hdr'] (all header fields, crc as '%08X'), rep['N0'], rep['A'], rep['L'].

Metadata: 'kind' and 'source' must be str; kind in segment/stitched/export; source in aswf6/atom3/rc-android/rc-ios/native (errors otherwise). cal0 = calib(meta['calibration']) if present else None.
grids: if 'grids' in meta and minor>=1: if not bit0 -> errors. For each key k, value v: key must satisfy dec_u and 1<=int(k)<=254 (errors); v['channels'] must be a Num made only of digits (errors, skip) ; n=int, 1..65536 (errors); grids[int(k)] = (n, calib(v['calibration']) if 'calibration' in v else None). rep['grids'] = {k:[n,cal]}.
fields: if 'fields' in meta: each key dec_u and 16384..32767 (errors); fields[int(k)] = name.

## Trailer (last 40 bytes)
Need F >= A+40 else Bad('unfinished'). t = buf[F-40:]. t[0:4]==b'END7' else Bad. `struct.unpack_from('<IQQIIII', t, 4)` -> z4, R, I, crc_idx, Hcopy, z32, crc_t. crc(t[0:36])==crc_t else Bad. z4 or z32 nonzero -> errors. Hcopy==H else Bad. A<=I<=F-40 else Bad. (F-40-I)%8==0 and (F-40-I)//8==R else Bad. R <= (I-A)//48 else Bad. R==0 requires I==A. crc(buf[I:F-40]) != crc_idx -> errors 'index crc'. offs = R u64 at I. If R and offs[0]!=A -> errors. rep['trailer']={R,I,crc_idx hex}.

## Rows: for r in range(R)
st=offs[r]; en=offs[r+1] if r+1<R else I. If not (A<=st<en<=I): errors and break. rb=buf[st:en].
Row layout: 0 b'ROW7'; then `struct.unpack_from('<IQqQIIBBH', rb, 4)` -> S(4), i(8), t(16), d(24), sess(32), seq(36), code(40), grid(41), X(42). Spectrum payload at 44, length P = S-48-X; then X bytes TLV; last 4 bytes u32 CRC of rb[0:S-4].
Checks: len(rb)>=48 and magic; S==len(rb); nmax=65536 if bit0 else 8192; 48+X <= S <= 48+X+4*nmax; CRC; i==r.
TLV region tl = rb[44+P:S-4]: loop: need 4 bytes header `<HH` tag,len; need len bytes; tid=tag&0x7FFF; tid!=0 and strictly increasing (Bad otherwise). Collect list of (tag, value_bytes).
Channel count N and calibration gcal:
- grid==0: N=N0, gcal=cal0.
- grid!=0 and not bit0: Bad.
- grid==255: exactly one TLV with tag==0x8009 else Bad; value: u32 N, u8 K, then K f64; len must be 5+8*K and K<=33; gcal = list or None when K==0; 1<=N<=65536.
- else grid must be in grids (Bad otherwise): N,gcal = grids[grid].
- tag 0x8009 present with grid!=255 -> Bad.
P <= 4*N else Bad.
Spectrum code: 0 -> P must be 0, counts=[0]*N. 1/2/4 -> P == code*N exactly, unpack u8/u16/u32 array. 64 -> G64 below. Other -> Bad.

## G64 decode g64(data, N, notes) -> list
counts=[0]*N; p=0; ch=0; group=0. While ch<N: m=min(64,N-ch); need p<len(data); desc=data[p]; p+=1.
- desc==0: m zeros.
- desc in (1,2,4,8,16,32): w=desc; nb=(m*w+7)//8 bytes (need available); v=int.from_bytes(those, 'little'); value j = (v >> (j*w)) & ((1<<w)-1); if v >> (m*w) != 0 -> notes 'nonzero padding group %d'.
- 129<=desc<=192: k=desc-128, need k<=m. k entries: byte b: idx=b&63, hi=b>>6; idx strictly increasing and idx<m; hi 0,1,2 -> value 1,2,3; hi 3 -> next u32 LE value which must be >=4. counts[ch+idx]=value.
- other desc -> Bad.
ch+=m; group+=1. At end p must equal len(data) else Bad('g64 did not exhaust P').

## TLV interpretation (dict dec)
id1 len16 '<dd' geo; id2 len4 '<f' dose; id3 len4 '<f' temp; id4 len8 '<HHI' -> (flags,sat_ch,sat_lost), sat_ch>N -> Bad; id5 len8 '<q' t_start; id7 len8 '<Q' elapsed; id8 when minor>=1: strict_json(value) must be non-empty dict, store plain json.loads; tag 0x8009 skip; tag 0x800A len10 '<HII'; tid in fields -> dec[fields[tid]] = value.hex(); tid in 1..7 with wrong length -> Bad; other with tag&0x8000 -> Bad('unknown mandatory'); otherwise dec['unknown_%d'%tid]=hex and if tid>=16384 errors 'private id not in fields'.

## Accounting
pairs dict (sess,seq)->first r; repeated pair -> notes. s=sum(counts); total+=s; if d: total_d+=s.
row dict fields: r, off, S, t, d, sess, seq, code, grid, X, P, N, cal, sum, tlv(dec), nz (count nonzero), mx (max), and if r==4 and N>300: ch300=counts[300]. Also store `counts_head` = counts[:6].
rep['total'], rep['total_d_gt0'].

## Sequential scan (no index)
p=A; n=0; while p+48<=I and buf[p:p+4]==b'ROW7': S=u32 at p+4; if S<48 or p+S>I break; p+=S; n+=1. rep['seq_scan']={rows:n, stop:p, I:I}.
