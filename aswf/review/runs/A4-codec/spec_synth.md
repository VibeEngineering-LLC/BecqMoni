# Task: write Python 3 script `synth.py` (stdlib only)

Output ONLY Python source. Header:
```
import sys, os, json, random, struct
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mycodec
```
`mycodec.encode(vals)->(code, payload)`, `mycodec.decode(code, data, n)->list`, `mycodec.g64(vals)->bytes`.
Use `rnd = random.Random(7)`.

## Part 1: round-trip and size table
Channel counts NS = [1, 2, 63, 64, 65, 100, 1000, 1023, 1024, 1025, 4096, 8191, 8192, 16384, 65536].
Generators (each takes n, returns list of n ints):
- zeros: [0]*n
- ones: [1]*n
- max_u32: [0xFFFFFFFF]*n
- max_u16: [65535]*n
- peak_1e9: zeros with value 1000000000 at index n//2
- peak_u32max: zeros with 0xFFFFFFFF at index n-1
- uniform_u32: rnd.randrange(0, 2**32) each
- uniform_u16: rnd.randrange(0, 65536) each
- noise_mean3: each value = sum of 6 rnd.random()<0.5 bernoulli trials (0..6)
- sparse_1pct: each value 0 except with probability 0.01 value rnd.randrange(1,200)
- alt_0_big: value 70000 at even index, 0 at odd index
- boundary: cycle through [0,1,2,3,4,15,16,255,256,65535,65536,2**31,2**32-1]
For each (generator, n): vals=gen(n); code,p=mycodec.encode(vals); back=mycodec.decode(code,p,n); ok = back==vals. g=len(mycodec.g64(vals)). Record dict(gen, n, code, P=len(p), g64_len=g, P_over_4N=len(p)/(4*n), g64_over_4N=g/(4*n), ok).
Print the number of failures (ok False) and the maximum P_over_4N and maximum g64_over_4N with the (gen,n) where reached. Print all records as JSON lines.

## Part 2: rejection checks
For each bad input in [[-1], [1.5], [2**32], [True], [1, None]]: try mycodec.encode(bad); print 'REJECT' with repr(bad) if ValueError or TypeError raised, else print 'ACCEPTED' with repr(bad) and the result.

## Part 3: spec example
Print mycodec.encode([1,0,3,4,0]) as (code, payload.hex()) and compare payload to bytes.fromhex('04014300'); print decode(64, bytes.fromhex('8300 82c3 04000000'.replace(' ','')), 5).

## Part 4: random fuzz of decoder (robustness, must never crash with other exception than ValueError)
For 20000 iterations: n=rnd.choice([1,5,63,64,65,130]); data=bytes(rnd.randrange(256) for _ in range(rnd.randrange(0, 4*n+1))); code=rnd.choice([0,1,2,4,64]); call mycodec.decode inside try; count ValueError, count success, and count other exceptions (print type and first 3 examples). For successes, re-encode the decoded values and count how many re-encodings differ from (code,data) — non-canonical but accepted inputs. Print the counts.

## Part 5: year-long accumulation arithmetic (pure arithmetic, print results)
For rows_per_second in [1, 1/10, 1/60]: rows_year = int(365*86400*rows_per_second). Print rows_year, index bytes = 8*rows_year, fixed row overhead = 56*rows_year (48 header+CRC + 8 index), and for per-channel rate cps in [1, 10, 68.1, 100, 1000]: year counts = cps*365*86400, and whether > 2**31-1 and > 2**32-1.
