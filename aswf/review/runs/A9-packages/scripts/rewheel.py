import sys, zipfile, hashlib, io
sys.stdout.reconfigure(encoding='utf-8')
src, out = sys.argv[1], sys.argv[2]
z = zipfile.ZipFile(src)
buf = io.BytesIO()
with zipfile.ZipFile(buf, 'x') as w:
    for i in z.infolist():
        e = zipfile.ZipInfo(i.filename); e.create_system = 3; e.external_attr = 0o100644 << 16
        w.writestr(e, z.read(i.filename), compress_type=zipfile.ZIP_DEFLATED)
open(out,'wb').write(buf.getvalue())
print('orig', hashlib.sha256(open(src,'rb').read()).hexdigest())
print('mine', hashlib.sha256(buf.getvalue()).hexdigest())
print('py', sys.version.split()[0])
for i in z.infolist(): print(i.filename, i.create_system, oct(i.external_attr>>16), i.compress_type, i.date_time)
