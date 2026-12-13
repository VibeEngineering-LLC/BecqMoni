# Task: write Python 3 script `analyze.py` (stdlib only)

Output ONLY Python source. At the top do:
```
import sys, os, json, struct, zlib
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mycodec
```
`mycodec` provides `encode(vals)->(code, payload)` and `decode(code, data, n)->list[int]`.

Usage: `python analyze.py file1.aswf [file2.aswf ...]`. Files are read fully as bytes (open(path,'rb').read()). All integers little-endian.

## Per file
1. Header: magic = data[0:4] (expect b'ASW7'), major=u16@4, minor=u16@6, J=u32@8, N0=u16@12 (if 0 then 65536), B=u8@14, mask=u32@16. meta = json.loads(data[32:32+J].decode('utf-8')). L = 4*N0*B. A = 32+J+L. F=len(data).
2. grids dict: {0: N0}; if minor>=1 and (mask & 1) and 'grids' in meta: for k,v in meta['grids'].items(): grids[int(k)] = int(v['channels']).
3. Footer = data[F-40:F]: check footer[0:4]==b'END7'; R=u64@8 of footer; I=u64@16 of footer. index = list of R u64 values starting at offset I.
4. For each row i in range(R): off=index[i]; end = index[i+1] if i+1<R else I. S=u32@off+4; check S == end-off. crc_ok = zlib.crc32(data[off:off+S-4]) == u32@(off+S-4). code=data[off+40]; grid=data[off+41]; X=u16@off+42; P=S-48-X. payload=data[off+44:off+44+P]. tlv = data[off+44+P:off+44+P+X].
   - N: if grid != 255: N=grids[grid]. If grid == 255: walk TLVs (u16 tag, u16 len, value) and for tag 0x8009 take N = u32 at value[0:4].
   - vals = mycodec.decode(code, payload, N) (catch exception: count as decode_error, store message, continue).
   - code2, pay2 = mycodec.encode(vals); canonical = (code2 == code and pay2 == payload).
   - For code 64 also count group descriptors: walk payload: for s in range(0,N,64): d=payload[pos]; classify as 'zero' (d==0), 'w<d>' (d in 1,2,4,8,16,32, then skip (m*d+7)//8 bytes), or 'sparse' (129..192, then for each of d-128 entries skip 1 byte and 4 more if entry>>6==3). Keep a dict counter.
   - accumulate: rows, sum_P, sum_X, codes counter (str(code)->count), max value, sum of all values (python int), channel-values count (sum N), dense_u16 = sum(2*N), dense_u32 = sum(4*N), minraw = sum over rows of N * w where w=0 if max(vals)==0 else 1 if max<256 else 2 if max<65536 else 4, non-canonical count, crc failures, rows with N not multiple of 64, set of distinct N.
   - Keep per-grid list of rows (grid id -> list of vals) for the cumulative experiment below (only for rows decoded ok).
5. Cumulative experiment: for each grid id separately, keep running per-channel sum `cum` (python ints) across rows in physical order; after adding row k, encode(cum clipped?) — NO clipping: if any cum value > 0xFFFFFFFF record overflow_rows += 1 and skip encode for that row; else add len(payload) of mycodec.encode(cum) to cum_P. Report cum_P, and the ratio cum_P / sum_P_for_same_rows (sum_P over the same decoded rows).
6. Also baseline: if B==1 sum of u32[N0] at offset 32+J; if B==2 sum of f64 values.

## Output
Print one JSON object per file (json.dumps(..., ensure_ascii=False, indent=1)) with keys: file, F, A, J, N0, B, mask, minor, kind=meta.get('kind'), source=meta.get('source'), R, distinct_N (sorted list), rows_N_not_mult64, sum_P, sum_X, codes, groups, max_value, total_counts, channel_values, dense_u16, dense_u32, minraw, ratio_u16_over_P = dense_u16/sum_P (if sum_P>0), ratio_u32_over_P, ratio_minraw_over_P, ratio_u32_over_F = dense_u32/F, overhead_bytes = F - sum_P, noncanonical, crc_fail, decode_errors (list of up to 5 strings), cum_P, cum_ratio, cum_overflow_rows, baseline_sum.
Wrap per-file processing in try/except and print {'file':..., 'error': repr(e)} on failure.
