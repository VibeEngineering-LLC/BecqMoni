import sys
sys.stdout.reconfigure(encoding='utf-8')
year = 365*86400
src = {"TXT 8192": (2333131, 6620, 20), "RC-Android 2217": (1689251, 2217, 12), "iOS 22200": (1112750, 22200, 0)}
tlv9 = 4 + 5 + 8*3  # TLV header + N,K + 3 coeffs
print("TLV9 K=3 bytes/row", tlv9)
for step in (1, 10, 60):
    R = year // step
    print(f"step {step}s: rows {R}, index {8*R} B, TLV9 overhead {tlv9*R} B")
    for k, (p, r, x) in src.items():
        per = 56 + p / r + x
        print(f"   {k}: avg P {p/r:.1f} B, row {per:.1f} B, year {per*R/1e9:.2f} GB, TLV9 share {tlv9/per*100:.1f}%")
