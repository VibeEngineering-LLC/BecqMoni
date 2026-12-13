import sys, zipfile, io
sys.stdout.reconfigure(encoding='utf-8')
z = zipfile.ZipFile(sys.argv[1])
print(z.namelist())
inner = zipfile.ZipFile(io.BytesIO(z.read('classes.jar')))
print(inner.namelist())
