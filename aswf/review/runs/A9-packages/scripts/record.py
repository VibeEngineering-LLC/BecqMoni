import sys,hashlib,base64,zipfile
sys.stdout.reconfigure(encoding='utf-8')
z=zipfile.ZipFile(sys.argv[1])
rec=z.read('aswf-7.0.0.dist-info/RECORD').decode()
bad=0
for line in rec.splitlines():
    n,h,s=line.rsplit(',',2)
    if not h: continue
    d=z.read(n); hh='sha256='+base64.urlsafe_b64encode(hashlib.sha256(d).digest()).rstrip(b'=').decode()
    ok = hh==h and int(s)==len(d); bad+= not ok
    print(n, ok)
print('bad',bad, 'entries not in RECORD:', set(i.filename for i in z.infolist())-set(l.split(',')[0] for l in rec.splitlines()))
