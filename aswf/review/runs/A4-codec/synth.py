import sys, os, json, random, struct
sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mycodec

rnd = random.Random(7)

# ─── Part 1: round-trip and size table ───────────────────────────────────────

NS = [1, 2, 63, 64, 65, 100, 1000, 1023, 1024, 1025, 4096, 8191, 8192, 16384, 65536]

def gen_zeros(n):
    return [0] * n

def gen_ones(n):
    return [1] * n

def gen_max_u32(n):
    return [0xFFFFFFFF] * n

def gen_max_u16(n):
    return [65535] * n

def gen_peak_1e9(n):
    v = [0] * n
    v[n // 2] = 1000000000
    return v

def gen_peak_u32max(n):
    v = [0] * n
    v[n - 1] = 0xFFFFFFFF
    return v

def gen_uniform_u32(n):
    return [rnd.randrange(0, 2**32) for _ in range(n)]

def gen_uniform_u16(n):
    return [rnd.randrange(0, 65536) for _ in range(n)]

def gen_noise_mean3(n):
    return [sum(1 if rnd.random() < 0.5 else 0 for _ in range(6)) for _ in range(n)]

def gen_sparse_1pct(n):
    return [rnd.randrange(1, 200) if rnd.random() < 0.01 else 0 for _ in range(n)]

def gen_alt_0_big(n):
    return [70000 if i % 2 == 0 else 0 for i in range(n)]

BOUNDARY_CYCLE = [0, 1, 2, 3, 4, 15, 16, 255, 256, 65535, 65536, 2**31, 2**32 - 1]

def gen_boundary(n):
    return [BOUNDARY_CYCLE[i % len(BOUNDARY_CYCLE)] for i in range(n)]

GENERATORS = [
    ("zeros", gen_zeros),
    ("ones", gen_ones),
    ("max_u32", gen_max_u32),
    ("max_u16", gen_max_u16),
    ("peak_1e9", gen_peak_1e9),
    ("peak_u32max", gen_peak_u32max),
    ("uniform_u32", gen_uniform_u32),
    ("uniform_u16", gen_uniform_u16),
    ("noise_mean3", gen_noise_mean3),
    ("sparse_1pct", gen_sparse_1pct),
    ("alt_0_big", gen_alt_0_big),
    ("boundary", gen_boundary),
]

records = []
for gen_name, gen_fn in GENERATORS:
    for n in NS:
        vals = gen_fn(n)
        code, p = mycodec.encode(vals)
        back = mycodec.decode(code, p, n)
        ok = back == vals
        g = len(mycodec.g64(vals))
        rec = {
            "gen": gen_name,
            "n": n,
            "code": code,
            "P": len(p),
            "g64_len": g,
            "P_over_4N": len(p) / (4 * n),
            "g64_over_4N": g / (4 * n),
            "ok": ok,
        }
        records.append(rec)

failures = [r for r in records if not r["ok"]]
max_p_ratio = max(records, key=lambda r: r["P_over_4N"])
max_g_ratio = max(records, key=lambda r: r["g64_over_4N"])

print(f"failures: {len(failures)}")
print(f"max P_over_4N: {max_p_ratio['P_over_4N']} at gen={max_p_ratio['gen']}, n={max_p_ratio['n']}")
print(f"max g64_over_4N: {max_g_ratio['g64_over_4N']} at gen={max_g_ratio['gen']}, n={max_g_ratio['n']}")
for r in records:
    print(json.dumps(r))

# ─── Part 2: rejection checks ─────────────────────────────────────────────────

bad_inputs = [[-1], [1.5], [2**32], [True], [1, None]]
for bad in bad_inputs:
    try:
        result = mycodec.encode(bad)
        print(f"ACCEPTED {bad!r} -> {result!r}")
    except (ValueError, TypeError) as e:
        print(f"REJECT {bad!r} ({type(e).__name__}: {e})")

# ─── Part 3: spec example ─────────────────────────────────────────────────────

code3, payload3 = mycodec.encode([1, 0, 3, 4, 0])
print(f"encode([1,0,3,4,0]) -> code={code3}, payload={payload3.hex()}")
expected = bytes.fromhex('04014300')
print(f"expected 04014300: match={payload3 == expected}")

decoded3 = mycodec.decode(64, bytes.fromhex('830082c304000000'), 5)
print(f"decode(64, 830082c304000000, 5) -> {decoded3}")

# ─── Part 4: random fuzz of decoder ───────────────────────────────────────────

n_choices = [1, 5, 63, 64, 65, 130]
code_choices = [0, 1, 2, 4, 64]
valerror_count = 0
success_count = 0
other_count = 0
other_examples = []
non_canonical = 0

for _ in range(20000):
    n = rnd.choice(n_choices)
    data = bytes(rnd.randrange(256) for _ in range(rnd.randrange(0, 4 * n + 1)))
    code = rnd.choice(code_choices)
    try:
        decoded = mycodec.decode(code, data, n)
        success_count += 1
        try:
            recode, rp = mycodec.encode(decoded)
            if recode != code or rp != data:
                non_canonical += 1
        except (ValueError, TypeError):
            pass
    except ValueError:
        valerror_count += 1
    except Exception as e:
        other_count += 1
        if len(other_examples) < 3:
            other_examples.append(f"{type(e).__name__}: {e}")

print(f"fuzz: ValueError={valerror_count}, success={success_count}, other={other_count}, non_canonical={non_canonical}")
if other_examples:
    print(f"other examples: {other_examples}")

# ─── Part 5: year-long accumulation arithmetic ────────────────────────────────

print("\n── Year-long accumulation ──")
for rows_per_second in [1, 1/10, 1/60]:
    rows_year = int(365 * 86400 * rows_per_second)
    index_bytes = 8 * rows_year
    fixed_overhead = 56 * rows_year
    print(f"rows_per_second={rows_per_second}: rows_year={rows_year}, index_bytes={index_bytes}, fixed_row_overhead={fixed_overhead}")

print()
for cps in [1, 10, 68.1, 100, 1000]:
    year_counts = cps * 365 * 86400
    over_31 = year_counts > 2**31 - 1
    over_32 = year_counts > 2**32 - 1
    print(f"cps={cps}: year_counts={year_counts:.2f}, >2**31-1: {over_31}, >2**32-1: {over_32}")
