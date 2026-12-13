import sys, zipfile, io
sys.stdout.reconfigure(encoding='utf-8')
# usage: jarstr.py <archive> ; lists entries and probes org.json class strings
z = zipfile.ZipFile(sys.argv[1])
probes = [b"java/util/HashMap", b"java/util/LinkedHashMap", b"Strict mode error",
          b"depth too large", b"surrounded by quotes", b"Duplicate key"]
for i in z.infolist():
    print(i.filename, i.date_time, i.file_size)
    data = z.read(i)
    if i.filename.endswith(".jar"):
        for j in zipfile.ZipFile(io.BytesIO(data)).infolist():
            print("   ", j.filename)
    if i.filename in ("org/json/JSONObject.class", "org/json/JSONTokener.class"):
        print("   ", {p.decode(): (p in data) for p in probes})
