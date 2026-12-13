import sys, zipfile, re
sys.stdout.reconfigure(encoding='utf-8')
z = zipfile.ZipFile(sys.argv[1])
for n in sys.argv[2:]:
    d = z.read(n)
    for s in sorted(set(re.findall(rb'[\x20-\x7e]{6,}', d))):
        t = s.decode()
        if re.search(r'(?i)depth|recurs|nest|strict|duplicate|limit', t):
            print(n, '|', t)
