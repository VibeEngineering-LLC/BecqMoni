import sys, zipfile, re
sys.stdout.reconfigure(encoding='utf-8')
z = zipfile.ZipFile(sys.argv[1])
names = z.namelist()
print(len(names), [n for n in names if 'org/json' in n][:40])
for n in names:
    if n.startswith('org/json/') and n.endswith('.class'):
        d = z.read(n)
        for pat in (b'NestingDepth', b'Duplicate key', b'maxNestingDepth', b'strictMode', b'StrictMode', b'nesting'):
            if pat in d:
                print(n, pat.decode())
