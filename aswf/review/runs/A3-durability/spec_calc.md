# Spec: calc.py (Python 3.9+, stdlib only)

Standalone script. First line after imports: `sys.stdout.reconfigure(encoding='utf-8')`. Takes one CLI argument `root` (a directory). Do NOT import any third-party or local modules. Print results as plain lines `key value` (one per line).

## Part 1. Arithmetic (no input files)
Constant YEAR = 365*86400 (one row per second).
1. Print `rows_year`, `index_bytes_year` (= 8*YEAR), `index_mib_year`.
2. List CORPUS of tuples (name, rows, channels, g64_bytes, x_bytes):
   ("v6",82,8192,271792,36), ("TXT",6620,8192,2333131,20), ("A495",495,1024,37421,0), ("A2217",2217,1024,1689251,0), ("iOS22200",22200,1024,1112750,0), ("iOS641",641,1024,361586,0).
   For each: p = g64_bytes/rows; row = 48 + p + x_bytes; total = row + 8. Print name, channels, p (1 decimal), row bytes, year GiB = total*YEAR/2**30 (2 decimals), days_to_fat = (2**32-1)/total/86400 (1 decimal).
3. For n in (4096, 8192, 16384): same output for row = 48 + 4*n (label RAWu32), row = 48 + 2*n (label RAWu16), row = 48 + 3314.5*n/8192 + 36 (label G64v6density).
4. For k in (2,3): b = 9 + 8*k; print `inline_grid_k` k, b, MiB/year = b*YEAR/2**20.
5. Print: `u32_wrap_years` 2**32/YEAR; `int32_years` (2**31-1)/YEAR; `i64_100ns_max_year` 1970 + (2**63-1)/1e7/(365.2425*86400); `uint32_unix_max_year` 1970 + (2**32-1)/(365.2425*86400).
6. Memory measurement: use tracemalloc. start(); build a set and add tuples (1, i + 10**6) for i in range(1_000_000); get current traced memory; print bytes per entry and projected GiB for YEAR entries. stop().
7. Configuration estimates (print as `estimate_...`): 8*YEAR/2**20 MiB, 20*YEAR/2**20, 48*YEAR/2**20, 64*YEAR/2**20.
8. For (label, ms) in (("PC",15.686),("AndroidEmu",40.810)): us = ms*1000/6620; print us per row and seconds for YEAR rows = us*YEAR/1e6.
9. gib = (48+352.4+20+8)*YEAR/2**30; for mbps in (20,50,100): print seconds = gib*2**30/mbps/1e6.

## Part 2. Structural walk of files `sample.aswf`, `sdk.aswf`, `demo.aswf`, `mixed.aswf` in `root`
Function walk(path): read whole file bytes b. Assert b[:4]==b'ASW7'. Unpack '<HHIHB' at offset 4 -> major, minor, J, n0, B. If n0==0: n0=65536. A = 32 + J + 4*n0*B. F=len(b). end=b[F-40:]. R, I = unpack '<QQ' from end at offset 8. stored = list of R u64 ('<%dQ') at offset I.
Rebuild: pos=A; rebuilt=[]; while pos+48 <= I and b[pos:pos+4]==b'ROW7': S = u32 at pos+4; if pos+S > I or zlib.crc32(b[pos:pos+S-4]) != u32 at pos+S-4: break; append pos; pos += S.
Print filename, F, A, R, I, `rebuilt_equals_stored` (rebuilt==stored), `chain_ends_at_I` (pos==I), `end7_crc_ok` (zlib.crc32(end[:36]) == u32 at end offset 36). Return b, A, I, stored.

For demo.aswf additionally:
- bb = bytearray(b); flip bit 0 of byte at offset stored[1]+50.
- Prefix scan on bb exactly like rebuild loop (count accepted rows `ok`).
- intact_after = number of k in range(2, len(stored)) such that, with st=stored[k] and en = stored[k+1] if k+1 < len(stored) else I, zlib.crc32(bb[st:en-4]) equals u32 at en-4.
- Print `bitflip_offset`, `prefix_accepted`, `intact_after`.
- cut = I + 8*3 + 5; print `trunc_cut` cut, hex of b[cut-13:cut], and b[cut-40:cut-36].

Use struct and zlib only. Wrap each u32 read as struct.unpack_from('<I', buf, off)[0].
