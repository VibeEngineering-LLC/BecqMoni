#!/usr/bin/env python3
import sys
import struct
import zlib
import tracemalloc
import os

sys.stdout.reconfigure(encoding='utf-8')


def u32(buf, off):
    return struct.unpack_from('<I', buf, off)[0]


def walk(path):
    with open(path, 'rb') as f:
        b = f.read()
    assert b[:4] == b'ASW7', f"Bad magic in {path}"
    major, minor, J, n0, B = struct.unpack_from('<HHIHB', b, 4)
    if n0 == 0:
        n0 = 65536
    A = 32 + J + 4 * n0 * B
    F = len(b)
    end = b[F - 40:]
    R, I = struct.unpack_from('<QQ', end, 8)
    stored = list(struct.unpack_from(f'<{R}Q', b, I))

    pos = A
    rebuilt = []
    while pos + 48 <= I and b[pos:pos + 4] == b'ROW7':
        S = u32(b, pos + 4)
        if pos + S > I or zlib.crc32(b[pos:pos + S - 4]) != u32(b, pos + S - 4):
            break
        rebuilt.append(pos)
        pos += S

    filename = os.path.basename(path)
    print(f"{filename} {F} {A} {R} {I}")
    print(f"rebuilt_equals_stored {rebuilt == stored}")
    print(f"chain_ends_at_I {pos == I}")
    print(f"end7_crc_ok {zlib.crc32(end[:36]) == u32(end, 36)}")
    return b, A, I, stored


def main():
    root = sys.argv[1]
    YEAR = 365 * 86400

    # --- Part 1.1 ---
    print(f"rows_year {YEAR}")
    print(f"index_bytes_year {8 * YEAR}")
    print(f"index_mib_year {8 * YEAR / 2**20:.2f}")

    # --- Part 1.2 ---
    CORPUS = [
        ("v6", 82, 8192, 271792, 36),
        ("TXT", 6620, 8192, 2333131, 20),
        ("A495", 495, 1024, 37421, 0),
        ("A2217", 2217, 1024, 1689251, 0),
        ("iOS22200", 22200, 1024, 1112750, 0),
        ("iOS641", 641, 1024, 361586, 0),
    ]
    for name, rows, channels, g64_bytes, x_bytes in CORPUS:
        p = g64_bytes / rows
        row = 48 + p + x_bytes
        total = row + 8
        year_gib = total * YEAR / 2**30
        days_to_fat = (2**32 - 1) / total / 86400
        print(f"{name} {channels} {p:.1f} {row:.1f} {year_gib:.2f} {days_to_fat:.1f}")

    # --- Part 1.3 ---
    for n in (4096, 8192, 16384):
        row_u32 = 48 + 4 * n
        total = row_u32 + 8
        print(f"RAWu32 {n} {row_u32 - 48:.1f} {row_u32:.1f} {total * YEAR / 2**30:.2f} {(2**32 - 1) / total / 86400:.1f}")

        row_u16 = 48 + 2 * n
        total = row_u16 + 8
        print(f"RAWu16 {n} {row_u16 - 48:.1f} {row_u16:.1f} {total * YEAR / 2**30:.2f} {(2**32 - 1) / total / 86400:.1f}")

        row_g64 = 48 + 3314.5 * n / 8192 + 36
        total = row_g64 + 8
        print(f"G64v6density {n} {row_g64 - 48:.1f} {row_g64:.1f} {total * YEAR / 2**30:.2f} {(2**32 - 1) / total / 86400:.1f}")

    # --- Part 1.4 ---
    for k in (2, 3):
        bsz = 9 + 8 * k
        mib_year = bsz * YEAR / 2**20
        print(f"inline_grid_k {k} {bsz} {mib_year:.2f}")

    # --- Part 1.5 ---
    print(f"u32_wrap_years {2**32 / YEAR:.4f}")
    print(f"int32_years {(2**31 - 1) / YEAR:.4f}")
    print(f"i64_100ns_max_year {1970 + (2**63 - 1) / 1e7 / (365.2425 * 86400):.4f}")
    print(f"uint32_unix_max_year {1970 + (2**32 - 1) / (365.2425 * 86400):.4f}")

    # --- Part 1.6 ---
    tracemalloc.start()
    s = set()
    for i in range(1_000_000):
        s.add((1, i + 10**6))
    current, _peak = tracemalloc.get_traced_memory()
    bytes_per_entry = current / 1_000_000
    projected_gib = bytes_per_entry * YEAR / 2**30
    print(f"mem_bytes_per_entry {bytes_per_entry:.2f}")
    print(f"mem_projected_gib {projected_gib:.2f}")
    tracemalloc.stop()

    # --- Part 1.7 ---
    print(f"estimate_8B {8 * YEAR / 2**20:.2f}")
    print(f"estimate_20B {20 * YEAR / 2**20:.2f}")
    print(f"estimate_48B {48 * YEAR / 2**20:.2f}")
    print(f"estimate_64B {64 * YEAR / 2**20:.2f}")

    # --- Part 1.8 ---
    for label, ms in (("PC", 15.686), ("AndroidEmu", 40.810)):
        us = ms * 1000 / 6620
        seconds_year = us * YEAR / 1e6
        print(f"{label} {us:.4f} {seconds_year:.2f}")

    # --- Part 1.9 ---
    gib = (48 + 352.4 + 20 + 8) * YEAR / 2**30
    for mbps in (20, 50, 100):
        seconds = gib * 2**30 / mbps / 1e6
        print(f"transfer_{mbps} {seconds:.2f}")

    # --- Part 2 ---
    for fname in ("sample.aswf", "sdk.aswf", "demo.aswf", "mixed.aswf"):
        path = os.path.join(root, fname)
        b, A, I, stored = walk(path)

        if fname == "demo.aswf":
            bb = bytearray(b)
            flip_off = stored[1] + 50
            bb[flip_off] ^= 1
            print(f"bitflip_offset {flip_off}")

            # Prefix scan on bb
            pos = A
            ok = 0
            while pos + 48 <= I and bb[pos:pos + 4] == b'ROW7':
                S = u32(bb, pos + 4)
                if pos + S > I or zlib.crc32(bb[pos:pos + S - 4]) != u32(bb, pos + S - 4):
                    break
                ok += 1
                pos += S
            print(f"prefix_accepted {ok}")

            intact_after = 0
            for k in range(2, len(stored)):
                st = stored[k]
                en = stored[k + 1] if k + 1 < len(stored) else I
                if zlib.crc32(bb[st:en - 4]) == u32(bb, en - 4):
                    intact_after += 1
            print(f"intact_after {intact_after}")

            cut = I + 8 * 3 + 5
            print(f"trunc_cut {cut} {b[cut - 13:cut].hex()} {b[cut - 40:cut - 36].hex()}")


if __name__ == "__main__":
    main()
