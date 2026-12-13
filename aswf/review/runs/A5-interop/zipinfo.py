import sys, zipfile, re, io
sys.stdout.reconfigure(encoding='utf-8')
P = sys.argv[1]
aar = zipfile.ZipFile(P + '/packages/android/aswf-7.0.0.aar')
print('AAR:', aar.namelist())
cj = zipfile.ZipFile(io.BytesIO(aar.read('classes.jar')))
print('AAR classes.jar:', [n for n in cj.namelist()])
jar = zipfile.ZipFile(P + '/packages/java/aswf-7.0.0.jar')
names = jar.namelist()
print('JAR org/json count:', sum(n.startswith('org/json/') for n in names))
tok = jar.read('org/json/JSONTokener.class')
for s in sorted(set(re.findall(rb'[ -~]{6,}', tok))):
    if re.search(rb'(?i)strict|single|quote|depth|nest|Unterminated|Duplicate', s): print(' tok:', s.decode())
obj = jar.read('org/json/JSONObject.class')
for s in sorted(set(re.findall(rb'[ -~]{6,}', obj))):
    if re.search(rb'(?i)duplicate|strict|nesting|depth', s): print(' obj:', s.decode())
