import sys, zipfile, re
sys.stdout.reconfigure(encoding='utf-8')
jar = sys.argv[1]
z = zipfile.ZipFile(jar)
names = z.namelist()
oj = [n for n in names if n.startswith('org/json/') and n.endswith('.class')]
print('entries', len(names), 'org/json classes', len(oj))
print('non-org.json', [n for n in names if not n.startswith('org/json/')][:20])
for n in ('org/json/JSONObject.class','org/json/JSONTokener.class','org/json/JSONParserConfiguration.class','org/json/ParserConfiguration.class'):
    if n in names:
        b = z.read(n)
        for s in (b'Duplicate key', b'strictMode', b'StrictMode', b'maxNestingDepth', b'Strict mode', b'withStrictMode'):
            print(n, s.decode(), b.count(s))
