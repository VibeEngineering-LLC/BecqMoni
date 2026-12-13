import sys, zipfile, struct, collections
sys.stdout.reconfigure(encoding='utf-8')
for p in sys.argv[1:]:
    z = zipfile.ZipFile(p); c = collections.Counter()
    for i in z.infolist():
        if i.filename.endswith('.class'):
            b = z.read(i.filename); assert b[:4] == b'\xca\xfe\xba\xbe'
            c[(i.filename.split('/')[0], struct.unpack('>H', b[6:8])[0])] += 1
    print(p.rsplit('/',1)[-1], dict(c))
